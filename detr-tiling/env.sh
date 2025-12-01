#!/bin/bash
set -euo pipefail  # 错误立即退出，禁止未定义变量，管道失败则整体失败

##############################################################################
# 配置参数（可自定义）
##############################################################################
VENV_NAME="venv"          # 虚拟环境名称
PYTHON_VERSION="3.11.6"   # 目标 Python 版本
REQUIREMENTS_TMP="requirements.tmp"  # 临时依赖文件
PPA_NAME="deadsnakes/ppa"  # 用于安装 Python 3.11 的 PPA 源

##############################################################################
# 第一步：更新系统并安装基础依赖（适配 Ubuntu 24.04）
##############################################################################
echo -e "\033[32m[1/6] 更新系统并安装基础依赖...\033[0m"

# Ubuntu 24.04 统一用 apt 包管理器，无需区分发行版
sudo apt-get update -y
sudo apt-get install -y \
    software-properties-common apt-transport-https ca-certificates \
    gcc libssl-dev libffi-dev libgl1-mesa-glx ffmpeg \
    libjpeg-dev zlib1g-dev git curl wget

##############################################################################
# 第二步：添加 deadsnakes PPA 并安装 Python 3.11.6
##############################################################################
echo -e "\n\033[32m[2/6] 安装 Python $PYTHON_VERSION（通过 deadsnakes PPA）...\033[0m"

# 检查 Python 3.11 是否已安装且版本匹配
if command -v python3.11 &> /dev/null; then
    INSTALLED_PY_VERSION=$(python3.11 --version | awk '{print $2}')
    if [ "$INSTALLED_PY_VERSION" == "$PYTHON_VERSION" ]; then
        echo -e "✅ 已安装 Python $PYTHON_VERSION，跳过安装"
        PYTHON_CMD="python3.11"
    else
        echo -e "\033[33m⚠️  已安装 Python 3.11 但版本不匹配（当前：$INSTALLED_PY_VERSION），将重新安装...\033[0m"
        sudo apt-get remove -y python3.11 python3.11-venv python3.11-dev
        # 继续执行后续安装步骤
    fi
fi

# 若未安装或版本不匹配，通过 PPA 安装
if [ -z "${PYTHON_CMD:-}" ]; then
    # 添加 deadsnakes PPA（Ubuntu 官方推荐的第三方 Python 版本源）
    if ! grep -q "^deb .*$PPA_NAME" /etc/apt/sources.list /etc/apt/sources.list.d/*; then
        sudo add-apt-repository -y ppa:$PPA_NAME
        sudo apt-get update -y
    fi

    # 安装 Python 3.11.6 及虚拟环境、开发依赖
    sudo apt-get install -y \
        python3.11=3.11.6-1+focal1~1.gbp13a1fe \
        python3.11-venv python3.11-dev

    # 验证安装结果
    if ! command -v python3.11 &> /dev/null; then
        echo -e "\033[31m错误：Python 3.11.6 安装失败！\033[0m"
        exit 1
    fi
    PYTHON_CMD="python3.11"
    echo -e "✅ Python $PYTHON_VERSION 安装成功，命令：$PYTHON_CMD"
fi

##############################################################################
# 第三步：创建虚拟环境
##############################################################################
echo -e "\n\033[32m[3/6] 创建虚拟环境 $VENV_NAME...\033[0m"

# 检查虚拟环境是否已存在，支持覆盖
if [ -d "$VENV_NAME" ]; then
    read -p "⚠️  虚拟环境 $VENV_NAME 已存在，是否删除并重新创建？(y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        rm -rf "$VENV_NAME"
        echo "已删除旧虚拟环境"
    else
        echo -e "\033[33m取消创建，使用现有虚拟环境\033[0m"
    fi
else
    # 创建虚拟环境（使用 Python 3.11.6）
    $PYTHON_CMD -m venv "$VENV_NAME"
    echo -e "✅ 虚拟环境创建成功：$(pwd)/$VENV_NAME"
fi

##############################################################################
# 第四步：激活虚拟环境并更新 pip
##############################################################################
echo -e "\n\033[32m[4/6] 激活虚拟环境并更新 pip...\033[0m"

# 激活虚拟环境（脚本内激活仅对当前脚本有效）
source "$VENV_NAME/bin/activate"

# 验证 pip 是否可用，并更新到指定版本
if ! command -v pip &> /dev/null; then
    echo -e "\033[31m错误：虚拟环境的 pip 未找到！\033[0m"
    exit 1
fi
pip install --upgrade pip==23.2.1  # 强制匹配指定 pip 版本
echo -e "✅ pip 已更新到 23.2.1"

##############################################################################
# 第五步：安装指定依赖库
##############################################################################
echo -e "\n\033[32m[5/6] 安装依赖库（共 $(wc -l <<< "$(cat << EOF
addict==2.4.0
aliyun-python-sdk-core==2.16.0
aliyun-python-sdk-kms==2.16.5
certifi==2025.10.5
cffi==2.0.0
charset-normalizer==3.4.4
click==8.3.0
colorama==0.4.6
contourpy==1.3.3
crcmod==1.7
cryptography==46.0.3
cycler==0.12.1
filelock==3.14.0
fonttools==4.60.1
fsspec==2025.10.0
idna==3.11
Jinja2==3.1.6
jmespath==0.10.0
kiwisolver==1.4.9
Markdown==3.10
markdown-it-py==4.0.0
MarkupSafe==3.0.3
matplotlib==3.10.7
mdurl==0.1.2
mmcv==2.1.0
mmdet==3.3.0
mmengine==0.10.7
model-index==0.1.11
mpmath==1.3.0
networkx==3.5
numpy==2.2.6
opencv-python==4.12.0.88
opendatalab==0.0.10
openmim==0.3.9
openxlab==0.1.3
ordered-set==4.1.0
oss2==2.17.0
packaging==24.2
pandas==2.3.3
pillow==12.0.0
platformdirs==4.5.0
pycocotools==2.0.10
pycparser==2.23
pycryptodome==3.23.0
Pygments==2.19.2
pyparsing==3.2.5
python-dateutil==2.9.0.post0
pytz==2023.4
PyYAML==6.0.3
requests==2.28.2
rich==13.4.2
scipy==1.16.3
setuptools==60.2.0
shapely==2.1.2
six==1.17.0
sympy==1.14.0
tabulate==0.9.0
termcolor==3.2.0
terminaltables==3.1.10
torch==2.3.1
torchvision==0.18.1
tqdm==4.65.2
typing_extensions==4.15.0
tzdata==2025.2
urllib3==1.26.20
yapf==0.43.0
EOF
)") 个库）...\033[0m"

# 写入依赖到临时文件
cat > "$REQUIREMENTS_TMP" << EOF
addict==2.4.0
aliyun-python-sdk-core==2.16.0
aliyun-python-sdk-kms==2.16.5
certifi==2025.10.5
cffi==2.0.0
charset-normalizer==3.4.4
click==8.3.0
colorama==0.4.6
contourpy==1.3.3
crcmod==1.7
cryptography==46.0.3
cycler==0.12.1
filelock==3.14.0
fonttools==4.60.1
fsspec==2025.10.0
idna==3.11
Jinja2==3.1.6
jmespath==0.10.0
kiwisolver==1.4.9
Markdown==3.10
markdown-it-py==4.0.0
MarkupSafe==3.0.3
matplotlib==3.10.7
mdurl==0.1.2
mmcv==2.1.0
mmdet==3.3.0
mmengine==0.10.7
model-index==0.1.11
mpmath==1.3.0
networkx==3.5
numpy==2.2.6
opencv-python==4.12.0.88
opendatalab==0.0.10
openmim==0.3.9
openxlab==0.1.3
ordered-set==4.1.0
oss2==2.17.0
packaging==24.2
pandas==2.3.3
pillow==12.0.0
platformdirs==4.5.0
pycocotools==2.0.10
pycparser==2.23
pycryptodome==3.23.0
Pygments==2.19.2
pyparsing==3.2.5
python-dateutil==2.9.0.post0
pytz==2023.4
PyYAML==6.0.3
requests==2.28.2
rich==13.4.2
scipy==1.16.3
setuptools==60.2.0
shapely==2.1.2
six==1.17.0
sympy==1.14.0
tabulate==0.9.0
termcolor==3.2.0
terminaltables==3.1.10
torch==2.3.1
torchvision==0.18.1
tqdm==4.65.2
typing_extensions==4.15.0
tzdata==2025.2
urllib3==1.26.20
yapf==0.43.0
EOF

# 安装依赖（清华源加速，适配 Ubuntu 24.04 网络环境）
pip install -r "$REQUIREMENTS_TMP" \
    -i https://pypi.tuna.tsinghua.edu.cn/simple \
    --trusted-host pypi.tuna.tsinghua.edu.cn \
    --no-cache-dir  # 禁用缓存，避免旧版本干扰

# 清理临时文件
rm -f "$REQUIREMENTS_TMP"

##############################################################################
# 第六步：验证安装结果
##############################################################################
echo -e "\n\033[32m[6/6] 验证关键库安装结果...\033[0m"

KEY_PACKAGES=("torch" "torchvision" "mmdet" "mmcv" "numpy" "opencv-python" "pandas")
for pkg in "${KEY_PACKAGES[@]}"; do
    if pip show "$pkg" &> /dev/null; then
        VERSION=$(pip show "$pkg" | grep "Version" | awk '{print $2}')
        echo -e "✅ $pkg: $VERSION"
    else
        echo -e "\033[33m⚠️ $pkg 安装失败，请重新执行脚本或手动安装：pip install $pkg==指定版本\033[0m"
    fi
done

##############################################################################
# 输出 Ubuntu 24.04 专属使用说明
##############################################################################
echo -e "\n\033[32m🎉 Ubuntu 24.04 环境配置完成！\033[0m"
echo -e "\n📋 使用指引："
echo -e "1. 激活虚拟环境（每次打开终端都需执行）："
echo -e "   source $(pwd)/$VENV_NAME/bin/activate"
echo -e "2. 验证环境有效性："
echo -e "   python --version  # 应输出 Python $PYTHON_VERSION"
echo -e "   python -c 'import torch; print(torch.__version__)'  # 验证 PyTorch"
echo -e "   python -c 'import mmdet; print(mmdet.__version__)'  # 验证 MMDetection"
echo -e "3. 退出虚拟环境："
echo -e "   deactivate"
echo -e "\n⚠️  注意：若后续安装其他库，需先激活虚拟环境，避免影响系统全局 Python！"