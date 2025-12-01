python tools/make_tiles.py \
 --img-root coco \
 --anno coco/annotations/instances_train.json \
 --out-root data \
 --split train \
 --tile-size 1024 \
 --stride 896

pip install -r env/requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple/

python tools/train_entry.py \
 --config configs/deformable-detr_r50_16xb2-50e_coco_tiling.py \
 --work-dir work_dirs/deformable_detr_tiling

pip install "torch==2.3.1" "torchvision==0.18.1" -i https://pypi.tuna.tsinghua.edu.cn/simple/
pip install -U openmim -i https://pypi.tuna.tsinghua.edu.cn/simple/
mim install "mmengine>=0.10.4" "mmcv>=2.1.0" "mmdet==3.3.0" -i https://pypi.tuna.tsinghua.edu.cn/simple/





sudo apt update
sudo apt install python3-venv
python3 -m venv myenv
source myenv/bin/activate
pip install numpy opencv-python pillow tqdm pycocotools shapely albumentations mmengine mmcv mmdet onnx onnxsim onnxruntime torch



scp /Users/quanta/Downloads/coco.zip root@45.76.195.253:/root






wget https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh
bash Miniconda3-latest-Linux-x86_64.sh

source ~/.bashrc

# 3. 创建 conda 环境
conda create -n mmdet python=3.10
conda activate mmdet

# 4. 安装 PyTorch（根据你的 CUDA 版本）
conda install pytorch torchvision torchaudio pytorch-cuda=11.7 -c pytorch -c nvidia
# 或者 CPU 版本：conda install pytorch torchvision torchaudio cpuonly -c pytorch

# 5. 安装 MMCV 和 MMDetection
pip install openmim
mim install mmcv-full
mim install mmdet

pip install mmengine mmdet mmcv

# 6. 验证安装
python -c "import mmdet; print('安装成功！')"

# 7. 运行你的训练命令
cd /root
python tools/train_entry.py \
 --config configs/deformable-detr_r50_16xb2-50e_coco_tiling.py \
 --work-dir work_dirs/deformable_detr_tiling