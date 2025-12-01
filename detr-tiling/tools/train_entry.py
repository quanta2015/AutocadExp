import argparse
from mmengine.config import Config
from mmengine.runner import Runner
from mmdet.utils import register_all_modules  # 关键：注册全部模块

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    ap.add_argument('--work-dir', default=None)
    args = ap.parse_args()

    register_all_modules()  # 没这句会导致“DeformableDETR 不在注册表”

    cfg = Config.fromfile(args.config)

    # 单机 CPU/MPS 下，把分布式后端从 nccl 改成 gloo（避免无意义的 nccl 打印）
    cfg.setdefault('env_cfg', {})
    cfg.env_cfg.setdefault('dist_cfg', {'backend': 'gloo'})

    if args.work_dir is not None:
        cfg.work_dir = args.work_dir

    # 如果 test 三元组没配齐，就全置 None；否则 MMEngine 会抛 ValueError
    for k in ('test_dataloader', 'test_cfg', 'test_evaluator'):
        if not hasattr(cfg, k):
            cfg.__setattr__(k, None)

    runner = Runner.from_cfg(cfg)
    runner.train()

if __name__ == '__main__':
    main()
