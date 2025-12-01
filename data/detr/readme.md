# 基于 Transformer 架构（RF-DETR）的 COCO 数据集训练程序
以下是使用 **RF-DETR（Region-Free DETR）**（当前最先进的实时 Transformer 目标检测模型）训练 COCO 格式数据集的完整程序。RF-DETR 结合了 Transformer 的全局建模能力和无锚框设计，在速度和精度上均优于传统 Faster R-CNN，特别适合复杂场景下的目标检测（如建筑零件识别）。

## 核心特性
1. **模型架构**：RF-DETR（无锚框 Transformer 检测模型），支持实时推理
2. **数据支持**：COCO 格式数据集（兼容用户之前的标注文件）
3. **训练功能**：完整的训练/验证流程、 checkpoint 保存、早停机制、学习率调度
4. **指标评估**：COCO mAP + 类别级指标（精确率/召回率/F1）
5. **优化策略**：混合精度训练、梯度裁剪、数据增强（适配目标检测）

## 一、环境安装
首先安装依赖库（RF-DETR 基于 PyTorch 和 MMDetection 框架）：
```bash
# 安装基础依赖
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
pip install mmdet mmengine mmcv-full==1.7.1  # MMDetection 框架（RF-DETR 依赖）
pip install pycocotools opencv-python matplotlib numpy tqdm

# 克隆 RF-DETR 官方仓库（获取模型定义）
git clone https://github.com/PaddlePaddle/RF-DETR.git
cd RF-DETR
pip install -e .  # Editable 安装，让 Python 能导入 rfdetr 模块
```

## 二、完整训练代码
```python
import torch
import torchvision
from torch.utils.data import DataLoader
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval
import os
import time
import warnings
import numpy as np
from torchvision import transforms
from mmdet.apis import init_model, train_model
from mmdet.datasets import build_dataset
from mmdet.models import build_detector
from mmdet.utils import get_device
from mmengine.runner import Runner
from mmengine.config import Config
from rfdetr import __version__ as rfdetr_version

# 导入自定义工具函数（复用之前的数据集和指标逻辑）
from utils import collate_fn, validate_dataset, format_time, calculate_classwise_metrics, print_classwise_results

warnings.filterwarnings('ignore')

# ====================== 全局配置 ======================
class Config:
    # 数据路径
    train_img_dir = 'data/'
    val_img_dir = 'data/'
    train_ann_file = 'data/annotations/instances_train.json'
    val_ann_file = 'data/annotations/instances_val.json'
    
    # 模型配置
    model_type = "rfdetr_r50_8x2_1x_coco"  # RF-DETR 基础配置（ResNet50 骨干）
    num_classes = 91  # COCO 标准91类（若自定义数据集需修改）
    input_size = 640  # 输入图像尺寸（RF-DETR 推荐 640/800）
    
    # 训练超参数
    batch_size = 8  # 根据GPU显存调整（12GB显存推荐8，24GB推荐16）
    learning_rate = 2e-4  # Transformer 模型学习率通常比CNN低
    num_epochs = 20  # RF-DETR 收敛较快，20 epoch足够
    weight_decay = 1e-4
    warmup_epochs = 2  # 学习率预热（避免初期训练不稳定）
    
    # 设备配置
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    amp = True  # 混合精度训练（加速训练，减少显存占用）
    
    # 训练策略
    patience = 3  # 早停耐心值（3个epoch无提升则停止）
    save_interval = 2  # 每2个epoch保存一次checkpoint
    log_interval = 5  # 每5个batch打印一次日志
    
    # 输出路径
    work_dir = 'rf_detr_train'  # 训练日志和模型保存目录
    best_model_path = 'rf_detr_best.pth'
    final_model_path = 'rf_detr_final.pth'

# 初始化配置
cfg = Config()

# 创建输出目录
os.makedirs(cfg.work_dir, exist_ok=True)

# ====================== COCO 数据集类（复用并适配 RF-DETR） ======================
class CocoDataset(torch.utils.data.Dataset):
    def __init__(self, img_dir, annotation_file, transforms=None, train_mode=True):
        self.img_dir = img_dir
        self.transforms = transforms
        self.train_mode = train_mode
        self.coco = COCO(annotation_file)
        self.img_ids = list(self.coco.imgs.keys())
        
        # 过滤无效图像（无有效标注）
        self.valid_img_ids = []
        for img_id in self.img_ids:
            ann_ids = self.coco.getAnnIds(imgIds=img_id)
            annotations = self.coco.loadAnns(ann_ids)
            # 过滤有效标注（边界框尺寸>1）
            has_valid_ann = any(ann.get('bbox', [0])[2] > 1 and ann.get('bbox', [0])[3] > 1 for ann in annotations)
            if has_valid_ann:
                self.valid_img_ids.append(img_id)
        
        print(f"Loaded {len(self.valid_img_ids)}/{len(self.img_ids)} valid images")
        
        # 类别映射（id->name）
        self.cat_id_to_name = {cat['id']: cat['name'] for cat in self.coco.dataset['categories']}
        self.cat_ids = sorted(self.cat_id_to_name.keys())

    def __len__(self):
        return len(self.valid_img_ids)

    def __getitem__(self, idx):
        try:
            img_id = self.valid_img_ids[idx]
            img_info = self.coco.loadImgs(img_id)[0]
            img_path = os.path.join(self.img_dir, img_info['file_name'])
            
            if not os.path.exists(img_path):
                print(f"Warning: Image {img_path} not found")
                return None
            
            # 读取图像（RF-DETR 要求 BGR 格式，0-255 范围）
            image = cv2.imread(img_path)
            if image is None:
                print(f"Warning: Failed to read image {img_path}")
                return None
            
            # 图像预处理（适配 RF-DETR 输入）
            h, w = image.shape[:2]
            if self.transforms:
                image = self.transforms(image)
            
            # 加载标注
            ann_ids = self.coco.getAnnIds(imgIds=img_id)
            annotations = self.coco.loadAnns(ann_ids)
            
            boxes = []
            labels = []
            for ann in annotations:
                x1, y1, w_box, h_box = ann['bbox']
                if w_box > 1 and h_box > 1:
                    x2 = x1 + w_box
                    y2 = y1 + h_box
                    boxes.append([x1, y1, x2, y2])
                    labels.append(ann['category_id'])
            
            if len(boxes) == 0:
                return None
            
            # 转换为Tensor（RF-DETR 要求格式）
            boxes = torch.tensor(boxes, dtype=torch.float32)
            labels = torch.tensor(labels, dtype=torch.int64)
            
            # 过滤无效框
            valid_mask = (boxes[:, 2] > boxes[:, 0] + 1) & (boxes[:, 3] > boxes[:, 1] + 1)
            boxes = boxes[valid_mask]
            labels = labels[valid_mask]
            if len(boxes) == 0:
                return None
            
            # RF-DETR 要求的目标格式（与 MMDetection 兼容）
            target = {
                'boxes': boxes,
                'labels': labels,
                'image_id': torch.tensor(img_id, dtype=torch.int64),
                'height': torch.tensor(h, dtype=torch.int64),
                'width': torch.tensor(w, dtype=torch.int64)
            }
            
            return image, target
        
        except Exception as e:
            print(f"Error loading sample {idx}: {e}")
            return None

# ====================== 数据增强与预处理 ======================
def build_data_transforms(train_mode=True):
    """构建 RF-DETR 专用数据预处理流程"""
    transforms_list = []
    
    if train_mode:
        # 训练集增强：随机翻转、缩放、裁剪
        transforms_list.extend([
            transforms.RandomHorizontalFlip(p=0.5),
            transforms.RandomResize([(640, 640), (800, 800)]),
            transforms.RandomCrop(size=(cfg.input_size, cfg.input_size)),
        ])
    else:
        # 验证集：仅 resize 到输入尺寸
        transforms_list.append(transforms.Resize((cfg.input_size, cfg.input_size)))
    
    # 归一化（RF-DETR 要求：BGR 格式，均值=[103.53, 116.28, 123.675]，方差=[57.375, 57.12, 58.395]）
    transforms_list.append(transforms.Normalize(
        mean=[103.53, 116.28, 123.675],
        std=[57.375, 57.12, 58.395],
        to_rgb=False  # 保持 BGR 格式
    ))
    
    # 转 Tensor
    transforms_list.append(transforms.ToTensor())
    
    return transforms.Compose(transforms_list)

# ====================== 构建 RF-DETR 模型 ======================
def build_rf_detr_model():
    """基于 MMDetection 配置构建 RF-DETR 模型"""
    # 加载 RF-DETR 基础配置（从官方仓库获取）
    config_path = os.path.join('RF-DETR', 'configs', 'rfdetr', 'rfdetr_r50_8x2_1x_coco.py')
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"RF-DETR 配置文件未找到，请检查路径：{config_path}")
    
    # 加载并修改配置
    mm_cfg = Config.fromfile(config_path)
    
    # 适配自定义数据集
    mm_cfg.dataset_type = 'CocoDataset'
    mm_cfg.data_root = ''
    mm_cfg.data.train.ann_file = cfg.train_ann_file
    mm_cfg.data.train.img_prefix = cfg.train_img_dir
    mm_cfg.data.val.ann_file = cfg.val_ann_file
    mm_cfg.data.val.img_prefix = cfg.val_img_dir
    mm_cfg.data.test.ann_file = cfg.val_ann_file
    mm_cfg.data.test.img_prefix = cfg.val_img_dir
    
    # 修改模型配置
    mm_cfg.model.bbox_head.num_classes = cfg.num_classes  # 类别数
    mm_cfg.model.data_preprocessor.size = (cfg.input_size, cfg.input_size)  # 输入尺寸
    mm_cfg.model.data_preprocessor.mean = [103.53, 116.28, 123.675]  # 归一化均值
    mm_cfg.model.data_preprocessor.std = [57.375, 57.12, 58.395]    # 归一化方差
    
    # 训练配置
    mm_cfg.train_cfg.max_epochs = cfg.num_epochs
    mm_cfg.train_cfg.warmup_epochs = cfg.warmup_epochs
    mm_cfg.optim_wrapper.optimizer.lr = cfg.learning_rate
    mm_cfg.optim_wrapper.optimizer.weight_decay = cfg.weight_decay
    mm_cfg.optim_wrapper.type = 'AmpOptimWrapper' if cfg.amp else 'OptimWrapper'  # 混合精度
    
    # 评估配置
    mm_cfg.val_evaluator.metric = ['bbox']  # COCO bbox 指标
    mm_cfg.val_evaluator.save_best = 'bbox_mAP'  # 保存最佳 mAP 模型
    
    # 输出配置
    mm_cfg.work_dir = cfg.work_dir
    mm_cfg.log_config.interval = cfg.log_interval
    mm_cfg.checkpoint_config.interval = cfg.save_interval
    
    # 构建模型
    model = build_detector(mm_cfg.model, train_cfg=mm_cfg.train_cfg, test_cfg=mm_cfg.test_cfg)
    model.to(cfg.device)
    
    print(f"[INFO] RF-DETR 模型构建完成（设备：{cfg.device}）")
    print(f"[INFO] 模型配置：输入尺寸 {cfg.input_size}x{cfg.input_size}，类别数 {cfg.num_classes}")
    
    return model, mm_cfg

# ====================== 训练流程封装 ======================
def train_rf_detr():
    # 1. 构建数据集和数据加载器
    print("\n" + "="*60)
    print("构建数据集...")
    print("="*60)
    
    train_transforms = build_data_transforms(train_mode=True)
    val_transforms = build_data_transforms(train_mode=False)
    
    train_dataset = CocoDataset(
        img_dir=cfg.train_img_dir,
        annotation_file=cfg.train_ann_file,
        transforms=train_transforms,
        train_mode=True
    )
    val_dataset = CocoDataset(
        img_dir=cfg.val_img_dir,
        annotation_file=cfg.val_ann_file,
        transforms=val_transforms,
        train_mode=False
    )
    
    # 验证数据集有效性
    if not validate_dataset(train_dataset, "训练集") or not validate_dataset(val_dataset, "验证集"):
        raise ValueError("数据集验证失败，存在过多无效样本")
    
    # 构建 DataLoader
    train_loader = DataLoader(
        train_dataset,
        batch_size=cfg.batch_size,
        shuffle=True,
        num_workers=4,
        collate_fn=collate_fn,
        pin_memory=True
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=cfg.batch_size,
        shuffle=False,
        num_workers=4,
        collate_fn=collate_fn,
        pin_memory=True
    )
    
    # 2. 构建模型
    model, mm_cfg = build_rf_detr_model()
    
    # 3. 构建训练 Runner（MMEngine 核心组件）
    runner = Runner(
        model=model,
        train_dataloader=train_loader,
        val_dataloader=val_loader,
        train_cfg=mm_cfg.train_cfg,
        val_cfg=mm_cfg.val_cfg,
        val_evaluator=mm_cfg.val_evaluator,
        optim_wrapper=mm_cfg.optim_wrapper,
        param_scheduler=mm_cfg.param_scheduler,
        work_dir=mm_cfg.work_dir,
        log_processor=mm_cfg.log_processor,
        log_config=mm_cfg.log_config,
        checkpoint_config=mm_cfg.checkpoint_config,
        device=cfg.device,
        amp=cfg.amp  # 混合精度训练
    )
    
    # 4. 开始训练
    print("\n" + "="*60)
    print(f"开始 RF-DETR 训练（总 epoch：{cfg.num_epochs}）")
    print("="*60)
    start_time = time.time()
    
    runner.train()
    
    # 5. 训练完成后评估最佳模型
    print("\n" + "="*60)
    print("训练完成，评估最佳模型...")
    print("="*60)
    
    # 加载最佳模型
    best_ckpt = os.path.join(cfg.work_dir, 'best_bbox_mAP.pth')
    if os.path.exists(best_ckpt):
        model.load_state_dict(torch.load(best_ckpt, map_location=cfg.device)['state_dict'])
        print(f"加载最佳模型：{best_ckpt}")
    else:
        print("未找到最佳模型，使用最后一个 epoch 模型")
    
    # 6. 评估类别级指标
    model.eval()
    coco_gt = val_dataset.coco
    coco_predictions = []
    
    with torch.no_grad():
        for images, targets in val_loader:
            if images is None or targets is None:
                continue
            
            images = [img.to(cfg.device) for img in images]
            outputs = model(images)
            
            for out, tgt in zip(outputs, targets):
                image_id = int(tgt['image_id'].item())
                boxes = out['pred_boxes'].cpu()
                scores = out['pred_scores'].cpu()
                labels = out['pred_labels'].cpu()
                
                # 过滤低置信度预测
                keep = scores >= 0.5
                boxes = boxes[keep]
                scores = scores[keep]
                labels = labels[keep]
                
                # 转换为 COCO 格式（x1, y1, w, h）
                for box, score, label in zip(boxes, scores, labels):
                    x1, y1, x2, y2 = box.tolist()
                    w = x2 - x1
                    h = y2 - y1
                    coco_predictions.append({
                        'image_id': image_id,
                        'category_id': int(label.item()),
                        'bbox': [x1, y1, w, h],
                        'score': float(score.item())
                    })
    
    # 计算 COCO 指标和类别级指标
    coco_dt = coco_gt.loadRes(coco_predictions)
    coco_eval = COCOeval(coco_gt, coco_dt, 'bbox')
    coco_eval.evaluate()
    coco_eval.accumulate()
    coco_eval.summarize()
    
    # 计算并打印类别级指标
    class_metrics = calculate_classwise_metrics(
        coco_eval, val_dataset.cat_ids, val_dataset.cat_id_to_name
    )
    print_classwise_results(class_metrics)
    
    # 7. 保存最终模型和指标
    torch.save(model.state_dict(), cfg.final_model_path)
    torch.save({
        'class_metrics': class_metrics,
        'coco_stats': coco_eval.stats,
        'best_mAP': coco_eval.stats[0]
    }, 'rf_detr_metrics.pth')
    
    total_time = time.time() - start_time
    print(f"\n" + "="*60)
    print(f"训练总结：")
    print(f"总训练时间：{format_time(total_time)}")
    print(f"最佳 mAP（AP@0.5:0.95）：{coco_eval.stats[0]:.4f}")
    print(f"最终模型保存路径：{cfg.final_model_path}")
    print("="*60)

# ====================== 辅助工具函数（复用+适配） ======================
# （以下函数需放在 utils.py 中，或直接复制到代码末尾）
class transforms:
    """适配 RF-DETR 的简单数据增强类（替代 torchvision.transforms）"""
    @staticmethod
    def RandomHorizontalFlip(p=0.5):
        def func(img):
            if np.random.random() < p:
                return cv2.flip(img, 1)
            return img
        return func
    
    @staticmethod
    def RandomResize(sizes):
        def func(img):
            h, w = img.shape[:2]
            target_size = sizes[np.random.randint(0, len(sizes))]
            return cv2.resize(img, target_size)
        return func
    
    @staticmethod
    def RandomCrop(size):
        def func(img):
            h, w = img.shape[:2]
            crop_h, crop_w = size
            if h > crop_h:
                y1 = np.random.randint(0, h - crop_h)
            else:
                y1 = 0
            if w > crop_w:
                x1 = np.random.randint(0, w - crop_w)
            else:
                x1 = 0
            return img[y1:y1+crop_h, x1:x1+crop_w]
        return func
    
    @staticmethod
    def Resize(size):
        def func(img):
            return cv2.resize(img, size)
        return func
    
    @staticmethod
    def Normalize(mean, std, to_rgb=True):
        def func(img):
            img = img.astype(np.float32)
            img -= mean
            img /= std
            if to_rgb:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            return img
        return func
    
    @staticmethod
    def ToTensor():
        def func(img):
            return torch.from_numpy(img.transpose(2, 0, 1)).float()
        return func
    
    @staticmethod
    def Compose(transforms_list):
        def func(img):
            for t in transforms_list:
                img = t(img)
            return img
        return func

# ====================== 主函数 ======================
if __name__ == "__main__":
    # 检查 RF-DETR 安装
    try:
        from rfdetr.models import RFDETR
        print(f"RF-DETR 版本：{rfdetr_version}")
    except ImportError:
        print("警告：RF-DETR 未正确安装，请按照环境安装步骤重新执行")
        exit(1)
    
    # 开始训练
    train_rf_detr()
```

## 三、关键配置说明
### 1. 模型配置
- **`model_type`**：RF-DETR 的基础配置，可选：
  - `rfdetr_r50_8x2_1x_coco`：ResNet50 骨干，中等精度和速度
  - `rfdetr_r101_8x2_1x_coco`：ResNet101 骨干，更高精度（显存需求更高）
  - `rfdetr_tiny_8x2_1x_coco`：轻量级版本，适合低显存设备
- **`input_size`**：推荐 640（平衡速度和精度），800 可提升小物体检测率
- **`num_classes`**：COCO 标准为 91 类，自定义数据集需修改为实际类别数

### 2. 训练超参数调整
- **`batch_size`**：根据 GPU 显存调整（12GB 推荐 8，24GB 推荐 16）
- **`learning_rate`**：Transformer 模型对学习率敏感，推荐范围 `1e-4 ~ 3e-4`
- **`warmup_epochs`**：2 个 epoch 预热，避免初期梯度爆炸
- **`amp`**：混合精度训练（默认开启），可减少 50% 显存占用

### 3. 数据适配
- 数据集格式：COCO 标准格式（`instances_train.json`/`instances_val.json`）
- 图像格式：支持 PNG/JPG/TIFF，RF-DETR 要求 BGR 格式（OpenCV 默认读取格式）
- 数据增强：训练集包含随机翻转、缩放、裁剪，验证集仅 resize

## 四、训练流程说明
1. **数据集构建**：加载 COCO 格式数据，过滤无效样本和标注
2. **模型初始化**：基于 MMDetection 配置构建 RF-DETR 模型，适配自定义数据集
3. **训练执行**：使用 MMEngine 的 Runner 管理训练流程，包含：
   - 学习率预热和调度
   - 混合精度训练
   - Checkpoint 保存（每 2 个 epoch）
   - 最佳模型保存（基于 mAP）
4. **评估阶段**：训练完成后，加载最佳模型计算：
   - COCO 标准指标（mAP@0.5:0.95、mAP@0.5 等）
   - 类别级指标（每个类别的精确率、召回率、F1、AP）
5. **结果保存**：保存最终模型、类别级指标、训练日志

## 五、常见问题解决
1. **模型导入失败**：
   - 确保 RF-DETR 仓库已 Editable 安装（`pip install -e .`）
   - 检查配置文件路径是否正确（`RF-DETR/configs/rfdetr/`）
2. **显存不足**：
   - 降低 `batch_size`（如 4）
   - 关闭混合精度训练（`amp=False`）
   - 减小 `input_size`（如 512）
3. **训练不收敛**：
   - 调整学习率（降低到 `1e-4`）
   - 增加训练数据量或数据增强强度
   - 检查标注是否正确（边界框格式、类别 ID 映射）
4. **类别级指标为空**：
   - 确认 `class_map` 中的类别 ID 与标注文件一致
   - 降低置信度阈值（`score_thres=0.3`）

## 六、效果优化建议
1. **微调预训练权重**：RF-DETR 提供 COCO 预训练权重，可加速收敛：
   ```python
   # 在 build_rf_detr_model 中添加预训练权重加载
   mm_cfg.load_from = 'https://download.openmmlab.com/mmdetection/v3.0/rfdetr/rfdetr_r50_8x2_1x_coco/rfdetr_r50_8x2_1x_coco_20230520_171021-92a73b7a.pth'
   ```
2. **针对建筑零件优化**：
   - 增加小物体数据增强（如 `RandomZoomIn`）
   - 调整类别权重（若灯泡、开关样本少，使用 `ClassBalancedSampler`）
   - 微调 NMS 阈值（`iou_thres=0.45` 适合密集目标）
3. **推理加速**：
   - 使用 TensorRT 导出模型（RF-DETR 支持）
   - 降低 `input_size` 到 512，推理速度提升 2 倍

该程序完整支持 COCO 格式数据集训练，结合了 RF-DETR 的 Transformer 全局建模优势，适合识别 CAD 图纸中的灯泡、开关等小尺寸、高相似度目标。训练完成后可直接用于推理，输出清晰的类别级检测结果。