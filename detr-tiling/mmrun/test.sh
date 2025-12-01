CONFIG=configs/deformable-detr_r50_16xb2-50e_coco_tiling.py
CKPT=work_dirs/deformable_detr_tiling/epoch_50.pth

python -m mim test mmdet \
  --config $CONFIG \
  --checkpoint $CKPT