

sudo apt update
sudo apt install software-properties-common -y 
sudo add-apt-repository ppa:deadsnakes/ppa  
sudo apt install python3.10 python3.10-venv python3.10-dev  python3-pip git -y 
apt install python3.12-venv

python3 -m venv yolov8_env
source yolov8_env/bin/activate



pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu  # CPU 版本
pip install ultralytics opencv-python
apt install nvidia-cuda-toolkit
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124


nvidia-smi

scp root@45.76.221.29:/root/runs.zip /root



scp /Users/quanta/Downloads/datasets.zip root@167.179.115.37:/root

)D3dY7$U]nn+KVx+



yolo detect train model=yolov9s.yaml data=datasets/data.yaml epochs=300 imgsz=640 batch=48 device=0 workers=6 cache=ram compile=False rect=False  lr0=0.01 lrf=0.01 warmup_epochs=3 label_smoothing=0.0 mosaic=0.5 mixup=0.1 copy_paste=0.2 hsv_h=0.015 hsv_s=0.7 hsv_v=0.4 degrees=5 translate=0.1 scale=0.5 shear=2 perspective=0.0005 patience=25




yolo detect train model=yolov9s.yaml data=datasets/data.yaml epochs=200 imgsz=640 batch=64 device=0 workers=3 cache=ram compile=False rect=False  lr0=0.01 lrf=0.01 warmup_epochs=3 label_smoothing=0.0 mosaic=0.5 mixup=0.1 copy_paste=0.2  hsv_h=0.015 hsv_s=0.7 hsv_v=0.4 degrees=5 translate=0.1 scale=0.5 shear=2 patience=40

--------------------



yolo detect train model=yolov9m.yaml data=datasets/data.yaml epochs=200 imgsz=768 batch=32 device=0 workers=3 amp=True cache=ram rect=False compile=False cos_lr=True lr0=0.006 lrf=0.005 warmup_epochs=8 label_smoothing=0.07 fl_gamma=1.5 mosaic=0.35 mixup=0.05 copy_paste=0.1 perspective=0.0002 degrees=2 translate=0.08 scale=0.5 shear=1.0 close_mosaic=30 patience=60 save=True



yolo detect train model=yolov9s.yaml data=datasets/data.yaml epochs=200 imgsz=640 batch=4 amp=True cache=ram rect=False compile=False cos_lr=True lr0=0.01 lrf=0.01 warmup_epochs=3  degrees=5 translate=0.1 scale=0.5 shear=2 patience=50 save=True
