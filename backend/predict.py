#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, sys, json, cv2, numpy as np
from ultralytics import YOLO
from typing import List, Optional

# ---- 日志全部走 stderr，stdout 只给 Node 解析 ----
def eprint(*args, **kwargs):
    print(*args, file=sys.stderr, **kwargs)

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

            xx1 = np.maximum(boxes[i, 0], boxes[order[1:], 0])
            yy1 = np.maximum(boxes[i, 1], boxes[order[1:], 1])
            xx2 = np.minimum(boxes[i, 2], boxes[order[1:], 2])
            yy2 = np.minimum(boxes[i, 3], boxes[order[1:], 3])

            w = np.maximum(0.0, xx2 - xx1)
            h = np.maximum(0.0, yy2 - yy1)
            inter = w * h

            area0 = (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
            area1 = (boxes[order[1:], 2] - boxes[order[1:], 0]) * (boxes[order[1:], 3] - boxes[order[1:], 1])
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
    pad_edge: bool = False,
) -> List[List[float]]:
    H, W = image.shape[:2]
    step = max(1, int(tile * (1.0 - overlap)))
    dets: List[List[float]] = []

    # 关键：显式补上"贴边"的最后一块，避免漏扫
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



def get_tiled_detections(
    model_path: str,
    image_path: str,
    tile: int = 640,
    overlap: float = 0.2,
    conf: float = 0.15,
    iou: float = 0.45,
    device: Optional[str] = None,
) -> List[List[float]]:
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"模型文件不存在: {model_path}")
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"图片文件不存在: {image_path}")

    # 若无GPU，强制CPU
    if device is None:
        try:
            import torch
            device = "0" if torch.cuda.is_available() else "cpu"
        except Exception:
            device = "cpu"

    # eprint(f"[INFO] load model: {model_path}, device={device}")
    model = YOLO(model_path)

    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"无法读取图片: {image_path}")

    dets = predict_tiled(
        model=model,
        image=img,
        tile=tile,
        overlap=overlap,
        conf=conf,
        iou=iou,
        device=device,  # ultralytics 接受 'cpu' 或 '0'
    )
    return dets

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--image", required=True)
    p.add_argument("--tile", type=int, default=640)
    p.add_argument("--overlap", type=float, default=0.2)
    p.add_argument("--conf", type=float, default=0.10)   # 降低阈值更易出框
    p.add_argument("--iou", type=float, default=0.45)
    p.add_argument("--device", type=str, default=None)   # 'cpu' 或 '0'
    args = p.parse_args()

    try:
        dets = get_tiled_detections(
            model_path=args.model,
            image_path=args.image,
            tile=args.tile,
            overlap=args.overlap,
            conf=args.conf,
            iou=args.iou,
            device=args.device,
        )
        # ---- 关键：stdout 只输出一行 JSON ----
        print(json.dumps(dets, ensure_ascii=False))
        sys.stdout.flush()
    except Exception as e:
        eprint(f"[ERROR] {e}")
        sys.exit(1)
