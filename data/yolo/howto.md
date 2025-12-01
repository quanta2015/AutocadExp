# 数据处理流程


```bash
# 训练文件改名
node 1rename.js

# 切割图片
python 2resample.py \
  --src ./datasets \
  --dst ./datasets_tiled \
  --imgsz 640 \
  --overlap 0.2 \
  --min-wh 8 8 \
  --min-area 16 \
  --keep-truncated \
  --pad-edge \
  --drop-empty

# 分割训练验证集合
python 3split.py --root datasets --val 0.2 --mode move --seed 42 --stratify-by-class
```


<!-- 将标注文件缺失的图片补全 -->
check.js

<!-- 比较标注文件和图片集合 -->
compare.js

<!-- 计算训练类别的数量 -->
count.js