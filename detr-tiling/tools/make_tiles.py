# tools/make_tiles.py
import json, os
from pathlib import Path
import cv2
from tqdm import tqdm

def intersect_bbox(b, x0, y0, tile_w, tile_h):
    x, y, w, h = b
    x1, y1 = x + w, y + h
    tx0, ty0 = x0, y0
    tx1, ty1 = x0 + tile_w, y0 + tile_h
    ix0, iy0 = max(x, tx0), max(y, ty0)
    ix1, iy1 = min(x1, tx1), min(y1, ty1)
    iw, ih = ix1 - ix0, iy1 - iy0
    if iw <= 0 or ih <= 0:
        return None
    return [ix0 - tx0, iy0 - ty0, iw, ih]

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--img-root', required=True)       # 原图所在目录
    ap.add_argument('--anno', required=True)           # 整图COCO json
    ap.add_argument('--out-root', required=True)       # 输出根目录（含images与annotations）
    ap.add_argument('--split', default='train')
    ap.add_argument('--tile-size', type=int, default=1024)
    ap.add_argument('--stride', type=int, default=896) # 有重叠更利于边界目标
    ap.add_argument('--min-box-area', type=float, default=16.0)
    args = ap.parse_args()

    out_img_dir = Path(args.out_root) / args.split
    out_img_dir.mkdir(parents=True, exist_ok=True)
    out_anno = Path(args.out_root) / 'annotations' / f'instances_{args.split}.json'
    out_anno.parent.mkdir(parents=True, exist_ok=True)

    coco = json.load(open(args.anno, 'r'))
    images, annos, cats = coco['images'], coco['annotations'], coco['categories']

    imgid2meta = {im['id']: im for im in images}
    imgid2ann = {}
    for a in annos:
        imgid2ann.setdefault(a['image_id'], []).append(a)

    new_images, new_annos = [], []
    new_id_img, new_id_anno = 1, 1

    for im in tqdm(images):
        img_path = Path(args.img_root) / im['file_name']
        img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
        H, W = img.shape[:2]

        for y0 in range(0, max(1, H - args.tile_size + 1), args.stride):
            for x0 in range(0, max(1, W - args.tile_size + 1), args.stride):
                tile = img[y0:y0+args.tile_size, x0:x0+args.tile_size]
                if tile.shape[0] < args.tile_size or tile.shape[1] < args.tile_size:
                    pad = cv2.copyMakeBorder(
                        tile,
                        0, args.tile_size - tile.shape[0],
                        0, args.tile_size - tile.shape[1],
                        cv2.BORDER_CONSTANT, value=(255,255,255))
                    tile = pad

                tile_name = f"{Path(im['file_name']).stem}_{x0}_{y0}.png"
                cv2.imwrite(str(out_img_dir / tile_name), tile)

                anns = imgid2ann.get(im['id'], [])
                has_obj = False
                for a in anns:
                    ib = intersect_bbox(a['bbox'], x0, y0, args.tile_size, args.tile_size)
                    if ib is None: continue
                    if ib[2] * ib[3] < args.min_box_area: continue
                    has_obj = True

                if not has_obj:
                    # 可选：跳过无目标tile以节省存储/训练时间
                    # os.remove(out_img_dir / tile_name)
                    pass

                new_images.append({
                    'id': new_id_img,
                    'file_name': f"{args.split}/{tile_name}",
                    'width': args.tile_size,
                    'height': args.tile_size
                })

                for a in anns:
                    ib = intersect_bbox(a['bbox'], x0, y0, args.tile_size, args.tile_size)
                    if ib is None: continue
                    if ib[2] * ib[3] < args.min_box_area: continue
                    new_annos.append({
                        'id': new_id_anno,
                        'image_id': new_id_img,
                        'category_id': a['category_id'],
                        'bbox': ib,
                        'area': ib[2]*ib[3],
                        'iscrowd': 0
                    })
                    new_id_anno += 1

                new_id_img += 1

    json.dump({'images': new_images, 'annotations': new_annos, 'categories': cats}, open(out_anno, 'w'))

if __name__ == '__main__':
    main()