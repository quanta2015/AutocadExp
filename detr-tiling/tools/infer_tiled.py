import os, cv2, json, math
import numpy as np
from pathlib import Path
from tqdm import tqdm
from mmdet.apis import init_detector, inference_detector
from mmdet.structures import DetDataSample

# 简单全局NMS
def nms(boxes, scores, iou_thr=0.5):
    if len(boxes) == 0: return []
    boxes = np.array(boxes, dtype=np.float32)
    scores = np.array(scores, dtype=np.float32)
    x1, y1, x2, y2 = boxes[:,0], boxes[:,1], boxes[:,2], boxes[:,3]
    areas = (x2-x1)*(y2-y1)
    order = scores.argsort()[::-1]
    keep = []
    while order.size > 0:
        i = order[0]; keep.append(i)
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2-xx1)
        h = np.maximum(0.0, yy2-yy1)
        inter = w*h
        ovr = inter/(areas[i]+areas[order[1:]]-inter)
        inds = np.where(ovr <= iou_thr)[0]
        order = order[inds+1]
    return keep

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    ap.add_argument('--checkpoint', required=True)
    ap.add_argument('--img', required=True)  # 整图
    ap.add_argument('--tile-size', type=int, default=1024)
    ap.add_argument('--stride', type=int, default=896)
    ap.add_argument('--score-thr', type=float, default=0.25)
    ap.add_argument('--iou-thr', type=float, default=0.55)
    ap.add_argument('--out-json', default='pred_whole.json')
    args = ap.parse_args()

    model = init_detector(args.config, args.checkpoint, device='cuda:0')

    img = cv2.imread(args.img)
    H, W = img.shape[:2]

    all_boxes, all_scores, all_labels = [], [], []

    for y0 in tqdm(range(0, max(1, H-args.tile_size+1), args.stride)):
        for x0 in range(0, max(1, W-args.tile_size+1), args.stride):
            tile = img[y0:y0+args.tile_size, x0:x0+args.tile_size]
            if tile.shape[0] < args.tile_size or tile.shape[1] < args.tile_size:
                pad = cv2.copyMakeBorder(tile, 0, args.tile_size-tile.shape[0], 0, args.tile_size-tile.shape[1], cv2.BORDER_CONSTANT, value=(255,255,255))
                tile = pad
            result = inference_detector(model, tile)
            # mmdet3.x返回 DetDataSample
            data: DetDataSample = result
            pred = data.pred_instances
            bboxes = pred.bboxes.cpu().numpy()  # xyxy
            scores = pred.scores.cpu().numpy()
            labels = pred.labels.cpu().numpy()

            keep = scores >= args.score_thr
            bboxes, scores, labels = bboxes[keep], scores[keep], labels[keep]

            # 映射回整图坐标
            bboxes[:, [0,2]] += x0
            bboxes[:, [1,3]] += y0

            all_boxes.extend(bboxes.tolist())
            all_scores.extend(scores.tolist())
            all_labels.extend(labels.tolist())

    # 按类别分别NMS后合并
    final = []
    for cls in np.unique(all_labels):
        inds = [i for i, c in enumerate(all_labels) if c == cls]
        boxes = [all_boxes[i] for i in inds]
        scores = [all_scores[i] for i in inds]
        keep = nms(boxes, scores, iou_thr=args.iou_thr)
        for k in keep:
            x1,y1,x2,y2 = boxes[k]
            final.append({'bbox':[float(x1),float(y1),float(x2-x1),float(y2-y1)], 'score':float(scores[k]), 'category_id': int(cls)+1})

    json.dump({'image': os.path.basename(args.img), 'height': H, 'width': W, 'detections': final}, open(args.out_json, 'w'))
    print('Saved:', args.out_json)

if __name__ == '__main__':
    main()