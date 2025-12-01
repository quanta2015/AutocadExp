from mmdet.apis import init_detector, inference_detector
import argparse, json

ap = argparse.ArgumentParser()
ap.add_argument('--config', required=True)
ap.add_argument('--checkpoint', required=True)
ap.add_argument('--img', required=True)
ap.add_argument('--score-thr', type=float, default=0.25)
ap.add_argument('--out-json', default='pred.json')
args = ap.parse_args()

model = init_detector(args.config, args.checkpoint, device='cuda:0')
result = inference_detector(model, args.img)

inst = result.pred_instances
import numpy as np
keep = inst.scores.cpu().numpy() >= args.score_thr
b = inst.bboxes.cpu().numpy()[keep]
s = inst.scores.cpu().numpy()[keep]
l = inst.labels.cpu().numpy()[keep]

out = []
for i in range(len(b)):
    x1,y1,x2,y2 = b[i]
    out.append({'bbox':[float(x1),float(y1),float(x2-x1),float(y2-y1)], 'score': float(s[i]), 'category_id': int(l[i])+1})

json.dump({'detections': out}, open(args.out_json, 'w'))
print('Saved:', args.out_json)