#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Split YOLO dataset into train/val(/test) while mirroring folder structure.

默认目录结构：
datasets/
  ├─ images/
  │    └─ <子文件夹>/.../<图片文件>
  └─ labels/
       └─ <子文件夹>/.../<同名 .txt 标注>

用法示例：
python split.py --root datasets --val 0.2 --test 0.0 --mode copy --by-subdir \
    --seed 42 --create-empty-labels --yaml-out datasets/data.yaml

python split.py --root datasets --val 0.2 --test 0.0 --mode copy \
    --seed 42 --create-empty-labels --yaml-out datasets/data.yaml


    
参数说明：
- --root            数据集根目录（包含 images/ 与 labels/）
- --images-dir      自定义 images 子目录（默认 images）
- --labels-dir      自定义 labels 子目录（默认 labels）
- --val             验证集比例 (0~1)，默认 0.2
- --test            测试集比例 (0~1)，默认 0.0；若为 0 将不生成 test
- --seed            随机种子，默认 42
- --mode            文件处理方式：copy | move | symlink，默认 copy
- --by-subdir       按第一层子文件夹为单位划分（避免同一序列泄漏）
- --create-empty-labels 若图片缺少标签，则在目标位置创建一个空的 .txt
- --dry-run         仅打印计划，不实际拷贝/移动
- --yaml-out        生成 YOLO data.yaml（可选）

输出结构：
<root>/images/{train,val[,test]}/<保留原子路径>
<root>/labels/{train,val[,test]}/<保留原子路径>.txt
"""
import argparse
import os
import random
import shutil
from pathlib import Path
from collections import defaultdict
from typing import List, Tuple

IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}

def find_images(images_root: Path) -> List[Path]:
    files = []
    for p in images_root.rglob("*"):
        if p.is_file() and p.suffix.lower() in IMG_EXTS and not p.name.startswith("."):
            files.append(p)
    return files

def rel_to(root: Path, p: Path) -> Path:
    return p.relative_to(root)

def label_path_from_image_rel(labels_root: Path, img_rel: Path) -> Path:
    return labels_root / img_rel.with_suffix(".txt")

def choose_split_counts(n: int, val_ratio: float, test_ratio: float):
    n_test = int(round(n * test_ratio))
    n_val  = int(round(n * val_ratio))
    if n_test + n_val > n:
        # 修正边界
        overflow = n_test + n_val - n
        n_val -= overflow
        if n_val < 0:
            n_val = 0
    n_train = n - n_val - n_test
    return n_train, n_val, n_test

def assign_by_items(items: List[Path], val_ratio: float, test_ratio: float, seed: int):
    random.Random(seed).shuffle(items)
    n = len(items)
    n_train, n_val, n_test = choose_split_counts(n, val_ratio, test_ratio)
    train = items[:n_train]
    val   = items[n_train:n_train+n_val]
    test  = items[n_train+n_val:n_train+n_val+n_test]
    return train, val, test

def assign_by_subdir(items: List[Path], images_root: Path, val_ratio: float, test_ratio: float, seed: int):
    # 按第一层子目录分组（相对 images_root 的第一段路径）
    groups = defaultdict(list)
    for img_abs in items:
        rel = rel_to(images_root, img_abs)
        key = rel.parts[0] if len(rel.parts) > 1 else ""  # 根目录下的图片归为同一组
        groups[key].append(img_abs)

    # 以“组”为单位分配，使组不会跨 split
    group_keys = list(groups.keys())
    rng = random.Random(seed)
    rng.shuffle(group_keys)

    # 贪心分配组以逼近比例
    total = sum(len(groups[k]) for k in group_keys)
    n_train, n_val, n_test = choose_split_counts(total, val_ratio, test_ratio)

    splits = {"train": [], "val": [], "test": []}
    counts = {"train": 0, "val": 0, "test": 0}
    targets = {"train": n_train, "val": n_val, "test": n_test}
    order = ["train", "val", "test"]

    for g in group_keys:
        glen = len(groups[g])
        # 选择当前最“缺”的 split
        best = min(order, key=lambda s: targets[s] - counts[s])
        # 但如果 best 的剩余额度不足，就尝试下一个
        chosen = None
        for cand in sorted(order, key=lambda s: targets[s] - counts[s], reverse=True):
            # 倾向把大组放到额度更富余的 split
            chosen = cand
            break
        splits[chosen].extend(groups[g])
        counts[chosen] += glen

    return splits["train"], splits["val"], splits["test"]

def ensure_parent(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)

def transfer(src: Path, dst: Path, mode: str, dry_run: bool):
    ensure_parent(dst)
    if dry_run:
        print(f"[DRY] {mode} {src} -> {dst}")
        return
    if mode == "copy":
        shutil.copy2(src, dst)
    elif mode == "move":
        shutil.move(str(src), str(dst))
    elif mode == "symlink":
        # 相对软链，便于移动整个数据集
        try:
            rel = os.path.relpath(src, start=dst.parent)
            os.symlink(rel, dst)
        except OSError:
            # Windows 无权限时退化为 copy
            shutil.copy2(src, dst)
    else:
        raise ValueError(f"Unknown mode: {mode}")

def write_empty(path: Path, dry_run: bool):
    ensure_parent(path)
    if dry_run:
        print(f"[DRY] touch {path}")
        return
    path.write_text("", encoding="utf-8")

def move_pair(img_abs: Path, images_root: Path, labels_root: Path,
              out_images: Path, out_labels: Path, mode: str, dry_run: bool,
              create_empty_labels: bool):
    img_rel = rel_to(images_root, img_abs)
    lbl_abs = label_path_from_image_rel(labels_root, img_rel)

    dst_img = out_images / img_rel
    transfer(img_abs, dst_img, mode, dry_run)

    dst_lbl = out_labels / img_rel.with_suffix(".txt")
    if lbl_abs.exists():
        transfer(lbl_abs, dst_lbl, mode, dry_run)
    else:
        if create_empty_labels:
            write_empty(dst_lbl, dry_run)
        else:
            print(f"[WARN] missing label for image: {img_rel}")

def generate_yaml(yaml_out: Path, root: Path, has_test: bool):
    # 生成绝对路径，避免相对路径混淆
    train_p = (root / "images" / "train").resolve()
    val_p   = (root / "images" / "val").resolve()
    test_p  = (root / "images" / "test").resolve()

    lines = [
        f"path: {root.resolve()}",
        f"train: {train_p}",
        f"val: {val_p}",
    ]
    if has_test:
        lines.append(f"test: {test_p}")
    # 类别信息请用户自行填写
    lines.append("names: []  # TODO: 填写类别名称列表，如 ['cat','dog']")

    yaml_out.parent.mkdir(parents=True, exist_ok=True)
    yaml_out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] data.yaml written -> {yaml_out}")

def main():
    ap = argparse.ArgumentParser(description="Split YOLO dataset into train/val(/test)")
    ap.add_argument("--root", type=str, required=True, help="dataset root containing images/ and labels/")
    ap.add_argument("--images-dir", type=str, default="images", help="images subdir under root")
    ap.add_argument("--labels-dir", type=str, default="labels", help="labels subdir under root")
    ap.add_argument("--val", type=float, default=0.2, help="validation ratio (0~1)")
    ap.add_argument("--test", type=float, default=0.0, help="test ratio (0~1)")
    ap.add_argument("--seed", type=int, default=42, help="random seed")
    ap.add_argument("--mode", type=str, default="copy", choices=["copy", "move", "symlink"], help="copy/move/symlink files")
    ap.add_argument("--by-subdir", action="store_true", help="split by first-level subfolder instead of per-file")
    ap.add_argument("--create-empty-labels", action="store_true", help="create empty .txt if a label is missing")
    ap.add_argument("--dry-run", action="store_true", help="print plan only, do not touch files")
    ap.add_argument("--yaml-out", type=str, default=None, help="optional path to write data.yaml")
    args = ap.parse_args()

    root = Path(args.root)
    images_root = root / args.images_dir
    labels_root = root / args.labels_dir

    assert images_root.exists(), f"images dir not found: {images_root}"
    assert labels_root.exists(), f"labels dir not found: {labels_root}"

    imgs = find_images(images_root)
    if not imgs:
        raise SystemExit(f"No images found under {images_root} (ext in {sorted(IMG_EXTS)})")

    # 切分
    if args.by_subdir:
        train, val, test = assign_by_subdir(imgs, images_root, args.val, args.test, args.seed)
    else:
        train, val, test = assign_by_items(imgs, args.val, args.test, args.seed)

    print(f"[INFO] total images: {len(imgs)}")
    print(f"[INFO] split -> train: {len(train)}, val: {len(val)}, test: {len(test)}")

    # 输出目录
    out_images = {
        "train": root / "images" / "train",
        "val":   root / "images" / "val",
        "test":  root / "images" / "test",
    }
    out_labels = {
        "train": root / "labels" / "train",
        "val":   root / "labels" / "val",
        "test":  root / "labels" / "test",
    }

    # 执行迁移
    for split_name, items in (("train", train), ("val", val), ("test", test)):
        if split_name == "test" and len(items) == 0:
            continue
        for img_abs in items:
            move_pair(
                img_abs, images_root, labels_root,
                out_images[split_name], out_labels[split_name],
                mode=args.mode, dry_run=args.dry_run,
                create_empty_labels=args.create_empty_labels
            )

    # 生成 data.yaml（可选）
    if args.yaml_out:
        has_test = len(test) > 0
        generate_yaml(Path(args.yaml_out), root, has_test)

    print("[DONE] Completed.")

if __name__ == "__main__":
    main()
