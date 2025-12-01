CONFIG=configs/deformable-detr_r50_16xb2-50e_coco_tiling.py
WORK_DIR=work_dirs/deformable_detr_tiling

python -m mim train mmdet \
  --launcher none \
  --config $CONFIG \
  --work-dir $WORK_DIR