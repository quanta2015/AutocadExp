import torch
import torchvision
from torch.utils.data import DataLoader
from pycocotools.coco import COCO
import os
from torchvision.models.detection import fasterrcnn_resnet50_fpn
from torchvision.models.detection import FasterRCNN_ResNet50_FPN_Weights
from torchvision import transforms
import warnings
warnings.filterwarnings('ignore')

# 检查GPU可用性并设置设备
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"Using device: {device}")
if torch.cuda.is_available():
    print(f"GPU: {torch.cuda.get_device_name(0)}")
    print(f"CUDA version: {torch.version.cuda}")

# 自定义collate_fn来处理批量数据
def collate_fn(batch):
    # 过滤掉None值（无效样本）
    batch = [item for item in batch if item is not None]
    
    if len(batch) == 0:
        # 返回一个空的batch，让DataLoader跳过
        return None, None
    
    images, targets = zip(*batch)
    
    # 堆叠图像
    images = torch.stack(images, 0)
    
    return images, list(targets)

# 数据验证函数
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

# 定义一些超参数
batch_size = 4
learning_rate = 1e-4
num_epochs = 10
train_dir = 'data/'  # 图片训练集目录
val_dir = 'data/'  # 图片验证集目录
annotations_train = 'data/annotations/instances_train.json'  # 训练集标注文件
annotations_val = 'data/annotations/instances_val.json'  # 验证集标注文件

# 数据增强变换
train_transforms = transforms.Compose([
    transforms.RandomHorizontalFlip(0.5),
])

# 加载COCO训练数据集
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
                "image_id": torch.tensor([img_id])
            }

            return image, target
            
        except Exception as e:
            print(f"Error loading image {idx}: {e}")
            return None

# 创建训练和验证数据集
print("Creating datasets...")
train_dataset = CocoDataset(train_dir, annotations_train, train_transforms)
val_dataset = CocoDataset(val_dir, annotations_val, None)

# 验证数据集
print("Validating datasets...")
if not validate_dataset(train_dataset, "Training set"):
    print("Training set validation failed!")
    exit(1)
    
if not validate_dataset(val_dataset, "Validation set"):
    print("Validation set validation failed!")
    exit(1)

# 创建数据加载器
train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True, num_workers=2, collate_fn=collate_fn, 
                          pin_memory=True if torch.cuda.is_available() else False)
val_loader = DataLoader(val_dataset, batch_size=batch_size, shuffle=False, num_workers=2, collate_fn=collate_fn,
                       pin_memory=True if torch.cuda.is_available() else False)

# 加载预训练的Faster R-CNN模型
print("Loading model...")
weights = FasterRCNN_ResNet50_FPN_Weights.COCO_V1
model = fasterrcnn_resnet50_fpn(weights=weights)

# 替换分类器头部
in_features = model.roi_heads.box_predictor.cls_score.in_features
model.roi_heads.box_predictor = torchvision.models.detection.faster_rcnn.FastRCNNPredictor(in_features, num_classes=91)  # coco有80类对象类别 + 1背景

# 将模型迁移到GPU
model.to(device)

# 如果使用多GPU，使用DataParallel
if torch.cuda.device_count() > 1:
    print(f"Using {torch.cuda.device_count()} GPUs!")
    model = torch.nn.DataParallel(model)

# 优化器
optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)

# 学习率调度器
lr_scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=3, gamma=0.1)

# 训练循环
print("Starting training...")
for epoch in range(num_epochs):
    model.train()
    total_loss = 0
    batch_count = 0
    
    for batch_idx, (images, targets) in enumerate(train_loader):
        # 跳过空batch
        if images is None or targets is None:
            continue
        
        # 清空CUDA缓存（可选，有助于内存管理）
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            
        # 移动到设备
        images = images.to(device, non_blocking=True)
        
        # 将每个target字典中的tensor移动到GPU
        gpu_targets = []
        for target in targets:
            gpu_target = {}
            for key, value in target.items():
                gpu_target[key] = value.to(device, non_blocking=True)
            gpu_targets.append(gpu_target)
        
        targets = gpu_targets

        optimizer.zero_grad()

        try:
            # 训练步骤
            loss_dict = model(images, targets)
            losses = sum(loss for loss in loss_dict.values())
            
            # 检查损失值是否有效
            if torch.isnan(losses) or torch.isinf(losses):
                print(f"Warning: Invalid loss value in batch {batch_idx}, skipping")
                continue
                
            losses.backward()
            
            # 梯度裁剪
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            
            optimizer.step()

            total_loss += losses.item()
            batch_count += 1
            
            if batch_idx % 10 == 0:
                current_lr = optimizer.param_groups[0]['lr']
                print(f"Epoch {epoch+1}, Batch {batch_idx}, Loss: {losses.item():.4f}, LR: {current_lr:.6f}")
            
        except Exception as e:
            print(f"Error in batch {batch_idx}: {e}")
            continue

    # 更新学习率
    lr_scheduler.step()
    
    if batch_count > 0:
        avg_loss = total_loss / batch_count
        print(f"Epoch {epoch+1}/{num_epochs}, Average Loss: {avg_loss:.4f}")
    else:
        print(f"Epoch {epoch+1}/{num_epochs}: No valid batches")

    # 验证循环
    model.eval()
    val_loss = 0
    val_batch_count = 0
    
    with torch.no_grad():
        for images, targets in val_loader:
            if images is None or targets is None:
                continue
                
            # 清空CUDA缓存
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                
            images = images.to(device, non_blocking=True)
            
            # 将每个target字典中的tensor移动到GPU
            gpu_targets = []
            for target in targets:
                gpu_target = {}
                for key, value in target.items():
                    gpu_target[key] = value.to(device, non_blocking=True)
                gpu_targets.append(gpu_target)
            
            targets = gpu_targets
            
            try:
                loss_dict = model(images, targets)
                losses = sum(loss for loss in loss_dict.values())
                
                if not (torch.isnan(losses) or torch.isinf(losses)):
                    val_loss += losses.item()
                    val_batch_count += 1
                    
            except Exception as e:
                print(f"Validation error: {e}")
                continue

    if val_batch_count > 0:
        avg_val_loss = val_loss / val_batch_count
        print(f"Validation loss after epoch {epoch+1}: {avg_val_loss:.4f}")
    else:
        print(f"No valid validation batches in epoch {epoch+1}")
    
    # 保存检查点
    checkpoint = {
        'epoch': epoch + 1,
        'model_state_dict': model.module.state_dict() if hasattr(model, 'module') else model.state_dict(),
        'optimizer_state_dict': optimizer.state_dict(),
        'loss': avg_loss if batch_count > 0 else float('inf'),
        'lr_scheduler_state_dict': lr_scheduler.state_dict()
    }
    torch.save(checkpoint, f'checkpoint_epoch_{epoch+1}.pth')
    print(f"Checkpoint saved for epoch {epoch+1}")

# 保存最终模型
if hasattr(model, 'module'):
    # 如果是多GPU训练，保存模型时去掉module前缀
    torch.save(model.module.state_dict(), 'fasterrcnn_coco_final.pth')
else:
    torch.save(model.state_dict(), 'fasterrcnn_coco_final.pth')
    
print("Training completed and model saved!")

# 打印GPU内存使用情况（如果可用）
if torch.cuda.is_available():
    print(f"GPU memory allocated: {torch.cuda.memory_allocated(0) / 1024**3:.2f} GB")
    print(f"GPU memory cached: {torch.cuda.memory_reserved(0) / 1024**3:.2f} GB")