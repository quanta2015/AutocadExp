import torch
import torchvision
from torchvision.models.detection import fasterrcnn_resnet50_fpn
from torchvision import io
from torchvision.ops import nms

from PIL import Image, ImageDraw, ImageFont
import numpy as np


# --------------------
# 全局设备
# --------------------
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print("使用设备:", device)


# --------------------
# 构建推理模型（结构必须和训练时一致）
# --------------------
def build_model_for_inference(weight_path: str):
    """
    和训练脚本完全对齐的模型结构：
      - fasterrcnn_resnet50_fpn
      - 替换 box_predictor 为 num_classes=91
    """
    model = fasterrcnn_resnet50_fpn(weights=None)

    in_features = model.roi_heads.box_predictor.cls_score.in_features
    model.roi_heads.box_predictor = torchvision.models.detection.faster_rcnn.FastRCNNPredictor(
        in_features,
        num_classes=91
    )

    state_dict = torch.load(weight_path, map_location=device)
    model.load_state_dict(state_dict)

    model.to(device)
    model.eval()
    print(f"✅ 模型权重已加载: {weight_path}")
    return model


# --------------------
# 读取图片（与训练一致，并保持原分辨率）
# --------------------
def read_image_for_inference(path: str) -> torch.Tensor:
    """
    返回 C,H,W 的 float32 tensor，范围 [0,1]。
    不做 resize，保持原图分辨率。
    """
    img = io.read_image(path).float() / 255.0  # C,H,W

    # 灰度 → 3 通道
    if img.shape[0] == 1:
        img = img.repeat(3, 1, 1)
    # 有 alpha 通道只保留前 3 个
    if img.shape[0] > 3:
        img = img[:3, :, :]

    print(f"读取图片: {path}, 形状: {tuple(img.shape)}")
    return img


# --------------------
# NMS，按类别合并
# --------------------
def nms_per_class(boxes, scores, labels, iou_thresh=0.5):
    if boxes.numel() == 0:
        return boxes, scores, labels

    final_boxes, final_scores, final_labels = [], [], []

    for cls in labels.unique():
        mask = labels == cls
        b = boxes[mask]
        s = scores[mask]
        keep = nms(b, s, iou_thresh)
        final_boxes.append(b[keep])
        final_scores.append(s[keep])
        final_labels.append(labels[mask][keep])

    return (
        torch.cat(final_boxes, dim=0),
        torch.cat(final_scores, dim=0),
        torch.cat(final_labels, dim=0),
    )


# --------------------
# Tile 推理
# --------------------
@torch.no_grad()
def tile_inference(
    model,
    img: torch.Tensor,
    tile_w: int = 1024,
    tile_h: int = 1024,
    overlap: int = 128,
    score_thresh: float = 0.1,
):
    """
    对大图做分块推理：
      - img: C,H,W，float[0,1]
      - 不对原图做任何缩放，保持分辨率
    """
    C, H, W = img.shape

    all_boxes = []
    all_scores = []
    all_labels = []

    y = 0
    while True:
        y_end = min(y + tile_h, H)
        x = 0
        while True:
            x_end = min(x + tile_w, W)

            tile = img[:, y:y_end, x:x_end].to(device)
            out = model([tile])[0]

            boxes = out["boxes"].cpu()
            scores = out["scores"].cpu()
            labels = out["labels"].cpu()

            keep = scores >= score_thresh
            boxes = boxes[keep]
            scores = scores[keep]
            labels = labels[keep]

            if boxes.numel() > 0:
                # 坐标平移回整图坐标
                boxes[:, [0, 2]] += x
                boxes[:, [1, 3]] += y
                all_boxes.append(boxes)
                all_scores.append(scores)
                all_labels.append(labels)

            if x_end == W:
                break
            x = x_end - overlap

        if y_end == H:
            break
        y = y_end - overlap

    if not all_boxes:
        print("⚠️ 所有 tile 推理完成，没有任何检测结果。")
        return (
            torch.empty((0, 4)),
            torch.empty((0,)),
            torch.empty((0,), dtype=torch.int64),
        )

    all_boxes = torch.cat(all_boxes, dim=0)
    all_scores = torch.cat(all_scores, dim=0)
    all_labels = torch.cat(all_labels, dim=0)

    print("合并前框数:", len(all_boxes))

    # 按类别做一次 NMS
    all_boxes, all_scores, all_labels = nms_per_class(
        all_boxes, all_scores, all_labels, iou_thresh=0.5
    )
    print("NMS 后框数:", len(all_boxes))

    return all_boxes, all_scores, all_labels


# --------------------
# 在原图上画红框+黑字，并保存
# --------------------
def save_visualization_pil(
    img_tensor: torch.Tensor,
    boxes: torch.Tensor,
    scores: torch.Tensor,
    output_path: str = "result.png",
    max_draw: int = 300,
):
    """
    使用 PIL 直接在原图分辨率上绘制：
      - 红色矩形框
      - 黑色文字（显示 score）
    """
    if boxes.numel() == 0:
        print("⚠️ 无检测结果，不生成标注图。")
        return

    # tensor(C,H,W) → uint8 H,W,C
    img_np = (img_tensor.clamp(0, 1).permute(1, 2, 0).numpy() * 255).astype(
        np.uint8
    )
    image = Image.fromarray(img_np)
    draw = ImageDraw.Draw(image)

    try:
        font = ImageFont.truetype("arial.ttf", 14)
    except Exception:
        font = ImageFont.load_default()

    num_draw = min(len(boxes), max_draw)
    print(f"将绘制前 {num_draw} 个检测框。")

    for i in range(num_draw):
        box = boxes[i]
        score = scores[i].item()

        x1, y1, x2, y2 = box.tolist()

        # 红色矩形框
        draw.rectangle(
            [(x1, y1), (x2, y2)],
            outline=(255, 0, 0),  # 红色
            width=2,
        )

        # 黑色文字（分数）
        text = f"{score:.2f}"
        text_pos = (x1, max(0, y1 - 12))
        draw.text(text_pos, text, fill=(0, 0, 0), font=font)  # 黑色文字

    image.save(output_path)
    print(f"🎉 已保存结果图片: {output_path}（分辨率与原图完全一致）")


# --------------------
# 主入口
# --------------------
if __name__ == "__main__":
    # 1. 加载模型
    model = build_model_for_inference("best_model.pth")  # 改成你的权重路径

    # 2. 读取原图（保持分辨率）
    img = read_image_for_inference("input.png")          # 改成你的 CAD 图路径

    # 3. Tile 推理
    boxes, scores, labels = tile_inference(
        model,
        img,
        tile_w=1024,
        tile_h=1024,
        overlap=128,
        score_thresh=0.1,  # 先别太高，可以再调
    )

    print("最终检测到框数:", len(boxes))

    # 4. 在原分辨率图像上画红框+黑字并保存
    save_visualization_pil(
        img,
        boxes,
        scores,
        output_path="result.png",  # 输出文件名，自行修改
        max_draw=500,
    )
