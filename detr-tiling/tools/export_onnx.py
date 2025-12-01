from mmdet.apis import init_detector
import torch
import argparse

ap = argparse.ArgumentParser()
ap.add_argument('--config', required=True)
ap.add_argument('--checkpoint', required=True)
ap.add_argument('--out', default='model.onnx')
args = ap.parse_args()

model = init_detector(args.config, args.checkpoint, device='cpu')
model.eval()

dummy = torch.randn(1,3,1024,1024)
with torch.no_grad():
    torch.onnx.export(model, dummy, args.out, opset_version=17, do_constant_folding=True, input_names=['input'], output_names=['output'])
print('Saved:', args.out)