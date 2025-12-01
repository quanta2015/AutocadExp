#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
YOLO 数据集切图 + 重映射脚本（支持平铺目录结构）

功能：
1) 将大图按网格切成固定尺寸的小图（可设置重叠率）。
2) 将 YOLO 标注 (class cx cy w h, 归一化到 [0,1]) 映射到子图坐标系。
3) 处理跨块目标：按子图边界裁剪 bbox，过小目标可过滤。
4) 支持平铺目录结构（所有图片在 images/，所有标签在 labels/）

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

目录结构：
<src>
  ├─ images  (所有图片文件)
  └─ labels  (所有标签文件)

输出：
<dst>
  ├─ images
  └─ labels

"""

import argparse
import os
from pathlib import Path
from typing import List, Tuple
import math
import shutil

from PIL import Image

Image.MAX_IMAGE_PIXELS = 1_000_000_000 

IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}


def ensure_dirs(dst: Path):
    (dst / "images").mkdir(parents=True, exist_ok=True)
    (dst / "labels").mkdir(parents=True, exist_ok=True)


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
            try:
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
            except ValueError as e:
                print(f"警告：跳过格式错误的标签行 '{line}' 在文件 {label_path}: {e}")
                continue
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
    return coords


def process_dataset(src: Path, dst: Path, tile: int, overlap: float, min_w: int, min_h: int,
                  min_area: int, keep_truncated: bool, drop_empty: bool, pad_edge: bool):
    ensure_dirs(dst)
    src_img_dir = src / "images"
    src_lbl_dir = src / "labels"
    dst_img_dir = dst / "images"
    dst_lbl_dir = dst / "labels"

    # 获取所有图片文件
    image_paths = []
    for ext in IMG_EXTS:
        image_paths.extend(src_img_dir.glob(f"*{ext}"))
        image_paths.extend(src_img_dir.glob(f"*{ext.upper()}"))
    
    image_paths.sort()
    print(f"找到 {len(image_paths)} 张图片")

    total_tiles = 0
    for img_path in image_paths:
        stem = img_path.stem
        lbl_path = src_lbl_dir / f"{stem}.txt"

        try:
            with Image.open(img_path) as img:
                img = img.convert("RGB")
                W, H = img.size
                print(f"处理图片: {img_path.name} ({W}x{H})")

                labels = load_yolo_labels(lbl_path, W, H)
                print(f"  找到 {len(labels)} 个标注框")

                tile_origins = generate_tile_origins(W, H, tile, overlap, pad_edge)
                print(f"  将切分成 {len(tile_origins)} 个 tile")

                for i, (tx, ty) in enumerate(tile_origins):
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

                        line = to_yolo_line(cls, bx1, by1, bx2, by2, out_w, out_h)
                        out_lines.append(line)

                    if drop_empty and len(out_lines) == 0:
                        continue

                    # 输出文件名：原名 + _x{tx}_y{ty}
                    out_name = f"{stem}_x{tx}_y{ty}"
                    out_img_path = dst_img_dir / f"{out_name}.jpg"
                    out_lbl_path = dst_lbl_dir / f"{out_name}.txt"

                    tile_img.save(out_img_path, quality=95, subsampling=0)
                    with open(out_lbl_path, "w", encoding="utf-8") as f:
                        if out_lines:
                            f.write("\n".join(out_lines) + "\n")
                        else:
                            f.write("")
                    
                    total_tiles += 1

        except Exception as e:
            print(f"处理图片 {img_path} 时出错: {e}")
            continue

    print(f"切图完成！共生成 {total_tiles} 个 tile")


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
    
    if not (src / "images").exists():
        raise ValueError(f"源目录中未找到 images 文件夹: {src / 'images'}")
    if not (src / "labels").exists():
        raise ValueError(f"源目录中未找到 labels 文件夹: {src / 'labels'}")

    dst.mkdir(parents=True, exist_ok=True)

    # 复制 data.yaml（如果存在）
    data_yaml = src / "data.yaml"
    if data_yaml.exists():
        try:
            shutil.copy2(data_yaml, dst / "data.yaml")
            print("已复制 data.yaml ->", dst / "data.yaml")
        except Exception as e:
            print("复制 data.yaml 失败（可忽略）：", e)

    process_dataset(
        src=src,
        dst=dst,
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