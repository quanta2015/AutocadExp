_base_ = [
    './_base_/models/deformable_detr_r50.py',
    './_base_/datasets/coco_tiled.py',
    './_base_/schedules/schedule_50e.py'
]

CLASSES = (
    'L01','L02','L03','L04','L05','SW01','SW02','SW03','ST01','ST02',
    'ST03','ST04','ST05','SW04','SW05','L06','L07','L08','L09','L10'
)

# --- 模型细化 ---
model = dict(
    type='DeformableDETR',
    backbone=dict(depth=50, init_cfg=dict(type='Pretrained', checkpoint='torchvision://resnet50')),
    bbox_head=dict(num_classes=len(CLASSES)),   # ← 用 len(CLASSES)=20，避免忘改
    test_cfg=dict(max_per_img=300, score_thr=0.2)
)

# --- 数据与增强 ---
train_pipeline = [
    dict(type='LoadImageFromFile'),
    dict(type='LoadAnnotations', with_bbox=True),
    dict(type='RandomFlip', prob=0.5),
    dict(type='RandomBrightnessContrast', brightness_limit=0.1, contrast_limit=0.1),
    dict(type='Resize', scale=(1024, 1024), keep_ratio=False),
    dict(type='PackDetInputs')
]

test_pipeline = [
    dict(type='LoadImageFromFile'),
    dict(type='Resize', scale=(1024, 1024), keep_ratio=False),
    dict(type='LoadAnnotations', with_bbox=True),
    dict(type='PackDetInputs')
]

data_root = 'data/'

train_dataloader = dict(
    batch_size=2,
    num_workers=4,                    # macOS/MPS 建议先用 0，避免多进程问题
    dataset=dict(
        type='CocoDataset',
        data_root=data_root,
        ann_file='annotations/instances_train.json',
        data_prefix=dict(img=''),
        pipeline=train_pipeline,
        metainfo=dict(classes=CLASSES)
    )
)

val_dataloader = dict(
    batch_size=1,
    num_workers=2,                    # macOS/MPS 同理可改 0
    dataset=dict(
        type='CocoDataset',
        data_root=data_root,
        ann_file='annotations/instances_val.json',
        data_prefix=dict(img=''),
        pipeline=test_pipeline,
        metainfo=dict(classes=CLASSES)
    )
)

# ====== 这里是关键修复：三件套要么全给，要么全 None。我们给齐 ======
test_dataloader = val_dataloader
val_evaluator  = dict(type='CocoMetric', ann_file=data_root+'annotations/instances_val.json', metric='bbox')
test_evaluator = val_evaluator
test_cfg       = dict(type='TestLoop')
# ===============================================================

# 训练超参
optim_wrapper = dict(
    optimizer=dict(type='AdamW', lr=2e-4, weight_decay=0.0001),
    paramwise_cfg=dict(custom_keys={'backbone': dict(lr_mult=0.1)})
)

train_cfg = dict(type='EpochBasedTrainLoop', max_epochs=50, val_interval=5)

default_hooks = dict(
    checkpoint=dict(type='CheckpointHook', interval=5, max_keep_ckpts=3),
    logger=dict(type='LoggerHook', interval=50)
)

work_dir = 'work_dirs/deformable_detr_tiling'   # 给一个明确的工作目录
