#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
YOLO 数据集切图 + 重映射脚本（支持 train/val 目录结构）

功能：
1) 将大图按网格切成固定尺寸的小图（可设置重叠率）。
2) 将 YOLO 标注 (class cx cy w h, 归一化到 [0,1]) 映射到子图坐标系。
3) 处理跨块目标：按子图边界裁剪 bbox，过小目标可过滤。
4) 保持原有 train/val 划分，输出新的数据集目录结构。

用法示例：
python resample.py \
  --src ./datasets \
  --dst ./dataset_tiled \
  --imgsz 640 \
  --overlap 0.2 \
  --min-wh 8 8 \
  --min-area 16 \
  --keep-truncated \
  --pad-edge \
  --drop-empty



目录要求（典型 YOLO）：
<src>
  ├─ images
  │   ├─ train
  │   └─ val
  └─ labels
      ├─ train
      └─ val

输出：
<dst>
  ├─ images
  │   ├─ train
  │   └─ val
  └─ labels
      ├─ train
      └─ val

注意：
- 默认会保留没有目标的切片（便于负样本学习），可通过 --drop-empty 关闭。
- 如原图边缘不足一个整 tile，开启 --pad-edge 可补黑边到整 tile 尺寸；
  关闭则最后一块会贴齐右/下边界（推荐）。

"""

import argparse
import os
from pathlib import Path
from typing import List, Tuple
import math

from PIL import Image

Image.MAX_IMAGE_PIXELS = 1_000_000_000 

IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}


def ensure_dirs(dst: Path, split: str):
    (dst / "images" / split).mkdir(parents=True, exist_ok=True)
    (dst / "labels" / split).mkdir(parents=True, exist_ok=True)


def load_yolo_labels(label_path: Path, img_w: int, img_h: int) -> List[Tuple[int, float, float, float, float]]:
    if not label_path.exists():
        return []
    labels = []
    with open(label_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) != 5:
                # 容错：有些标注可能含额外空格
                parts = parts[:5]
            cls = int(float(parts[0]))
            cx = float(parts[1]) * img_w
            cy = float(parts[2]) * img_h
            w  = float(parts[3]) * img_w
            h  = float(parts[4]) * img_h
            x1 = cx - w / 2
            y1 = cy - h / 2
            x2 = cx + w / 2
            y2 = cy + h / 2
            # 裁边到图像范围
            x1 = max(0.0, min(x1, img_w))
            y1 = max(0.0, min(y1, img_h))
            x2 = max(0.0, min(x2, img_w))
            y2 = max(0.0, min(y2, img_h))
            if x2 > x1 and y2 > y1:
                labels.append((cls, x1, y1, x2, y2))
    return labels


def clip_box_to_tile(x1, y1, x2, y2, tx, ty, tw, th):
    cx1 = max(x1, tx)
    cy1 = max(y1, ty)
    cx2 = min(x2, tx + tw)
    cy2 = min(y2, ty + th)
    if cx2 <= cx1 or cy2 <= cy1:
        return None
    return (cx1, cy1, cx2, cy2)


def to_yolo_line(cls: int, bx1: float, by1: float, bx2: float, by2: float, tw: int, th: int) -> str:
    bw = bx2 - bx1
    bh = by2 - by1
    cx = bx1 + bw / 2
    cy = by1 + bh / 2
    return f"{cls} {cx/tw:.6f} {cy/th:.6f} {bw/tw:.6f} {bh/th:.6f}"


def generate_tile_origins(W: int, H: int, tile: int, overlap: float, pad_edge: bool) -> List[Tuple[int, int]]:
    """返回所有 tile 左上角坐标 (x, y)。"""
    step = max(1, int(tile * (1.0 - overlap)))

    xs = []
    x = 0
    while x + tile <= W:
        xs.append(x)
        x += step
    if xs and xs[-1] != W - tile:
        xs.append(max(0, W - tile))
    if not xs:  # 图像比 tile 小
        xs = [0]

    ys = []
    y = 0
    while y + tile <= H:
        ys.append(y)
        y += step
    if ys and ys[-1] != H - tile:
        ys.append(max(0, H - tile))
    if not ys:
        ys = [0]

    coords = [(xx, yy) for yy in ys for xx in xs]

    # pad_edge 只用于真正切图时填充画布；坐标仍按贴边策略输出
    return coords


def process_split(src: Path, dst: Path, split: str, tile: int, overlap: float, min_w: int, min_h: int,
                  min_area: int, keep_truncated: bool, drop_empty: bool, pad_edge: bool):
    ensure_dirs(dst, split)
    src_img_dir = src / "images" / split
    src_lbl_dir = src / "labels" / split
    dst_img_dir = dst / "images" / split
    dst_lbl_dir = dst / "labels" / split

    image_paths = [p for p in src_img_dir.rglob("*") if p.suffix.lower() in IMG_EXTS]
    image_paths.sort()
    print(f"[{split}] images: {len(image_paths)}")

    for img_path in image_paths:
        rel = img_path.relative_to(src_img_dir)
        stem = rel.stem
        lbl_path = src_lbl_dir / rel.with_suffix(".txt")

        with Image.open(img_path) as img:
            img = img.convert("RGB")
            W, H = img.size

            labels = load_yolo_labels(lbl_path, W, H)
            tile_origins = generate_tile_origins(W, H, tile, overlap, pad_edge)

            for (tx, ty) in tile_origins:
                # 计算当前 tile 覆盖范围
                tw = tile if tx + tile <= W else (W - tx)
                th = tile if ty + tile <= H else (H - ty)

                # 是否需要补黑边至 tile 大小
                need_pad = pad_edge and (tw != tile or th != tile)

                # 裁出 tile
                crop = img.crop((tx, ty, tx + tw, ty + th))
                if need_pad:
                    canvas = Image.new("RGB", (tile, tile), (0, 0, 0))
                    canvas.paste(crop, (0, 0))
                    tile_img = canvas
                    out_w, out_h = tile, tile
                else:
                    tile_img = crop
                    out_w, out_h = tw, th

                # 处理标注：对每个 bbox，与 tile 做相交裁剪
                out_lines = []
                for (cls, x1, y1, x2, y2) in labels:
                    inter = clip_box_to_tile(x1, y1, x2, y2, tx, ty, tw, th)
                    if inter is None:
                        continue
                    bx1, by1, bx2, by2 = inter
                    # 映射到以 tile 左上角为原点的局部坐标
                    bx1 -= tx
                    by1 -= ty
                    bx2 -= tx
                    by2 -= ty

                    # 若 pad_edge，将坐标保持不变（仍在左上角对齐的区域内）
                    # 尺寸过滤
                    bw = bx2 - bx1
                    bh = by2 - by1
                    area = bw * bh
                    if not keep_truncated:
                        # 如果不保留截断框，则要求原框完全在 tile 内
                        if not (x1 >= tx and y1 >= ty and x2 <= tx + tw and y2 <= ty + th):
                            continue
                    # 尺寸/面积下限
                    if bw < min_w or bh < min_h or area < min_area:
                        continue

                    # 若 pad_edge, 目标坐标仍在 [0, tw]×[0, th] 范围内，无需再处理
                    # 归一化到输出尺寸（out_w, out_h）
                    line = to_yolo_line(cls, bx1, by1, bx2, by2, out_w, out_h)
                    out_lines.append(line)

                if drop_empty and len(out_lines) == 0:
                    continue

                # 输出文件名：原名 + _x{tx}_y{ty}
                # 为避免同名冲突，使用实际像素起点
                out_name = f"{stem}_x{tx}_y{ty}"
                out_img_path = dst_img_dir / rel.with_name(out_name).with_suffix(".jpg")
                out_lbl_path = dst_lbl_dir / rel.with_name(out_name).with_suffix(".txt")
                out_img_path.parent.mkdir(parents=True, exist_ok=True)
                out_lbl_path.parent.mkdir(parents=True, exist_ok=True)

                tile_img.save(out_img_path, quality=95, subsampling=0)
                with open(out_lbl_path, "w", encoding="utf-8") as f:
                    if out_lines:
                        f.write("\n".join(out_lines) + "\n")
                    else:
                        f.write("")


def main():
    parser = argparse.ArgumentParser(description="YOLO dataset tiling & label remapping")
    parser.add_argument("--src", type=str, required=True, help="源数据集根目录 (含 images/labels)")
    parser.add_argument("--dst", type=str, required=True, help="输出数据集根目录")
    parser.add_argument("--imgsz", type=int, default=640, help="切片尺寸（正方形 tile 边长）")
    parser.add_argument("--overlap", type=float, default=0.2, help="相邻 tile 重叠比例 [0,0.9]")
    parser.add_argument("--min-wh", type=int, nargs=2, default=[8, 8], metavar=("W", "H"),
                        help="过滤阈值：裁剪后 bbox 的最小宽高（像素）")
    parser.add_argument("--min-area", type=int, default=16, help="过滤阈值：裁剪后 bbox 的最小面积（像素^2）")
    parser.add_argument("--keep-truncated", action="store_true", help="保留跨块被截断的目标（默认不过滤）")
    parser.add_argument("--drop-empty", action="store_true", help="丢弃无目标的切片（默认保留）")
    parser.add_argument("--pad-edge", action="store_true", help="边缘不足整 tile 时补黑边到整尺寸")

    args = parser.parse_args()

    if not (0.0 <= args.overlap < 0.95):
        raise ValueError("--overlap 建议在 [0, 0.9] 范围内")

    src = Path(args.src)
    dst = Path(args.dst)
    dst.mkdir(parents=True, exist_ok=True)

    # 复制 data.yaml（如果存在），仅更新 path
    data_yaml = src / "data.yaml"
    if data_yaml.exists():
        try:
            import yaml  # 可选
            with open(data_yaml, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            data["path"] = str(dst.resolve())
            # 保持 names / nc / train / val 字段不变（若相对路径，仍适配）
            with open(dst / "data.yaml", "w", encoding="utf-8") as f:
                yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
            print("已写出新的 data.yaml ->", dst / "data.yaml")
        except Exception as e:
            print("复制 data.yaml 失败（可忽略）：", e)

    for split in ["train", "val"]:
        process_split(
            src=src,
            dst=dst,
            split=split,
            tile=args.imgsz,
            overlap=args.overlap,
            min_w=args.min_wh[0],
            min_h=args.min_wh[1],
            min_area=args.min_area,
            keep_truncated=args.keep_truncated,
            drop_empty=args.drop_empty,
            pad_edge=args.pad_edge,
        )

    print("完成。输出目录：", str(dst.resolve()))


if __name__ == "__main__":
    main()
