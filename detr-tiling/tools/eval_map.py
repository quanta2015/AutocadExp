from mmdet.datasets import CocoDataset
from mmdet.evaluation import CocoMetric
import json

# 读取推理json，组装COCO格式进行评估（与val集对应）