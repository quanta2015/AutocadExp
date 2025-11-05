#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
YOLO Dataset Split into train/val (支持类别分层)
无标签图片将被删除，不生成 test，不生成 yaml。

使用方式：
python split2.py --root datasets --val 0.2 --mode copy --seed 42 --stratify-by-class
"""

import argparse
import os
import random
import shutil
from pathlib import Path
from collections import Counter
from typing import List, Dict, Set

IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


# -------------------- 基础功能部分 --------------------

def find_images(images_root: Path) -> List[Path]:
    """遍历 images/ 下所有图片"""
    return [p for p in images_root.rglob("*") if p.suffix.lower() in IMG_EXTS and p.is_file()]


def rel_to(root: Path, p: Path) -> Path:
    """转换为相对路径"""
    return p.relative_to(root)


def label_path(labels_root: Path, img_rel: Path) -> Path:
    """图片对应的 label 文件路径"""
    return labels_root / img_rel.with_suffix(".txt")


def parse_label_classes(path: Path) -> Set[int]:
    if not path.exists():
        return set()
    classes = set()
    for line in path.read_text().strip().splitlines():
        parts = line.strip().split()
        if not parts:
            continue
        try:
            classes.add(int(float(parts[0])))
        except:
            continue
    return classes


# -------------------- 核心：class-stratified 划分 --------------------

def stratified_split(imgs, images_root: Path, labels_root: Path, val_ratio: float, seed: int):
    """
    多标签稳健分层：为每个类设置 val 目标计数，贪心最小化 L1 偏差。
    """
    rng = random.Random(seed)

    # 1) 构建图片 -> 类集合；统计每类总实例数
    img2cls: Dict[Path, Set[int]] = {}
    class_total = Counter()
    for img in imgs:
        rel = img.relative_to(images_root)
        cls_set = parse_label_classes(labels_root / rel.with_suffix(".txt"))
        img2cls[img] = cls_set
        class_total.update(cls_set)

    n = len(imgs)
    val_cap = int(round(n * val_ratio))
    train, val = [], []
    val_cls = Counter()

    # 2) 计算每个类在 val 的目标实例数（带温和最小值保护）
    target_val: Dict[int, int] = {}
    for c, tot in class_total.items():
        tgt = int(round(tot * val_ratio))
        # 稀有类保护：如果总数>=2 且 val_ratio>0，则尽量给 val 至少1个
        if val_ratio > 0 and tot >= 2 and tgt == 0:
            tgt = 1
        # 不能超过总数
        tgt = min(tgt, tot)
        target_val[c] = tgt

    # 3) 稀有优先：按 (最稀有类实例数, -标签数) 排序；无标签最后
    def rarity_key(p: Path):
        cls_set = img2cls[p]
        if not cls_set:
            return (10**9, 0, rng.random())
        return (min(class_total[c] for c in cls_set), -len(cls_set), rng.random())

    ordered = sorted(imgs, key=rarity_key)

    # 4) 放置评分：比较把该图放 train 或 val 后，val端“类计数 vs 目标”的L1总偏差
    def l1_after_put(to_val: bool, cls_set: Set[int]) -> float:
        if not cls_set:
            # 无标签样本对类别目标无影响：仅在 val 容量满时不给放
            return 0.0 if to_val else 0.0
        # 计算放置后的偏差
        inc = 0.0
        for c in cls_set:
            before = val_cls.get(c, 0)
            after = before + (1 if to_val else 0)
            tgt = target_val.get(c, 0)
            inc += abs(after - tgt) - abs(before - tgt)
        return inc

    for img in ordered:
        cls_set = img2cls[img]
        # 如果 val 已满，只能放 train
        if len(val) >= val_cap:
            train.append(img)
            continue

        # 计算两种放置的代价，选更小者
        score_val = l1_after_put(True, cls_set)
        score_trn = l1_after_put(False, cls_set)

        choose_val = score_val < score_trn

        if choose_val and len(val) < val_cap:
            val.append(img)
            val_cls.update(cls_set)
        else:
            train.append(img)

    # 兜底：容量误差（极小概率）时做简单修正
    if len(val) > val_cap:
        overflow = len(val) - val_cap
        # 把最“不该在val”的样本移回train：即移除后能最大幅度降低偏差的
        def removal_gain(p: Path):
            cs = img2cls[p]
            g = 0.0
            for c in cs:
                before = val_cls.get(c, 0)
                after = before - 1
                tgt = target_val.get(c, 0)
                g += abs(after - tgt) - abs(before - tgt)
            return g
        val.sort(key=removal_gain, reverse=True)
        move_back = val[:overflow]
        val = val[overflow:]
        for p in move_back:
            train.append(p)
            val_cls.subtract(img2cls[p])
            for k in list(val_cls.keys()):
                if val_cls[k] <= 0:
                    del val_cls[k]

    return train, val



# -------------------- 执行划分 + 移动文件 --------------------

def move_file(src: Path, dst: Path, mode: str):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if mode == "copy":
        shutil.copy2(src, dst)
    elif mode == "move":
        shutil.move(str(src), str(dst))
    elif mode == "symlink":
        try:
            os.symlink(os.path.relpath(src, dst.parent), dst)
        except:
            shutil.copy2(src, dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="数据集根目录，包含 images/ 与 labels/")
    ap.add_argument("--val", type=float, default=0.2, help="验证集比例")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--mode", type=str, default="copy", choices=["copy", "move", "symlink"])
    ap.add_argument("--stratify-by-class", action="store_true", help="按类别比例划分")
    args = ap.parse_args()

    root = Path(args.root)
    images_root = root / "images"
    labels_root = root / "labels"

    imgs = find_images(images_root)

    # 1. 删除无标签的图片
    valid_imgs = []
    for img in imgs:
        rel = rel_to(images_root, img)
        if label_path(labels_root, rel).exists():
            valid_imgs.append(img)
        else:
            img.unlink()  # 删除图片

    # 2. train/val划分
    if args.stratify_by_class:
        train, val = stratified_split(valid_imgs, images_root, labels_root, args.val, args.seed)
    else:
        random.Random(args.seed).shuffle(valid_imgs)
        total = len(valid_imgs)
        val_size = int(total * args.val)
        val = valid_imgs[:val_size]
        train = valid_imgs[val_size:]

    # 3. 移动文件
    for name, files in [("train", train), ("val", val)]:
        for img in files:
            rel = rel_to(images_root, img)

            # 复制图片
            move_file(img, root / "images" / name / rel, args.mode)
            # 复制标签
            move_file(label_path(labels_root, rel), root / "labels" / name / rel.with_suffix(".txt"), args.mode)

    # 4. 输出统计信息
    print("\n[INFO] Split Done.")
    print(f"Total valid images: {len(valid_imgs)} | train: {len(train)} | val: {len(val)}")

    # ✅ 正确位置：从新 labels 目录统计
    def count_classes_from_dir(label_dir: Path):
        counter = Counter()
        for lbl in label_dir.rglob("*.txt"):
            for line in lbl.read_text().strip().splitlines():
                parts = line.split()
                if parts:
                    counter[int(float(parts[0]))] += 1
        return counter

    train_label_dir = root / "labels/train"
    val_label_dir = root / "labels/val"

    train_cls = count_classes_from_dir(train_label_dir)
    val_cls = count_classes_from_dir(val_label_dir)

    print("\nClass distribution (class: train / val / total):")
    all_classes = sorted(set(train_cls.keys()) | set(val_cls.keys()))

    if not all_classes:
        print("⚠ 没有检测到任何类别标注（所有txt可能为空？）")
    else:
        for c in all_classes:
            t = train_cls.get(c, 0)
            v = val_cls.get(c, 0)
            print(f"  Class {c}: {t} / {v} / {t + v}")



if __name__ == "__main__":
    main()
