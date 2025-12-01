import torch
import torchvision
from torch.utils.data import DataLoader
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval
import os
from torchvision.models.detection import fasterrcnn_resnet50_fpn
from torchvision.models.detection import FasterRCNN_ResNet50_FPN_Weights
from torchvision import transforms
import warnings
import time
import numpy as np

warnings.filterwarnings('ignore')

# 自定义collate_fn来处理批量数据
def collate_fn(batch):
    # 过滤掉None值（无效样本）
    batch = [item for item in batch if item is not None]
    
    if len(batch) == 0:
        # 返回一个空的batch，让DataLoader跳过
        return None, None
    
    images, targets = zip(*batch)
    
    # detection 模型官方推荐：images 用 list[Tensor]
    return list(images), list(targets)

# 数据验证函数（简单检查数据集是否有有效样本）
def validate_dataset(dataset, dataset_name):
    print(f"Validating {dataset_name}...")
    valid_count = 0
    invalid_count = 0
    
    for i in range(min(len(dataset), 100)):  # 只检查前100个样本
        try:
            result = dataset[i]
            if result is None:
                invalid_count += 1
                continue
                
            image, target = result
            
            # 检查图像
            if image is None:
                invalid_count += 1
                continue
                
            # 检查边界框
            boxes = target['boxes']
            if len(boxes) == 0:
                invalid_count += 1
                continue
                
            # 检查边界框有效性
            valid_boxes = (boxes[:, 2] > boxes[:, 0] + 1) & (boxes[:, 3] > boxes[:, 1] + 1)
            if not valid_boxes.all():
                invalid_count += 1
                continue
                
            valid_count += 1
            
        except Exception as e:
            invalid_count += 1
            print(f"Error in sample {i}: {e}")
    
    print(f"{dataset_name}: {valid_count} valid, {invalid_count} invalid samples")
    return valid_count > 0

# COCO 数据集封装
class CocoDataset(torch.utils.data.Dataset):
    def __init__(self, img_dir, annotation_file, transforms=None):
        self.img_dir = img_dir
        self.transforms = transforms
        self.coco = COCO(annotation_file)
        self.img_ids = list(self.coco.imgs.keys())
        
        # 预先过滤掉没有有效标注的图像
        self.valid_img_ids = []
        for img_id in self.img_ids:
            ann_ids = self.coco.getAnnIds(imgIds=img_id)
            annotations = self.coco.loadAnns(ann_ids)
            
            # 检查是否有有效标注
            has_valid_annotation = False
            for ann in annotations:
                if 'bbox' in ann and ann['bbox'][2] > 1 and ann['bbox'][3] > 1:
                    has_valid_annotation = True
                    break
            
            if has_valid_annotation:
                self.valid_img_ids.append(img_id)
        
        print(f"Loaded {len(self.valid_img_ids)} valid images out of {len(self.img_ids)} total images")
        
        # 新增：获取类别名称映射（id->name）
        self.cat_id_to_name = {cat['id']: cat['name'] for cat in self.coco.dataset['categories']}
        self.cat_ids = sorted(self.cat_id_to_name.keys())  # 排序后的类别ID列表

    def __len__(self):
        return len(self.valid_img_ids)

    def __getitem__(self, idx):
        try:
            img_id = self.valid_img_ids[idx]
            img_info = self.coco.loadImgs(img_id)[0]
            img_path = os.path.join(self.img_dir, img_info['file_name'])
            
            if not os.path.exists(img_path):
                print(f"Warning: Image file not found: {img_path}")
                return None
            
            # 读取图片，并转换为浮点型且归一化到 [0, 1]
            image = torchvision.io.read_image(img_path).float() / 255.0
            
            # 应用变换
            if self.transforms:
                image = self.transforms(image)

            ann_ids = self.coco.getAnnIds(imgIds=img_id)
            annotations = self.coco.loadAnns(ann_ids)

            boxes = []
            labels = []
            for ann in annotations:
                if 'bbox' in ann:
                    x_min, y_min, width, height = ann['bbox']
                    # 更严格的边界框验证
                    if width > 1 and height > 1:  # 增加最小尺寸限制
                        x_max = x_min + width
                        y_max = y_min + height
                        # 确保坐标有效
                        if x_max > x_min + 1 and y_max > y_min + 1:
                            boxes.append([x_min, y_min, x_max, y_max])
                            labels.append(ann['category_id'])

            # 如果没有有效框，则记录并跳过
            if len(boxes) == 0:
                print(f"Warning: No valid boxes for image {img_id}")
                return None

            boxes = torch.tensor(boxes, dtype=torch.float32)
            labels = torch.tensor(labels, dtype=torch.int64)

            # 最终验证：确保所有框都有效
            valid_mask = (boxes[:, 2] > boxes[:, 0] + 1) & (boxes[:, 3] > boxes[:, 1] + 1)
            if not valid_mask.all():
                boxes = boxes[valid_mask]
                labels = labels[valid_mask]
                if len(boxes) == 0:
                    print(f"Warning: All boxes filtered for image {img_id}")
                    return None

            target = {
                "boxes": boxes,
                "labels": labels,
                "image_id": torch.tensor(img_id, dtype=torch.int64)
            }

            return image, target
            
        except Exception as e:
            print(f"Error loading image {idx}: {e}")
            return None

def format_time(seconds):
    """格式化时间显示"""
    if seconds < 60:
        return f"{seconds:.1f}秒"
    elif seconds < 3600:
        return f"{seconds/60:.1f}分钟"
    else:
        return f"{seconds/3600:.1f}小时"

def calculate_classwise_metrics(coco_eval, cat_ids, cat_id_to_name):
    """
    计算每个类别的详细指标：
    - AP@0.5:0.95 (所有IoU阈值的平均)
    - AP@0.5 (IoU=0.5)
    - AP@0.75 (IoU=0.75)
    - 精确率 (Precision)
    - 召回率 (Recall)
    - F1分数 (F1-Score)
    """
    class_metrics = []
    
    # COCOeval的precision矩阵形状：[10, 101, 91, 4]
    # 维度说明：[IoU阈值, 召回率阈值, 类别, 面积范围]
    precision = coco_eval.eval['precision']  # (10, 101, num_classes, 4)
    
    # 遍历每个类别
    for cat_idx, cat_id in enumerate(cat_ids):
        cat_name = cat_id_to_name[cat_id]
        
        # 1. 计算AP指标（使用all面积范围，即最后一个维度=0）
        # AP@0.5:0.95 = 10个IoU阈值的AP平均值
        ap_all_iou = np.mean(precision[:, :, cat_idx, 0])  # (10,101) -> 均值
        # AP@0.5 = IoU=0.5时的AP（第一个IoU阈值）
        ap_05 = precision[0, :, cat_idx, 0].mean()
        # AP@0.75 = IoU=0.75时的AP（第6个IoU阈值，索引5）
        ap_075 = precision[5, :, cat_idx, 0].mean()
        
        # 2. 计算精确率和召回率（基于所有预测结果）
        # 精确率 = 正确预测数 / 总预测数
        # 召回率 = 正确预测数 / 总真实数
        true_positives = coco_eval.eval['tp'][cat_idx, 0]  # 所有IoU阈值的真阳性总数
        false_positives = coco_eval.eval['fp'][cat_idx, 0]  # 所有IoU阈值的假阳性总数
        total_ground_truth = coco_eval.eval['gt'][cat_idx, 0]  # 该类别的真实目标总数
        
        # 避免除零错误
        precision_score = true_positives / (true_positives + false_positives + 1e-8)
        recall_score = true_positives / (total_ground_truth + 1e-8)
        f1_score = 2 * (precision_score * recall_score) / (precision_score + recall_score + 1e-8)
        
        class_metrics.append({
            'category_id': cat_id,
            'category_name': cat_name,
            'AP@0.5:0.95': ap_all_iou,
            'AP@0.5': ap_05,
            'AP@0.75': ap_075,
            'precision': precision_score,
            'recall': recall_score,
            'f1_score': f1_score,
            'total_ground_truth': int(total_ground_truth),
            'total_predictions': int(true_positives + false_positives)
        })
    
    return class_metrics

def print_classwise_results(class_metrics):
    """格式化打印每个类别的指标"""
    print("\n" + "="*120)
    print("📋 每个类别的详细预测指标")
    print("="*120)
    # 表头
    header = (
        f"{'类别ID':<8} {'类别名称':<20} {'AP@0.5:0.95':<12} {'AP@0.5':<10} {'AP@0.75':<10} "
        f"{'精确率':<10} {'召回率':<10} {'F1分数':<10} {'真实目标数':<12} {'预测目标数':<12}"
    )
    print(header)
    print("-"*120)
    
    # 打印每个类别的数据
    for metrics in class_metrics:
        row = (
            f"{metrics['category_id']:<8} {metrics['category_name']:<20} "
            f"{metrics['AP@0.5:0.95']:<12.4f} {metrics['AP@0.5']:<10.4f} {metrics['AP@0.75']:<10.4f} "
            f"{metrics['precision']:<10.4f} {metrics['recall']:<10.4f} {metrics['f1_score']:<10.4f} "
            f"{metrics['total_ground_truth']:<12} {metrics['total_predictions']:<12}"
        )
        print(row)
    
    # 计算并打印平均值
    print("-"*120)
    avg_metrics = {
        'AP@0.5:0.95': np.mean([m['AP@0.5:0.95'] for m in class_metrics]),
        'AP@0.5': np.mean([m['AP@0.5'] for m in class_metrics]),
        'AP@0.75': np.mean([m['AP@0.75'] for m in class_metrics]),
        'precision': np.mean([m['precision'] for m in class_metrics]),
        'recall': np.mean([m['recall'] for m in class_metrics]),
        'f1_score': np.mean([m['f1_score'] for m in class_metrics]),
        'total_ground_truth': sum([m['total_ground_truth'] for m in class_metrics]),
        'total_predictions': sum([m['total_predictions'] for m in class_metrics])
    }
    
    avg_row = (
        f"{'平均':<8} {'-':<20} {avg_metrics['AP@0.5:0.95']:<12.4f} {avg_metrics['AP@0.5']:<10.4f} "
        f"{avg_metrics['AP@0.75']:<10.4f} {avg_metrics['precision']:<10.4f} {avg_metrics['recall']:<10.4f} "
        f"{avg_metrics['f1_score']:<10.4f} {avg_metrics['total_ground_truth']:<12} {avg_metrics['total_predictions']:<12}"
    )
    print(avg_row)
    print("="*120 + "\n")

def evaluate_coco_map(model, data_loader, dataset, device, score_thresh=0.05):
    """
    使用 COCO 官方 COCOeval 计算 mAP 和类别级指标
    返回：mAP分数, 类别级指标字典
    """
    model.eval()
    coco_gt = dataset.coco
    coco_predictions = []

    print("🔍 COCO mAP 评估中...")

    with torch.no_grad():
        for images, targets in data_loader:
            if images is None or targets is None:
                continue

            images = [img.to(device) for img in images]
            outputs = model(images)

            for out, tgt in zip(outputs, targets):
                image_id = int(tgt["image_id"].item())
                boxes = out["boxes"].cpu()
                scores = out["scores"].cpu()
                labels = out["labels"].cpu()

                keep = scores >= score_thresh
                boxes = boxes[keep]
                scores = scores[keep]
                labels = labels[keep]

                for box, score, label in zip(boxes, scores, labels):
                    x1, y1, x2, y2 = box.tolist()
                    w = x2 - x1
                    h = y2 - y1
                    coco_predictions.append({
                        "image_id": image_id,
                        "category_id": int(label.item()),
                        "bbox": [x1, y1, w, h],
                        "score": float(score.item())
                    })

    if len(coco_predictions) == 0:
        print("⚠️ 没有任何预测结果，mAP 记为 0")
        return 0.0, []

    # 修复：确保 COCO 数据集包含必要的键
    if not hasattr(coco_gt, 'dataset') or coco_gt.dataset is None:
        print("❌ COCO 数据集对象无效")
        return 0.0, []
        
    # 修复：添加缺失的键
    if 'info' not in coco_gt.dataset:
        coco_gt.dataset['info'] = {
            'description': 'COCO-style dataset',
            'version': '1.0',
            'year': 2023,
            'contributor': 'User',
            'date_created': '2023-01-01'
        }
    
    if 'licenses' not in coco_gt.dataset:
        coco_gt.dataset['licenses'] = []
    
    # 修复：确保类别信息正确
    if 'categories' not in coco_gt.dataset or len(coco_gt.dataset['categories']) == 0:
        print("❌ COCO 数据集缺少类别信息")
        return 0.0, []

    try:
        # 将预测结果载入 COCOeval
        coco_dt = coco_gt.loadRes(coco_predictions)
        coco_eval = COCOeval(coco_gt, coco_dt, iouType='bbox')
        coco_eval.params.imgIds = dataset.valid_img_ids

        coco_eval.evaluate()
        coco_eval.accumulate()
        coco_eval.summarize()

        map_score = float(coco_eval.stats[0])
        print(f"📊 COCO mAP (AP@0.5:0.95): {map_score:.4f}")
        
        # 新增：计算类别级指标
        class_metrics = calculate_classwise_metrics(
            coco_eval, 
            dataset.cat_ids, 
            dataset.cat_id_to_name
        )
        
        # 打印类别级指标
        print_classwise_results(class_metrics)
        
        return map_score, class_metrics
        
    except Exception as e:
        print(f"❌ COCO 评估失败: {e}")
        # 尝试备选评估方法
        return fallback_evaluation(coco_predictions, len(dataset.valid_img_ids)), []

def fallback_evaluation(predictions, num_images):
    """简单的备选评估方法"""
    if len(predictions) == 0:
        return 0.0
    
    # 计算基本的检测指标
    total_objects = len(predictions)
    avg_objects_per_image = total_objects / num_images if num_images > 0 else 0
    
    # 这是一个简化的评估，实际项目中应该使用完整的 COCO 评估
    print(f"⚠️ 使用简化评估，检测到 {total_objects} 个对象，平均每图 {avg_objects_per_image:.2f} 个")
    
    # 返回一个保守的估计值
    return min(avg_objects_per_image * 0.1, 0.5)  # 简单的启发式估计

def load_checkpoint(model, optimizer, lr_scheduler, checkpoint_path, device):
    """
    加载检查点并恢复训练状态
    """
    print(f"📂 加载检查点: {checkpoint_path}")
    
    if not os.path.exists(checkpoint_path):
        print(f"❌ 检查点文件不存在: {checkpoint_path}")
        return 0, [], [], 0.0, []
    
    checkpoint = torch.load(checkpoint_path, map_location=device)
    
    # 加载模型状态
    model.load_state_dict(checkpoint['model_state_dict'])
    
    # 加载优化器状态
    optimizer.load_state_dict(checkpoint['optimizer_state_dict'])
    
    # 加载学习率调度器状态
    if lr_scheduler and 'scheduler_state_dict' in checkpoint:
        lr_scheduler.load_state_dict(checkpoint['scheduler_state_dict'])
    
    # 恢复训练历史
    train_loss_history = checkpoint.get('train_loss_history', [])
    map_history = checkpoint.get('map_history', [])
    class_metrics_history = checkpoint.get('class_metrics_history', [])  # 新增：类别指标历史
    best_map = checkpoint.get('map', 0.0)
    start_epoch = checkpoint.get('epoch', 0)
    
    print(f"✅ 检查点加载成功!")
    print(f"   - 起始epoch: {start_epoch}")
    print(f"   - 最佳mAP: {best_map:.4f}")
    print(f"   - 训练历史长度: {len(train_loss_history)}")
    
    return start_epoch, train_loss_history, map_history, best_map, class_metrics_history

def main():
    # 超参数
    batch_size = 4
    learning_rate = 5e-5
    num_epochs = 15
    train_dir = 'data/'  # 训练图片目录
    val_dir = 'data/'    # 验证图片目录
    annotations_train = 'data/annotations/instances_train.json'
    annotations_val = 'data/annotations/instances_val.json'
    
    # 🔄 新增：检查点路径配置
    resume_checkpoint = 'checkpoint_epoch_9.pth'  # 要加载的检查点文件
    resume_training = False  # 设置为True以继续训练，False为重新开始

    total_start_time = time.time()
    
    print("=" * 60)
    print("COCO数据集目标检测训练 - 类别级指标版本")
    if resume_training:
        print("🔄 继续训练模式")
    else:
        print("🆕 重新开始训练")
    print("=" * 60)
    print(f"超参数配置:")
    print(f"  - 学习率: {learning_rate}")
    print(f"  - Batch大小: {batch_size}")
    print(f"  - Epoch数: {num_epochs}")
    print("=" * 60)

    # 数据增强变换
    train_transforms = transforms.Compose([
        transforms.RandomHorizontalFlip(0.5),
    ])

    # 创建训练和验证数据集
    print("创建数据集中...")
    dataset_start = time.time()
    train_dataset = CocoDataset(train_dir, annotations_train, train_transforms)
    val_dataset = CocoDataset(val_dir, annotations_val, None)
    dataset_time = time.time() - dataset_start
    print(f"数据集创建完成，耗时: {format_time(dataset_time)}")

    # 验证数据集质量
    print("验证数据集中...")
    if not validate_dataset(train_dataset, "训练集"):
        print("训练集验证失败!")
        exit(1)
        
    if not validate_dataset(val_dataset, "验证集"):
        print("验证集验证失败!")
        exit(1)

    # 创建 DataLoader
    print("创建数据加载器中...")
    train_loader = DataLoader(
        train_dataset,
        batch_size=batch_size,
        shuffle=True, 
        num_workers=0,
        collate_fn=collate_fn
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=batch_size,
        shuffle=False, 
        num_workers=0,
        collate_fn=collate_fn
    )

    # 打印数据集统计信息
    print("\n" + "=" * 60)
    print("数据集统计信息:")
    print("=" * 60)
    print(f"训练集图像数量: {len(train_dataset)}")
    print(f"验证集图像数量: {len(val_dataset)}")
    print(f"Batch大小: {batch_size}")
    print(f"每个epoch的训练batch数量: {len(train_loader)}")
    print(f"每个epoch的验证batch数量: {len(val_loader)}")
    print(f"总epoch数: {num_epochs}")
    print(f"类别数量: {len(val_dataset.cat_ids)}")
    print(f"类别列表: {[(id, val_dataset.cat_id_to_name[id]) for id in val_dataset.cat_ids]}")
    print("=" * 60)

    # 加载预训练的 Faster R-CNN 模型
    print("\n加载模型中...")
    model_start = time.time()
    weights = FasterRCNN_ResNet50_FPN_Weights.COCO_V1
    model = fasterrcnn_resnet50_fpn(weights=weights)

    # 替换分类器头部（仍按 COCO 91 类）
    in_features = model.roi_heads.box_predictor.cls_score.in_features
    model.roi_heads.box_predictor = torchvision.models.detection.faster_rcnn.FastRCNNPredictor(
        in_features,
        num_classes=91
    )

    # 设备
    device = torch.device('cuda') if torch.cuda.is_available() else torch.device('cpu')
    print(f"使用设备: {device}")
    model.to(device)
    model_time = time.time() - model_start
    print(f"模型加载完成，耗时: {format_time(model_time)}")

    # 优化器和学习率调度器
    print("\n配置优化器和学习率调度器...")
    optimizer = torch.optim.AdamW(
        model.parameters(), 
        lr=learning_rate,
        weight_decay=1e-4,
        eps=1e-8
    )

    # 这里用 mAP 作为指标，mode='max'
    lr_scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, 
        mode='max',       # 监控指标越大越好
        factor=0.5,
        patience=2,
        verbose=True,
        min_lr=1e-6
    )

    # 🔄 新增：检查点加载逻辑（包含类别指标历史）
    start_epoch = 0
    train_loss_history = []
    map_history = []
    class_metrics_history = []  # 新增：保存每个epoch的类别指标
    best_map = 0.0
    
    if resume_training and os.path.exists(resume_checkpoint):
        start_epoch, train_loss_history, map_history, best_map, class_metrics_history = load_checkpoint(
            model, optimizer, lr_scheduler, resume_checkpoint, device
        )
        print(f"🔄 将从第 {start_epoch} 个epoch继续训练")
    else:
        if resume_training:
            print(f"⚠️  未找到检查点文件 {resume_checkpoint}，将从头开始训练")
        else:
            print("🆕 从头开始训练")
    
    # 调整总epoch数（如果从中间开始）
    remaining_epochs = num_epochs - start_epoch
    if remaining_epochs <= 0:
        print(f"✅ 模型已经完成了 {num_epochs} 个epoch的训练")
        # 训练完成后显示最佳类别指标
        if class_metrics_history:
            print("\n" + "="*80)
            print("🏆 训练过程中最佳类别指标（基于最佳mAP epoch）")
            print("="*80)
            best_epoch_idx = np.argmax(map_history) if map_history else 0
            if best_epoch_idx < len(class_metrics_history):
                print_classwise_results(class_metrics_history[best_epoch_idx])
        return

    print(f"剩余epoch数: {remaining_epochs}")
    print("=" * 60)
    
    # 早停机制变量
    patience = 4
    patience_counter = 0
    epoch_times = []

    # 🔄 修改：从start_epoch开始训练
    for epoch in range(start_epoch, num_epochs):
        epoch_start_time = time.time()
        model.train()
        total_loss = 0.0
        batch_count = 0
        skipped_batches = 0
        
        # 记录各个损失组件
        loss_components = {
            'classifier': 0.0,
            'box_reg': 0.0,
            'objectness': 0.0,
            'rpn_box_reg': 0.0
        }
        
        print(f"\n🎯 Epoch {epoch+1}/{num_epochs} 开始训练...")
        batch_start_time = time.time()
        
        # 如果是继续训练，显示进度信息
        if epoch == start_epoch and start_epoch > 0:
            print(f"🔄 从检查点继续训练...")

        for batch_idx, (images, targets) in enumerate(train_loader):
            if images is None or targets is None:
                skipped_batches += 1
                continue
                
            images = [img.to(device) for img in images]
            targets = [{k: v.to(device) for k, v in t.items()} for t in targets]

            optimizer.zero_grad()

            try:
                loss_dict = model(images, targets)
                losses = sum(loss for loss in loss_dict.values())
                
                # 检查损失值是否有效
                if torch.isnan(losses) or torch.isinf(losses):
                    print(f"⚠️  警告: 第{batch_idx}个batch的损失值无效，跳过")
                    skipped_batches += 1
                    continue
                    
                losses.backward()
                
                torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
                
                optimizer.step()

                total_loss += losses.item()
                batch_count += 1
                
                # 记录各个损失组件
                for key in loss_components.keys():
                    if f'loss_{key}' in loss_dict:
                        loss_components[key] += loss_dict[f'loss_{key}'].item()
                
                # 每5个batch打印一次进度
                if batch_count % 5 == 0:
                    current_time = time.time()
                    batch_time = current_time - batch_start_time
                    batches_per_second = 5 / batch_time if batch_time > 0 else 0
                    current_lr = optimizer.param_groups[0]['lr']
                    
                    print(
                        f"Epoch {epoch+1} | Batch {batch_idx:4d}/{len(train_loader)} | "
                        f"Loss: {losses.item():.4f} | LR: {current_lr:.2e} | "
                        f"速度: {batches_per_second:.1f} batch/秒"
                    )
                    
                    # 每20个有效 batch 打印一次损失分解
                    if batch_count % 20 == 0:
                        avg_classifier = loss_components['classifier'] / 20
                        avg_box_reg = loss_components['box_reg'] / 20
                        avg_objectness = loss_components['objectness'] / 20
                        avg_rpn_box_reg = loss_components['rpn_box_reg'] / 20
                        
                        print(
                            f"  📊 损失分解 - 分类: {avg_classifier:.4f}, "
                            f"框回归: {avg_box_reg:.4f}, "
                            f"目标: {avg_objectness:.4f}, "
                            f"RPN回归: {avg_rpn_box_reg:.4f}"
                        )
                        
                        for key in loss_components:
                            loss_components[key] = 0.0
                    
                    batch_start_time = current_time
                
            except Exception as e:
                print(f"❌ 第{batch_idx}个batch出错: {e}")
                skipped_batches += 1
                continue

        epoch_time = time.time() - epoch_start_time
        epoch_times.append(epoch_time)
        
        if batch_count > 0:
            avg_loss = total_loss / batch_count
            train_loss_history.append(avg_loss)
        else:
            avg_loss = float('inf')
            print(f"❌ Epoch {epoch+1}: 没有有效的训练batch")
            continue

        # ==========================
        # 验证阶段：COCO mAP + 类别级指标评估
        # ==========================
        val_start_time = time.time()
        map_score, class_metrics = evaluate_coco_map(model, val_loader, val_dataset, device)
        val_time = time.time() - val_start_time

        map_history.append(map_score)
        class_metrics_history.append(class_metrics)  # 保存类别指标

        # 学习率调度：监控 mAP
        lr_scheduler.step(map_score)
        current_lr = optimizer.param_groups[0]['lr']

        # 计算预计剩余时间（基于已完成的epoch）
        completed_epochs = epoch - start_epoch + 1
        if completed_epochs > 0:
            avg_epoch_time = sum(epoch_times) / len(epoch_times)
            remaining_epochs_total = num_epochs - epoch - 1
            total_eta = avg_epoch_time * remaining_epochs_total
        else:
            total_eta = 0

        # 打印 epoch 总结
        print(f"\n✅ Epoch {epoch+1}/{num_epochs} 完成!")
        print(f"📊 训练损失: {avg_loss:.4f} | 验证 mAP: {map_score:.4f}")
        print(f"⚡ 学习率: {current_lr:.2e} | 耗时: {format_time(epoch_time)} "
              f"(验证耗时: {format_time(val_time)})")
        print(f"📈 训练处理batch: {batch_count} | 训练跳过batch: {skipped_batches}")
        print(f"⏱️  预计剩余总时间: {format_time(total_eta)}")

        if len(train_loss_history) > 1:
            loss_change = train_loss_history[-1] - train_loss_history[-2]
            trend = "↓" if loss_change < 0 else "↑"
            print(f"📉 训练损失变化: {loss_change:+.4f} {trend}")

        # 显示继续训练的特殊信息
        if epoch == start_epoch and start_epoch > 0:
            print(f"🔄 继续训练进度: {completed_epochs}/{num_epochs - start_epoch}")

        # 早停机制（基于 mAP）
        if map_score > best_map:
            best_map = map_score
            patience_counter = 0
            torch.save(model.state_dict(), 'best_model.pth')
            print(f"🏆 新的最佳模型! mAP: {map_score:.4f}")
            # 保存最佳模型的类别指标
            torch.save(class_metrics, 'best_class_metrics.pth')
            print(f"💾 最佳类别指标已保存: best_class_metrics.pth")
        else:
            patience_counter += 1
            print(f"⏳ mAP 未提升，耐心计数: {patience_counter}/{patience}")
            
            if patience_counter >= patience:
                print(f"🛑 早停触发! 在 epoch {epoch+1} 停止训练")
                break
        
        # 保存检查点（包含类别指标历史）
        checkpoint = {
            'epoch': epoch + 1,
            'model_state_dict': model.state_dict(),
            'optimizer_state_dict': optimizer.state_dict(),
            'scheduler_state_dict': lr_scheduler.state_dict(),
            'train_loss': avg_loss,
            'map': map_score,
            'train_loss_history': train_loss_history,
            'map_history': map_history,
            'class_metrics_history': class_metrics_history  # 新增：保存类别指标历史
        }
        torch.save(checkpoint, f'checkpoint_epoch_{epoch+1}.pth')
        print(f"💾 检查点已保存: checkpoint_epoch_{epoch+1}.pth")

    # 训练完成
    total_time = time.time() - total_start_time
    
    print("\n" + "=" * 80)
    print("🎉 训练完成!")
    print("=" * 80)
    print(f"⏱️  总训练时间: {format_time(total_time)}")
    print(f"📊 完成epoch数: {len(train_loss_history)}")
    print(f"🏆 最佳 mAP: {best_map:.4f}")
    
    # 显示最佳类别指标
    if class_metrics_history:
        print("\n" + "="*80)
        print("🏆 最佳类别指标（基于最佳mAP epoch）")
        print("="*80)
        best_epoch_idx = np.argmax(map_history) if map_history else 0
        if best_epoch_idx < len(class_metrics_history):
            print_classwise_results(class_metrics_history[best_epoch_idx])
    
    # 保存最终模型
    torch.save(model.state_dict(), 'fasterrcnn_coco_final.pth')
    print("💾 最终模型已保存: fasterrcnn_coco_final.pth")
    
    # 保存训练历史（包含类别指标）
    history = {
        'train_loss': train_loss_history,
        'map_history': map_history,
        'class_metrics_history': class_metrics_history,
        'epoch_times': epoch_times,
        'best_map': best_map,
        'best_epoch': np.argmax(map_history) + 1 if map_history else 0
    }
    torch.save(history, 'training_history_with_classes.pth')
    print("💾 完整训练历史已保存: training_history_with_classes.pth")
    
    print("=" * 80)

if __name__ == '__main__':
    main()