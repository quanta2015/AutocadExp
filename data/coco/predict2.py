import torch
import torchvision
from torchvision import transforms
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import warnings
from torchvision.ops import nms
import os
import math

warnings.filterwarnings('ignore')

# 解除PIL像素限制
Image.MAX_IMAGE_PIXELS = None

def load_trained_model(checkpoint_path='best_model.pth'):
    """加载训练好的Faster R-CNN模型（处理类别不匹配问题）"""
    print("📥 加载模型中...")
    
    # 首先尝试创建91个类别的模型（与检查点匹配）
    try:
        # 方法1：使用91个类别的模型结构
        model = torchvision.models.detection.fasterrcnn_resnet50_fpn(num_classes=91)
        checkpoint = torch.load(checkpoint_path, map_location='cpu')
        
        # 检查检查点格式
        if 'model_state_dict' in checkpoint:
            model.load_state_dict(checkpoint['model_state_dict'])
        else:
            model.load_state_dict(checkpoint)
        
        print("✅ 使用91类别模型结构加载成功")
        
    except RuntimeError as e:
        if "size mismatch" in str(e):
            print("⚠️  检测到类别不匹配，尝试调整模型结构...")
            # 方法2：创建与检查点匹配的模型结构
            model = torchvision.models.detection.fasterrcnn_resnet50_fpn(weights=None)
            
            # 手动调整分类器头以匹配检查点
            in_features = model.roi_heads.box_predictor.cls_score.in_features
            num_classes = 91  # 根据错误信息，检查点使用91个类别
            
            model.roi_heads.box_predictor = torchvision.models.detection.faster_rcnn.FastRCNNPredictor(
                in_features, num_classes
            )
            
            checkpoint = torch.load(checkpoint_path, map_location='cpu')
            if 'model_state_dict' in checkpoint:
                model.load_state_dict(checkpoint['model_state_dict'])
            else:
                model.load_state_dict(checkpoint)
            
            print("✅ 已调整模型结构并成功加载")
        else:
            raise e
    
    model.eval()
    print("✅ 模型加载完成，进入评估模式")
    return model

def split_image_into_1024_tiles(image, overlap=128):
    """将图片分割成1024x1024的tile，与训练时保持一致"""
    width, height = image.size
    tile_size = 1024  # 固定tile尺寸为1024x1024
    
    # 计算tile数量
    num_cols = math.ceil((width - overlap) / (tile_size - overlap))
    num_rows = math.ceil((height - overlap) / (tile_size - overlap))
    
    tiles = []
    positions = []
    
    print(f"🖼️  原图尺寸: {width}x{height}")
    print(f"🧩 分割为 {num_rows}x{num_cols} = {num_rows * num_cols} 个1024x1024的tile")
    print(f"📏 重叠区域: {overlap}像素")
    
    for row in range(num_rows):
        for col in range(num_cols):
            # 计算tile位置（考虑重叠）
            x_start = col * (tile_size - overlap)
            y_start = row * (tile_size - overlap)
            
            # 确保不超出图像边界
            x_end = min(x_start + tile_size, width)
            y_end = min(y_start + tile_size, height)
            
            # 如果tile太小，跳过
            if x_end - x_start < 100 or y_end - y_start < 100:
                continue
                
            # 提取tile
            tile = image.crop((x_start, y_start, x_end, y_end))
            
            # 如果tile不是1024x1024，填充到1024x1024
            if tile.size != (tile_size, tile_size):
                # 创建新的1024x1024的tile，用黑色填充
                new_tile = Image.new('RGB', (tile_size, tile_size), (0, 0, 0))
                new_tile.paste(tile, (0, 0))
                tile = new_tile
            
            tiles.append(tile)
            positions.append((x_start, y_start, x_end, y_end))
    
    return tiles, positions

def predict_tile(model, tile, device, confidence_threshold=0.5):
    """对单个tile进行预测"""
    # 图像预处理
    transform = transforms.Compose([
        transforms.ToTensor(),
    ])
    
    # 转换为Tensor并添加batch维度
    tile_tensor = transform(tile).unsqueeze(0).to(device)
    
    # 预测
    with torch.no_grad():
        predictions = model(tile_tensor)
    
    return predictions[0]  # 返回第一个batch的结果

def merge_tile_predictions(all_predictions, all_positions, original_size, iou_threshold=0.5):
    """合并所有tile的预测结果"""
    all_boxes = []
    all_scores = []
    all_labels = []
    
    for i, (prediction, (x_start, y_start, x_end, y_end)) in enumerate(zip(all_predictions, all_positions)):
        if len(prediction['boxes']) == 0:
            continue
            
        # 将tile坐标转换为原图坐标
        boxes = prediction['boxes'].cpu()
        scores = prediction['scores'].cpu()
        labels = prediction['labels'].cpu()
        
        # 转换坐标
        boxes[:, 0] += x_start  # x1
        boxes[:, 1] += y_start  # y1
        boxes[:, 2] += x_start  # x2
        boxes[:, 3] += y_start  # y3
        
        # 确保坐标不超出原图边界
        boxes[:, 0] = torch.clamp(boxes[:, 0], 0, original_size[0])
        boxes[:, 1] = torch.clamp(boxes[:, 1], 0, original_size[1])
        boxes[:, 2] = torch.clamp(boxes[:, 2], 0, original_size[0])
        boxes[:, 3] = torch.clamp(boxes[:, 3], 0, original_size[1])
        
        # 过滤掉无效的框（宽度或高度为0）
        valid_mask = (boxes[:, 2] > boxes[:, 0] + 1) & (boxes[:, 3] > boxes[:, 1] + 1)
        boxes = boxes[valid_mask]
        scores = scores[valid_mask]
        labels = labels[valid_mask]
        
        if len(boxes) > 0:
            all_boxes.append(boxes)
            all_scores.append(scores)
            all_labels.append(labels)
            print(f"  ✅ Tile {i+1}: 检测到 {len(boxes)} 个目标")
    
    if len(all_boxes) == 0:
        return {
            'boxes': torch.tensor([]),
            'labels': torch.tensor([]),
            'scores': torch.tensor([])
        }
    
    # 合并所有检测结果
    all_boxes = torch.cat(all_boxes, dim=0)
    all_scores = torch.cat(all_scores, dim=0)
    all_labels = torch.cat(all_labels, dim=0)
    
    # 应用非极大值抑制(NMS)去除重复检测
    if len(all_boxes) > 0:
        keep = nms(all_boxes, all_scores, iou_threshold)
        all_boxes = all_boxes[keep]
        all_scores = all_scores[keep]
        all_labels = all_labels[keep]
    
    return {
        'boxes': all_boxes,
        'labels': all_labels,
        'scores': all_scores
    }

def predict_with_tiling(model, image_path, confidence_threshold=0.5, overlap=128, batch_size=4):
    """使用分块方法对图片进行预测（与训练时相同的tiling策略）"""
    print(f"🔍 对图片 {image_path} 进行分块预测...")
    
    # 打开图片
    image = Image.open(image_path).convert("RGB")
    original_size = image.size
    
    print(f"📐 原图尺寸: {original_size}")
    
    # 分割图片为1024x1024的tile
    tiles, positions = split_image_into_1024_tiles(image, overlap)
    
    if len(tiles) == 0:
        print("❌ 未能生成有效的tile")
        return None
    
    # 设备
    device = next(model.parameters()).device
    
    all_predictions = []
    
    # 分批处理tile
    for i in range(0, len(tiles), batch_size):
        batch_tiles = tiles[i:i+batch_size]
        batch_positions = positions[i:i+batch_size]
        
        print(f"🔄 处理tile批次 {i//batch_size + 1}/{(len(tiles)-1)//batch_size + 1}")
        
        batch_predictions = []
        for j, tile in enumerate(batch_tiles):
            try:
                prediction = predict_tile(model, tile, device, confidence_threshold)
                batch_predictions.append(prediction)
            except Exception as e:
                print(f"⚠️  Tile {i+j} 处理失败: {e}")
                # 添加空的预测结果
                batch_predictions.append({
                    'boxes': torch.tensor([]),
                    'labels': torch.tensor([]),
                    'scores': torch.tensor([])
                })
        
        # 合并当前批次的预测结果
        batch_merged = merge_tile_predictions(batch_predictions, batch_positions, original_size)
        all_predictions.append(batch_merged)
    
    # 合并所有批次的预测结果
    if len(all_predictions) == 0:
        final_predictions = {
            'boxes': torch.tensor([]),
            'labels': torch.tensor([]),
            'scores': torch.tensor([])
        }
    else:
        # 合并所有批次的框、分数和标签
        all_boxes = torch.cat([p['boxes'] for p in all_predictions if len(p['boxes']) > 0], dim=0)
        all_scores = torch.cat([p['scores'] for p in all_predictions if len(p['scores']) > 0], dim=0)
        all_labels = torch.cat([p['labels'] for p in all_predictions if len(p['labels']) > 0], dim=0)
        
        # 最终的非极大值抑制
        if len(all_boxes) > 0:
            keep = nms(all_boxes, all_scores, iou_threshold=0.5)
            final_boxes = all_boxes[keep]
            final_scores = all_scores[keep]
            final_labels = all_labels[keep]
            
            # 过滤低置信度检测
            keep = final_scores > confidence_threshold
            final_boxes = final_boxes[keep]
            final_scores = final_scores[keep]
            final_labels = final_labels[keep]
        else:
            final_boxes = all_boxes
            final_scores = all_scores
            final_labels = all_labels
    
    print(f"✅ 分块检测完成！找到 {len(final_boxes)} 个目标")
    
    return {
        'boxes': final_boxes.cpu(),
        'labels': final_labels.cpu(),
        'scores': final_scores.cpu(),
        'image': image,
        'original_size': original_size
    }

def calculate_font_size(image_size, base_size=10):
    """根据图片尺寸计算合适的字体大小"""
    # 根据图片的最大边长计算字体大小
    max_dim = max(image_size)
    # 基础字体大小，根据图片尺寸调整
    font_size = int(base_size * (max_dim / 5000))  # 假设5000像素为基准
    return max(font_size, 8)  # 最小字体大小为8

def calculate_line_width(image_size, base_width=1):
    """根据图片尺寸计算合适的线条宽度"""
    # 根据图片的最大边长计算线条宽度
    max_dim = max(image_size)
    # 基础线条宽度，根据图片尺寸调整
    line_width = int(base_width * (max_dim / 5000))  # 假设5000像素为基准
    return max(line_width, 1)  # 最小线宽为1

def visualize_detections_high_res(image, predictions, confidence_threshold=0.5, save_path='result.png'):
    """高分辨率可视化检测结果，保持原图尺寸"""
    print("🎨 生成高分辨率可视化结果...")
    
    # 使用你提供的自定义类别
    custom_classes = {
        1: 'L01', 2: 'L02', 3: 'L03', 4: 'L04', 5: 'L05',
        6: 'SW01', 7: 'SW02', 8: 'SW03', 9: 'ST01', 10: 'ST02',
        11: 'ST03', 12: 'ST04', 13: 'ST05', 14: 'SW04', 15: 'SW05',
        16: 'L06', 17: 'L07', 18: 'L08', 19: 'L09', 20: 'L10'
    }
    
    # 创建原图副本
    result_image = image.copy()
    draw = ImageDraw.Draw(result_image)
    
    # 计算合适的字体大小和线条宽度（减小尺寸）
    font_size = calculate_font_size(image.size, base_size=8)  # 减小基础字体大小
    line_width = calculate_line_width(image.size, base_width=1)  # 减小基础线条宽度
    
    # 尝试加载字体
    try:
        # 尝试使用系统字体
        font = ImageFont.truetype("Arial.ttf", font_size)
    except:
        try:
            # 尝试其他常见字体
            font = ImageFont.truetype("DejaVuSans.ttf", font_size)
        except:
            # 使用默认字体
            font = ImageFont.load_default()
    
    # 颜色映射
    colors = [
        (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255),
        (0, 255, 255), (255, 128, 0), (128, 255, 0), (0, 255, 128), (128, 0, 255),
        (255, 0, 128), (0, 128, 255), (255, 128, 128), (128, 255, 128), (128, 128, 255),
        (255, 255, 128), (255, 128, 255), (128, 255, 255), (192, 192, 192), (128, 128, 128)
    ]
    
    detection_count = 0
    
    for i, (box, label, score) in enumerate(zip(predictions['boxes'], predictions['labels'], predictions['scores'])):
        if score > confidence_threshold:
            # 映射标签到你的自定义类别
            original_label = int(label.item())
            mapped_label = original_label  # 默认使用原始标签
            
            # 如果标签不在1-20范围内，进行映射
            if not (1 <= original_label <= 20):
                # 简单的映射策略：取模20，确保在1-20范围内
                mapped_label = (original_label % 20) or 20
                print(f"⚠️  标签 {original_label} 超出范围，映射为 {mapped_label}")
            
            detection_count += 1
            x1, y1, x2, y2 = box.numpy()
            
            # 选择颜色（根据映射后的类别ID）
            color_idx = (mapped_label - 1) % 20  # 标签从1开始，索引从0开始
            color = colors[color_idx]
            
            # 绘制边界框（使用更细的线条）
            draw.rectangle([x1, y1, x2, y2], outline=color, width=line_width)
            
            # 添加标签（只显示类别名称，不显示置信度）
            class_name = custom_classes.get(mapped_label, f'类别{mapped_label}')
            label_text = f'{class_name}'  # 去掉置信度显示
            
            # 计算文本尺寸
            try:
                bbox = draw.textbbox((0, 0), label_text, font=font)
                text_width = bbox[2] - bbox[0]
                text_height = bbox[3] - bbox[1]
            except:
                # 如果无法获取文本尺寸，使用估计值
                text_width = len(label_text) * font_size * 0.6
                text_height = font_size
            
            # 绘制标签背景（更小的背景）
            draw.rectangle([x1, y1 - text_height - 3, x1 + text_width + 6, y1], 
                          fill=color)
            
            # 添加文本（更小的字体）
            draw.text((x1 + 3, y1 - text_height - 1), label_text, fill=(255, 255, 255), font=font)
    
    # 添加统计信息（更小的字体）
    stats_text = f'检测到 {detection_count} 个目标'
    try:
        bbox = draw.textbbox((0, 0), stats_text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
    except:
        text_width = len(stats_text) * font_size * 0.6
        text_height = font_size
    
    # 绘制统计信息背景（更小的背景）
    margin = 5
    draw.rectangle([margin, margin, margin + text_width + 10, margin + text_height + 5], 
                  fill=(0, 0, 0, 128))
    
    # 添加统计信息文本
    draw.text((margin + 5, margin + 2), stats_text, fill=(255, 255, 255), font=font)
    
    # 保存结果（保持原图分辨率）
    result_image.save(save_path, dpi=(300, 300))  # 设置高DPI
    print(f"💾 高分辨率结果已保存为: {save_path}")
    print(f"📐 输出图片尺寸: {result_image.size}")
    
    # 同时保存一个预览图（较小尺寸，用于显示）
    preview_size = (min(2000, result_image.width), min(2000, result_image.height))
    preview_image = result_image.copy()
    if max(preview_size) < max(result_image.size):
        preview_image.thumbnail(preview_size, Image.Resampling.LANCZOS)
        preview_path = save_path.replace('.png', '_preview.png')
        preview_image.save(preview_path)
        print(f"👀 预览图已保存为: {preview_path}")
    
    return detection_count, result_image

def print_detection_details(predictions, confidence_threshold=0.5):
    """打印检测到的目标详细信息"""
    print("\n" + "="*50)
    print("📊 检测结果详情")
    print("="*50)
    
    # 使用你提供的自定义类别
    custom_classes = {
        1: 'L01', 2: 'L02', 3: 'L03', 4: 'L04', 5: 'L05',
        6: 'SW01', 7: 'SW02', 8: 'SW03', 9: 'ST01', 10: 'ST02',
        11: 'ST03', 12: 'ST04', 13: 'ST05', 14: 'SW04', 15: 'SW05',
        16: 'L06', 17: 'L07', 18: 'L08', 19: 'L09', 20: 'L10'
    }
    
    high_confidence_detections = 0
    medium_confidence_detections = 0
    class_counts = {class_name: 0 for class_name in custom_classes.values()}
    
    for i, (box, label, score) in enumerate(zip(predictions['boxes'], predictions['labels'], predictions['scores'])):
        if score > confidence_threshold:
            # 映射标签
            original_label = int(label.item())
            mapped_label = original_label if 1 <= original_label <= 20 else (original_label % 20) or 20
            
            class_name = custom_classes.get(mapped_label, f'类别{mapped_label}')
            
            # 统计各类别数量
            if class_name in class_counts:
                class_counts[class_name] += 1
            
            x1, y1, x2, y2 = box.numpy()
            
            confidence_level = "高" if score > 0.7 else "中" if score > 0.5 else "低"
            if score > 0.7:
                high_confidence_detections += 1
            else:
                medium_confidence_detections += 1
            
            print(f"目标 {i+1}:")
            print(f"  - 类别: {class_name} (映射后ID: {mapped_label}, 原始ID: {original_label})")
            print(f"  - 置信度: {score:.4f} ({confidence_level}置信度)")
            print(f"  - 位置: [{x1:.1f}, {y1:.1f}, {x2:.1f}, {y2:.1f}]")
            print(f"  - 尺寸: {x2-x1:.1f} × {y2-y1:.1f} 像素")
            print("-" * 30)
    
    # 打印类别统计
    print("\n📈 类别统计:")
    for class_name, count in class_counts.items():
        if count > 0:
            print(f"  - {class_name}: {count} 个")
    
    print(f"\n📊 置信度统计:")
    print(f"  - 高置信度(>0.7): {high_confidence_detections} 个")
    print(f"  - 中置信度(0.5-0.7): {medium_confidence_detections} 个")
    print(f"  - 总计: {high_confidence_detections + medium_confidence_detections} 个")

def save_detection_results(predictions, output_file='detection_results.txt', confidence_threshold=0.5):
    """将检测结果保存到文本文件"""
    # 使用你提供的自定义类别
    custom_classes = {
        1: 'L01', 2: 'L02', 3: 'L03', 4: 'L04', 5: 'L05',
        6: 'SW01', 7: 'SW02', 8: 'SW03', 9: 'ST01', 10: 'ST02',
        11: 'ST03', 12: 'ST04', 13: 'ST05', 14: 'SW04', 15: 'SW05',
        16: 'L06', 17: 'L07', 18: 'L08', 19: 'L09', 20: 'L10'
    }
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("目标检测结果详情\n")
        f.write("=" * 50 + "\n\n")
        
        detection_count = 0
        class_counts = {class_name: 0 for class_name in custom_classes.values()}
        
        for i, (box, label, score) in enumerate(zip(predictions['boxes'], predictions['labels'], predictions['scores'])):
            if score > confidence_threshold:
                detection_count += 1
                # 映射标签
                original_label = int(label.item())
                mapped_label = original_label if 1 <= original_label <= 20 else (original_label % 20) or 20
                
                class_name = custom_classes.get(mapped_label, f'类别{mapped_label}')
                
                # 统计各类别数量
                if class_name in class_counts:
                    class_counts[class_name] += 1
                
                x1, y1, x2, y2 = box.numpy()
                
                f.write(f"目标 {i+1}:\n")
                f.write(f"  类别: {class_name} (映射后ID: {mapped_label}, 原始ID: {original_label})\n")
                f.write(f"  置信度: {score:.4f}\n")
                f.write(f"  位置: [{x1:.1f}, {y1:.1f}, {x2:.1f}, {y2:.1f}]\n")
                f.write(f"  尺寸: {x2-x1:.1f} × {y2-y1:.1f} 像素\n")
                f.write("-" * 30 + "\n")
        
        # 写入统计信息
        f.write("\n统计信息:\n")
        f.write("=" * 30 + "\n")
        f.write(f"检测到的目标总数: {detection_count}\n\n")
        
        f.write("各类别数量统计:\n")
        for class_name, count in class_counts.items():
            if count > 0:
                f.write(f"  {class_name}: {count} 个\n")
    
    print(f"💾 检测详情已保存为: {output_file}")

def main():
    """主函数"""
    print("="*60)
    print("🎯 Faster R-CNN 目标检测推理（1024x1024分块处理）")
    print("="*60)
    
    # 配置参数
    input_image_path = "input.png"      # 输入图片路径
    output_image_path = "result.png"   # 输出结果图片路径
    result_text_path = "detection_results.txt"  # 输出文本结果路径
    model_path = "best_model.pth"      # 模型路径
    confidence_threshold = 0.5         # 置信度阈值
    
    # 分块参数（与训练时保持一致）
    tile_size = 1024    # 固定tile大小为1024x1024
    overlap = 128       # tile之间的重叠区域
    batch_size = 4      # 批量处理大小
    
    print(f"📁 输入图片: {input_image_path}")
    print(f"💾 模型文件: {model_path}")
    print(f"🎯 置信度阈值: {confidence_threshold}")
    print(f"💡 输出图片: {output_image_path}")
    print(f"💡 输出文本: {result_text_path}")
    print(f"🧩 分块参数: 固定tile大小 {tile_size}x{tile_size}, 重叠 {overlap}像素")
    print("⚠️  注意：检测到模型使用91个类别，将进行标签映射")
    
    try:
        # 1. 加载模型（自动处理类别不匹配）
        model = load_trained_model(model_path)
        
        # 2. 使用分块方法进行预测（与训练时相同的策略）
        predictions = predict_with_tiling(
            model, 
            input_image_path, 
            confidence_threshold,
            overlap=overlap,
            batch_size=batch_size
        )
        
        if predictions is None:
            print("❌ 图片预测失败")
            return
        
        # 3. 打印详细结果
        print_detection_details(predictions, confidence_threshold)
        
        # 4. 高分辨率可视化并保存结果图片
        detection_count, result_image = visualize_detections_high_res(
            predictions['image'], 
            predictions, 
            confidence_threshold, 
            output_image_path
        )
        
        # 5. 保存文本结果
        save_detection_results(predictions, result_text_path, confidence_threshold)
        
        print("\n" + "="*60)
        print("🎉 推理完成！")
        print("="*60)
        print(f"✅ 成功检测到 {detection_count} 个目标")
        print(f"💾 高分辨率结果已保存至: {output_image_path}")
        print(f"📐 输出图片尺寸: {result_image.size}")
        print(f"💾 文本结果已保存至: {result_text_path}")
        
    except FileNotFoundError as e:
        print(f"❌ 文件未找到: {e}")
        print("请检查文件路径是否正确")
    except Exception as e:
        print(f"❌ 发生错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()