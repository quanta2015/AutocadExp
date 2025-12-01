model = dict(
    type='DeformableDETR',
    data_preprocessor=dict(type='DetDataPreprocessor', mean=[123.675, 116.28, 103.53], std=[58.395, 57.12, 57.375], bgr_to_rgb=True),
    backbone=dict(type='ResNet', depth=50, num_stages=4, out_indices=(1,2,3), frozen_stages=-1,
                  norm_cfg=dict(type='BN', requires_grad=True), norm_eval=False, style='pytorch'),
    neck=None,
    encoder=dict(
        num_layers=6, transformerlayers=dict(type='DetrTransformerEncoderLayer', attn_cfgs=[dict(type='MultiScaleDeformableAttention', embed_dims=256)],
        feedforward_channels=1024, ffn_dropout=0.1, operation_order=('self_attn','norm','ffn','norm'))),
    decoder=dict(
        num_layers=6, return_intermediate=True,
        transformerlayers=dict(type='DetrTransformerDecoderLayer', attn_cfgs=[
            dict(type='MultiheadAttention', embed_dims=256, num_heads=8, dropout=0.1),
            dict(type='MultiScaleDeformableAttention', embed_dims=256)],
            feedforward_channels=1024, ffn_dropout=0.1,
            operation_order=('self_attn','norm','cross_attn','norm','ffn','norm'))),
    positional_encoding=dict(num_feats=128, normalize=True),
    bbox_head=dict(type='DeformableDETRHead', num_classes=20, in_channels=2048, transformer_channels=256,
                   as_two_stage=False, with_box_refine=True, num_query=300),
    train_cfg=dict(assigner=dict(type='HungarianAssigner', match_costs=[
        dict(type='FocalLossCost', weight=2.0),
        dict(type='BBoxL1Cost', weight=5.0, box_format='xywh'),
        dict(type='IoUCost', iou_mode='giou', weight=2.0)
    ])),
    test_cfg=dict(max_per_img=300)
)