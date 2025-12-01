# tools/yolo_to_coco.py
import os
import cv2
import yaml
import json
import shutil
from pathlib import Path
from tqdm import tqdm

IMG_EXTS = {'.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff'}

def load_yaml(p):
    with open(p, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

def yolo_txt_to_boxes(txt_path, W, H):
    boxes = []  # (cls_id, x,y,w,h) in pixels xywh (top-left)
    if not Path(txt_path).exists():
        return boxes
    with open(txt_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line: continue
            parts = line.split()
            if len(parts) < 5: continue
            cls = int(float(parts[0]))
            cx, cy, w, h = map(float, parts[1:5])
            x = (cx - w/2.0) * W
            y = (cy - h/2.0) * H
            bw = w * W
            bh = h * H
            # 裁剪到图像边界
            x = max(0.0, min(x, W-1))
            y = max(0.0, min(y, H-1))
            bw = max(0.0, min(bw, W - x))
            bh = max(0.0, min(bh, H - y))
            if bw <= 1e-3 or bh <= 1e-3:
                continue
            boxes.append((cls, x, y, bw, bh))
    return boxes

def collect_images(img_dir):
    files = []
    for p in Path(img_dir).rglob('*'):
        if p.suffix.lower() in IMG_EXTS:
            files.append(p)
    return sorted(files)

def ensure_dir(d):
    Path(d).mkdir(parents=True, exist_ok=True)

def copy_or_link(src, dst, mode='copy'):
    ensure_dir(Path(dst).parent)
    if mode == 'copy':
        shutil.copy2(src, dst)
    else:
        # 硬链接；不同盘或权限不足时退回复制
        try:
            if Path(dst).exists():
                Path(dst).unlink()
            os.link(src, dst)
        except Exception:
            shutil.copy2(src, dst)

def split_convert(split, yolo_root, out_root, cat_names, mode):
    img_src = Path(yolo_root) / 'images' / split
    lbl_src = Path(yolo_root) / 'labels' / split
    img_dst = Path(out_root) / split
    ann_dst = Path(out_root) / 'annotations' / f'instances_{split}.json'
    ensure_dir(img_dst)
    ensure_dir(ann_dst.parent)

    images = []
    annotations = []
    categories = [{"id": i+1, "name": n} for i, n in enumerate(cat_names)]

    img_id = 1
    ann_id = 1

    img_files = collect_images(img_src)
    for ip in tqdm(img_files, desc=f'{split}'): 
        # 读取尺寸
        im = cv2.imread(str(ip), cv2.IMREAD_COLOR)
        if im is None:
            print(f'[WARN] cannot read image: {ip}')
            continue
        H, W = im.shape[:2]

        # 匹配 label 路径（同名 .txt）
        lp = (lbl_src / ip.name).with_suffix('.txt')
        boxes = yolo_txt_to_boxes(lp, W, H)

        # 跳过完全无目标的图像？这里保留（训练时可 filter_empty）
        rel_name = ip.name
        dst_path = img_dst / rel_name
        copy_or_link(str(ip), str(dst_path), mode=mode)

        images.append({
            'id': img_id,
            'file_name': f'{split}/{rel_name}',
            'width': W,
            'height': H
        })

        for (cls, x, y, w, h) in boxes:
            annotations.append({
                'id': ann_id,
                'image_id': img_id,
                'category_id': int(cls) + 1,
                'bbox': [float(x), float(y), float(w), float(h)],
                'area': float(w*h),
                'iscrowd': 0
            })
            ann_id += 1

        img_id += 1

    with open(ann_dst, 'w', encoding='utf-8') as f:
        json.dump({'images': images, 'annotations': annotations, 'categories': categories}, f)
    print('Saved:', ann_dst)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--yolo-root', required=True, help='包含 data.yaml / images / labels 的根目录')
    ap.add_argument('--out-root', required=True, help='输出根目录（例如 data）')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--copy', action='store_true', help='复制图片到输出目录（默认）')
    g.add_argument('--link', action='store_true', help='硬链接图片到输出目录')
    args = ap.parse_args()

    mode = 'copy'
    if args.link:
        mode = 'link'

    ycfg = load_yaml(Path(args.yolo_root) / 'data.yaml')
    # 兼容 yolov5/yolov8: names 可以是 list 或 dict
    names = ycfg.get('names')
    if isinstance(names, dict):
        # 将 {0: 'cls0', 1:'cls1', ...} 转为 list 按键排序
        names = [names[k] for k in sorted(names.keys(), key=lambda x: int(x))]
    assert isinstance(names, (list, tuple)) and len(names) > 0, 'data.yaml 中未找到有效的 names 列表'

    for split in ['train', 'val']:
        split_convert(split, args.yolo_root, args.out_root, names, mode)

    print('Done. 现在将配置文件中的 data_root 指向', args.out_root)

if __name__ == '__main__':
    main()