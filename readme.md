# 数据处理

```bash
# 1. predict.py 验证模型处理的结果
python predict.py \
 --model ../backend/model/best.pt \
 --source ./dataset_img \
 --out ./dataset_result \
 --conf 0.7 --iou 0.6 --imgsz-cap 1600 --tile 640 --overlap 0.3 --vis-conf 0.1

# 2. rename.js 将标注后的数据拷贝到 datasets
node rename.js

# 3. split.py 分割集合
python split.py --root datasets --val 0.2 --test 0.0 --mode move \
    --seed 42 --create-empty-labels --yaml-out datasets/data.yaml


python split2.py --root datasets --val 0.2 --mode move --seed 42 --stratify-by-class


# 4. resample.py 重新采样数据集
python resample.py \
  --src ./datasets \
  --dst ./datasets_tiled \
  --imgsz 640 \
  --overlap 0.2 \
  --min-wh 8 8 \
  --min-area 16 \
  --keep-truncated \
  --pad-edge \
  --drop-empty
```

# 服务器调用

```bash
# convert.py 将pdf转换成png
# predictService.py 使用模型标注零件

# 加密
pyarmor gen --output dist convert.py predict.py
pyarmor gen --output dist predict.py
```

ffmpeg -i input.mov -vcodec copy -an output.mp4


ultralytics  pymupdf python3-opencv
-i https://pypi.tuna.tsinghua.edu.cn/simple/





```bash
python3 -m venv yolo_project
source yolo_project/bin/activate

# 安装依赖
pip3 install ultralytics opencv-python pymupdf 
```

http://47.114.124.209/datasets.zip