#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
自动根据图片分辨率与长宽比选择推理策略：
- 大图/极端长宽比：滑窗推理（tile=640, overlap=0.2，与训练一致）
- 普通图：整图推理（自动放大 imgsz，显存不足自动回退）
并统一绘制可视化结果，支持批量目录处理。

依赖：ultralytics>=8.x, opencv-python, numpy
"""

import os
import sys
import glob
import time
import math
import argparse
from typing import List, Tuple, Optional

import cv2
import numpy as np
from ultralytics import YOLO


def resolve_device(req: str):
    import torch
    req = (str(req).strip().lower() if req is not None else "auto")
    # 显式指定
    if req in ("cpu", "-1"):
        return "cpu"
    if req in ("mps", "metal"):
        return "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu"
    # 自动选择
    if req in ("auto", ""):
        if torch.cuda.is_available():
            return 0  # 第一块GPU
        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            return "mps"
        return "cpu"
    # 解析数字
    try:
        idx = int(req)
        if idx >= 0 and torch.cuda.is_available() and torch.cuda.device_count() > idx:
            return idx
        return "cpu"
    except Exception:
        return "cpu"


# ==========================
# 工具函数：NMS（numpy版）
# ==========================
def nms_numpy(dets: List[List[float]], iou_thr: float = 0.50, class_agnostic: bool = True) -> List[List[float]]:
    """
    dets: List[[x1,y1,x2,y2,score,cls]]
    返回：经过 NMS 筛选后的同结构列表
    """
    if not dets:
        return []

    dets_np = np.array(dets, dtype=np.float32)
    out = []

    if class_agnostic:
        classes = [None]
    else:
        classes = sorted(set(dets_np[:, 5].astype(int)))

    for c in classes:
        idx = np.arange(len(dets_np)) if c is None else np.where(dets_np[:, 5] == c)[0]
        if idx.size == 0:
            continue

        boxes = dets_np[idx, :4]
        scores = dets_np[idx, 4]
        order = scores.argsort()[::-1]

        while order.size > 0:
            i = order[0]
            out.append(dets_np[idx[i]].tolist())

            xx1 = np.maximum(boxes[i, 0], boxes[idx[order[1:]], 0])
            yy1 = np.maximum(boxes[i, 1], boxes[idx[order[1:]], 1])
            xx2 = np.minimum(boxes[i, 2], boxes[idx[order[1:]], 2])
            yy2 = np.minimum(boxes[i, 3], boxes[idx[order[1:]], 3])

            w = np.maximum(0.0, xx2 - xx1)
            h = np.maximum(0.0, yy2 - yy1)
            inter = w * h

            area0 = (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
            area1 = (boxes[idx[order[1:]], 2] - boxes[idx[order[1:]], 0]) * (boxes[idx[order[1:]], 3] - boxes[idx[order[1:]], 1])
            iou = inter / (area0 + area1 - inter + 1e-9)

            order = order[1:][iou < iou_thr]

    return out


# ==========================
# 滑窗推理（与训练同尺度）
# ==========================
def predict_tiled(
    model: YOLO,
    image: np.ndarray,
    tile: int = 640,
    overlap: float = 0.2,
    conf: float = 0.15,
    iou: float = 0.45,
    max_det: int = 2000,
    class_agnostic_nms: bool = True,
    device: Optional[int] = 0,
    pad_edge: bool = False,     # ← 新增：是否把边缘不足整块的切片补黑到tile大小
) -> List[List[float]]:
    H, W = image.shape[:2]
    step = max(1, int(tile * (1.0 - overlap)))
    dets: List[List[float]] = []

    # 关键：显式补上“贴边”的最后一块，避免漏扫
    xs = list(range(0, max(1, W - tile + 1), step))
    if not xs or xs[-1] != max(0, W - tile):
        xs.append(max(0, W - tile))

    ys = list(range(0, max(1, H - tile + 1), step))
    if not ys or ys[-1] != max(0, H - tile):
        ys.append(max(0, H - tile))

    for y in ys:
        for x in xs:
            tw = min(tile, W - x)
            th = min(tile, H - y)
            crop = image[y:y + th, x:x + tw]

            if pad_edge and (tw != tile or th != tile):
                # 补黑到固定tile尺寸，避免不同大小对子图产生尺度差异
                canvas = np.zeros((tile, tile, 3), dtype=crop.dtype)
                canvas[:th, :tw] = crop
                crop = canvas

            res = model.predict(
                source=crop, imgsz=tile, conf=conf, iou=iou,
                max_det=max_det, verbose=False, device=device
            )[0]

            if res.boxes is None or len(res.boxes) == 0:
                continue

            xyxy = res.boxes.xyxy.cpu().numpy()
            confs = res.boxes.conf.cpu().numpy()
            clses = res.boxes.cls.cpu().numpy().astype(int)

            for (x1, y1, x2, y2), s, c in zip(xyxy, confs, clses):
                # 注意：若使用了 pad_edge 且 tw/th<tile，这里坐标仍以左上对齐，无需再偏移
                dets.append([x1 + x, y1 + y, x2 + x, y2 + y, float(s), int(c)])

    merged = nms_numpy(dets, iou_thr=max(0.45, iou), class_agnostic=class_agnostic_nms)
    return merged




# ==========================
# 整图推理（自动 img 尺寸 + OOM 回退）
# ==========================
def ceil32(x: int) -> int:
    return int((x + 31) // 32 * 32)


def predict_full_image_with_auto_imgsz(
    model: YOLO,
    image: np.ndarray,
    base_conf: float = 0.25,
    iou: float = 0.45,
    imgsz_cap: int = 1536,
    max_det: int = 1200,
    device: Optional[int] = 0,
) -> Tuple[object, int, float]:
    """
    尝试用尽可能大的 imgsz 推理，显存不足时自动回退。
    返回：(ultralytics Result 对象, 实际使用的imgsz, 使用的conf)
    """
    H, W = image.shape[:2]
    max_side = max(H, W)

    desired = ceil32(min(max_side, imgsz_cap))
    if desired < 640:
        desired = 640

    # 大图适当放宽置信度
    auto_conf = 0.15 if max_side >= 2000 else (0.20 if max_side >= 1400 else base_conf)

    fallback_list = [desired, 1408, 1280, 1152, 1024, 896, 768, 640]
    last_err = None
    for s in fallback_list:
        try:
            results = model.predict(
                source=image, imgsz=s, conf=auto_conf, iou=iou, max_det=max_det, verbose=False, device=device
            )
            return results[0], s, auto_conf
        except Exception as e:
            last_err = e
            continue

    raise RuntimeError(f"整图推理失败（可能显存不足）：{last_err}")


# ==========================
# 绘制 可视化
# ==========================
def draw_detections(
    image: np.ndarray,
    dets_or_result,
    model: YOLO,
    is_tiled: bool,
    box_color: Tuple[int, int, int] = (0, 0, 255),
    thickness: int = 2,
    vis_conf: float = 0.8,   
) -> np.ndarray:
    """
    根据输入类型绘制：滑窗合并 dets 或 ultralytics 的 result.boxes
    """
    annotated = image.copy()
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 0.6

    if is_tiled:
        # dets_or_result: List[[x1,y1,x2,y2,score,cls]]
        for x1, y1, x2, y2, conf, cls_id in dets_or_result:
            if conf < vis_conf: 
                continue
            x1, y1, x2, y2 = map(int, [x1, y1, x2, y2])
            label = f"{model.names[int(cls_id)]} {conf:.2f}"
            (tw, th), bl = cv2.getTextSize(label, font, font_scale, thickness)
            cv2.rectangle(annotated, (x1, y1), (x2, y2), box_color, thickness)
            cv2.rectangle(annotated, (x1, y1 - th - bl), (x1 + tw, y1), box_color, -1)
            cv2.putText(annotated, label, (x1, max(0, y1 - bl)), font, font_scale, (0, 0, 0), thickness)
    else:
        # dets_or_result: ultralytics Result
        result = dets_or_result
        if result.boxes is not None:
            for box in result.boxes:
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().astype(int)
                cls_id = int(box.cls[0].item())
                conf = float(box.conf[0].item())
                if conf < vis_conf: 
                    continue
                label = f"{model.names[cls_id]} {conf:.2f}"
                (tw, th), bl = cv2.getTextSize(label, font, font_scale, thickness)
                cv2.rectangle(annotated, (x1, y1), (x2, y2), box_color, thickness)
                cv2.rectangle(annotated, (x1, y1 - th - bl), (x1 + tw, y1), box_color, -1)
                cv2.putText(annotated, label, (x1, max(0, y1 - bl)), font, font_scale, (0, 0, 0), thickness)

    return annotated


# ==========================
# 单张推理（自动策略）
# ==========================
def annotate_image_auto(
    model: YOLO,
    image_path: str,
    output_path: Optional[str] = None,
    base_conf: float = 0.25,
    iou: float = 0.45,
    imgsz_cap: int = 1536,
    tiled_trigger_max_side: int = 2000,
    tiled_trigger_ratio: float = 2.2,
    tile: int = 640,
    overlap: float = 0.2,
    device: Optional[int] = 0,
    show_result: bool = False,
    vis_conf: float = 0.8,    
) -> bool:
    """
    自动选择策略（滑窗or整图），并输出可视化结果。
    """
    if not os.path.exists(image_path):
        print(f"错误：找不到图像文件 {image_path}")
        return False

    img = cv2.imread(image_path)
    if img is None:
        print(f"错误：无法读取图像 {image_path}")
        return False

    H, W = img.shape[:2]
    max_side, min_side = max(H, W), min(H, W)
    use_tiled = (max_side >= tiled_trigger_max_side) or (max_side / max(1, min_side) >= tiled_trigger_ratio)

    try:
        t0 = time.time()
        if use_tiled:
            dets = predict_tiled(
                model, img, tile=tile, overlap=overlap, conf=0.15, iou=iou,
                max_det=2000, class_agnostic_nms=True, device=device
            )
            annotated = draw_detections(img, dets, model, is_tiled=True, vis_conf=vis_conf) 
            used_strategy = f"tiled(tile={tile}, overlap={overlap})"
        else:
            result, used_imgsz, used_conf = predict_full_image_with_auto_imgsz(
                model, img, base_conf=base_conf, iou=iou, imgsz_cap=imgsz_cap, max_det=1200, device=device
            )
            annotated = draw_detections(img, result, model, is_tiled=False, vis_conf=vis_conf)
            used_strategy = f"full(imgsz={used_imgsz}, conf={used_conf:.2f})"
        t1 = time.time()
    except Exception as e:
        print(f"预测时出错：{e}")
        return False

    # 输出路径
    if output_path is None:
        d, n = os.path.dirname(image_path), os.path.basename(image_path)
        name, _ = os.path.splitext(n)
        output_path = os.path.join(d, f"annotated_{name}.jpg")

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    ok = cv2.imwrite(output_path, annotated)
    if ok:
        print(f"[OK] {image_path} -> {output_path}  | 策略: {used_strategy} | 尺寸: {W}x{H} | 用时: {(t1 - t0):.3f}s")
    else:
        print(f"[失败] 保存结果失败：{output_path}")
        return False

    if show_result:
        cv2.imshow("Annotated", annotated)
        cv2.waitKey(1500)
        cv2.destroyAllWindows()

    return True


# ==========================
# 批量推理
# ==========================
def batch_annotate_images(
    model_path: str,
    input_dir_or_file: str,
    output_dir: str,
    base_conf: float = 0.25,
    iou: float = 0.45,
    imgsz_cap: int = 1536,
    tiled_trigger_max_side: int = 2000,
    tiled_trigger_ratio: float = 2.2,
    tile: int = 640,
    overlap: float = 0.2,
    device: Optional[int] = 0,
    vis_conf: float = 0.8,  
) -> None:
    """
    对单张文件或目录进行批量推理；模型只加载一次。
    """
    if not os.path.exists(model_path):
        print(f"错误：模型文件不存在 {model_path}")
        return

    # 加载模型一次
    try:
        model = YOLO(model_path)
    except Exception as e:
        print(f"加载模型失败：{e}")
        return

    # 收集待处理图片
    paths: List[str] = []
    if os.path.isfile(input_dir_or_file):
        paths = [input_dir_or_file]
    else:
        if not os.path.isdir(input_dir_or_file):
            print(f"错误：输入路径既不是文件也不是目录：{input_dir_or_file}")
            return
        exts = ("*.jpg", "*.jpeg", "*.png", "*.bmp", "*.tif", "*.tiff")
        for ext in exts:
            paths.extend(glob.glob(os.path.join(input_dir_or_file, ext)))

    if not paths:
        print(f"未找到可处理的图片：{input_dir_or_file}")
        return

    os.makedirs(output_dir, exist_ok=True)
    print(f"找到 {len(paths)} 张图片，开始处理...")

    succ, fail = 0, 0
    for i, p in enumerate(paths, 1):
        name = os.path.basename(p)
        out_path = os.path.join(output_dir, f"annotated_{os.path.splitext(name)[0]}.jpg")
        print(f"\n[{i}/{len(paths)}] 处理：{name}")

        ok = annotate_image_auto(
            model=model,
            image_path=p,
            output_path=out_path,
            base_conf=base_conf,
            iou=iou,
            imgsz_cap=imgsz_cap,
            tiled_trigger_max_side=tiled_trigger_max_side,
            tiled_trigger_ratio=tiled_trigger_ratio,
            tile=tile,
            overlap=overlap,
            device=device,
            show_result=False,
            vis_conf=vis_conf, 
        )
        succ += int(ok)
        fail += int(not ok)

    print("\n" + "=" * 60)
    print(f"批量完成 | 成功: {succ} | 失败: {fail} | 总计: {len(paths)}")
    print("=" * 60)


# ==========================
# CLI
# ==========================
def main():
    parser = argparse.ArgumentParser(description="YOLO 自动分辨率自适应推理（整图/滑窗）")
    parser.add_argument("--model", type=str, required=True, help="模型路径，如 /root/runs/detect/train8/weights/best.pt")
    parser.add_argument("--source", type=str, required=True, help="单张图片或目录")
    parser.add_argument("--out", type=str, default="./outputs", help="输出目录")
    parser.add_argument("--conf", type=float, default=0.25, help="基础置信度（自动策略会在此基础上调整）")
    parser.add_argument("--iou", type=float, default=0.45, help="NMS IoU 阈值")
    parser.add_argument("--imgsz-cap", type=int, default=1536, help="整图推理时的 imgsz 上限（32的倍数自动对齐）")
    parser.add_argument("--tile", type=int, default=640, help="滑窗 tile 尺寸（与训练一致）")
    parser.add_argument("--overlap", type=float, default=0.2, help="滑窗重叠比例")
    parser.add_argument("--tiled-max-side", type=int, default=2000, help="当 max(H,W) ≥ 该值时启用滑窗")
    parser.add_argument("--tiled-ratio", type=float, default=2.2, help="当 max/min ≥ 该比值时启用滑窗")
    parser.add_argument("--device", type=str, default="auto", help="设备: auto/cpu/mps/0/1/0,1")
    parser.add_argument("--vis-conf", type=float, default=0.8,
                    help="仅标注置信度 ≥ 此阈值的检测结果（不影响推理阈值）")

    args = parser.parse_args()
    dev = resolve_device(args.device)
    print(f"[Device] Using: {dev}")

    batch_annotate_images(
        model_path=args.model,
        input_dir_or_file=args.source,
        output_dir=args.out,
        base_conf=args.conf,
        iou=args.iou,
        imgsz_cap=args.imgsz_cap,
        tiled_trigger_max_side=args.tiled_max_side,
        tiled_trigger_ratio=args.tiled_ratio,
        tile=args.tile,
        overlap=args.overlap,
        device=dev,
        vis_conf=args.vis_conf, 
    )


if __name__ == "__main__":
    main()
