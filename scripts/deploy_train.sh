#!/usr/bin/env bash
# Prepare a rented NVIDIA machine for Birmingham self-play.
# Uses the Python already on PATH so an image's CUDA build of PyTorch is kept.
# Set TORCH_CUDA (for example cu124) to pick the wheel. Set SKIP_SMOKE=1 to skip the one-game check.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "没有找到 Python。需要 3.11 或更高。" >&2
  exit 1
fi

"$PY" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit(f"需要 Python 3.11 或更高，当前是 {sys.version.split()[0]}")
PY

if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "没有 nvidia-smi。这台机器上看不到 NVIDIA 驱动。" >&2
  exit 1
fi
nvidia-smi -L

cuda_ready() {
  "$PY" - <<'PY'
import importlib.util
import sys
if importlib.util.find_spec("torch") is None:
    raise SystemExit(1)
import torch
raise SystemExit(0 if torch.cuda.is_available() else 1)
PY
}

pick_torch_index() {
  if [[ -n "${TORCH_CUDA:-}" ]]; then
    printf '%s\n' "$TORCH_CUDA"
    return
  fi
  local reported
  reported="$(nvidia-smi | sed -n 's/.*CUDA Version: \([0-9][0-9]*\.[0-9][0-9]*\).*/\1/p' | head -n 1)"
  if [[ -z "$reported" ]]; then
    echo "没能从 nvidia-smi 读出 CUDA 版本。请设置 TORCH_CUDA，例如 cu124，然后重新运行。" >&2
    exit 1
  fi
  "$PY" - "$reported" <<'PY'
import sys
major, minor = (int(part) for part in sys.argv[1].split("."))
version = major * 100 + minor
if version >= 1208:
    print("cu128")
elif version >= 1206:
    print("cu126")
elif version >= 1204:
    print("cu124")
elif version >= 1201:
    print("cu121")
elif version >= 1108:
    print("cu118")
else:
    raise SystemExit(
        f"驱动报告的 CUDA {sys.argv[1]} 没有对应的 PyTorch 安装包。请设置 TORCH_CUDA 后重新运行。"
    )
PY
}

install_cuda_torch() {
  local tag
  tag="$(pick_torch_index)"
  echo "安装 PyTorch（$tag）"
  "$PY" -m pip install --upgrade pip
  "$PY" -m pip install torch --index-url "https://download.pytorch.org/whl/${tag}"
}

echo "Python: $("$PY" -c 'import sys; print(sys.executable)')"
if cuda_ready; then
  echo "当前环境已有可用的 CUDA 版 PyTorch，保留它。"
else
  install_cuda_torch
fi

# The machine image often points pip only at the PyTorch wheel index, which does not
# contain the rest of the project. Install those from PyPI and keep the CUDA torch.
pypi_index="${PYPI_INDEX:-https://pypi.org/simple}"
if ! "$PY" -m pip install -e ".[train]" --upgrade-strategy only-if-needed --index-url "$pypi_index"; then
  echo "官方 PyPI 没有装上依赖，改用清华镜像。"
  "$PY" -m pip install -e ".[train]" --upgrade-strategy only-if-needed --index-url https://pypi.tuna.tsinghua.edu.cn/simple
fi

if ! cuda_ready; then
  echo "安装项目依赖后 PyTorch 看不到 CUDA，正在按驱动版本重装。"
  install_cuda_torch
fi

"$PY" - <<'PY'
import torch
print(f"torch {torch.__version__}")
if not torch.cuda.is_available():
    raise SystemExit("PyTorch 仍然看不到 CUDA。确认驱动后，设置 TORCH_CUDA 再运行本脚本。")
print(f"cuda {torch.version.cuda}  device {torch.cuda.get_device_name(0)}")
PY

if [[ "${SKIP_SMOKE:-}" == "1" ]]; then
  echo "已跳过试跑。"
else
  echo "用 GPU 试跑一局。"
  "$PY" -m train smoke --device cuda --games 1 --train-steps 1 --hidden 64 --out train/runs/deploy-smoke
fi

echo "可以开始训练："
echo "$PY -m train run --device auto --games 8 --iterations 5 --out train/runs/run"
