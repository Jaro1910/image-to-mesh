# Qwen-Image 2.1 service

Tabs **1 (Qwen-Image)** and **4 (Textures – profiles)** talk to a local Qwen-Image 2.1 HTTP service. The files are here:

| File | What it is |
|---|---|
| `qwen21_usluga.py` | **The service used by this program** (Linux; Windows works too with the Windows venv). FastAPI on `127.0.0.1:8010`, multi-image edit (`images`), `out_dir`, `/progress`, `/cancel`. Configured by env: `QWEN_MODEL_DIR`, `QWEN_OUT_DIR`, `QWEN_HOST`, `QWEN_PORT`, `QWEN_IDLE_MIN`. |
| `ubuntu/ubnt_qwen_service.py` + `ubuntu/ubnt_qwen_client.py` | Standalone service + standard-library client for **Ubuntu** – use Qwen-Image from any of your own Python projects: `from ubnt_qwen_client import generate, edit`. The client starts the service on demand; the service shuts down after idle time and frees the GPU. |
| `windows/qwen_service.py` + `windows/qwen_client.py` | The same pair for **Windows** (`QWEN_PYTHON`, `QWEN_MODEL_DIR`, `QWEN_OUT_DIR` env variables or edit the paths at the top). |
| `requirements-linux-torch.txt`, `requirements-linux.txt` | Exact package versions of the working Linux environment (PyTorch 2.11 + CUDA 12.8, diffusers from git, transformers 5). |

## Setup (Linux)

```bash
# 1. weights (~60 GB) – accept the licence on Hugging Face first
hf download Qwen/Qwen-Image-2.1 --local-dir /path/to/qwen-image-2.1

# 2. its own environment next to the weights (the program expects <weights>/venv-linux)
cd /path/to/qwen-image-2.1
python3 -m venv venv-linux
venv-linux/bin/pip install -r /path/to/Image-to-Mesh/qwen_serwer/requirements-linux-torch.txt
venv-linux/bin/pip install -r /path/to/Image-to-Mesh/qwen_serwer/requirements-linux.txt
```

Then in the program open **⚙ Paths** and set `wagi_qwen` = `/path/to/qwen-image-2.1` (`qwen_usluga` already points at
`qwen_serwer/qwen21_usluga.py`). The UI starts the service when a tab needs it and stops it afterwards.

## Setup (Windows, standalone use)

Create `venv` inside the weights folder (`python -m venv venv`), install PyTorch with CUDA from pytorch.org and the packages
from `requirements-linux.txt` (the list comes from a working Windows venv; Linux-only extras can be skipped), then `set QWEN_MODEL_DIR=C:\path\to\qwen-image-2.1` and use
`windows/qwen_client.py` from your own code.

## Licence of the model

Qwen-Image 2.1 is released under the **Qwen RESEARCH LICENSE – non-commercial use only**; commercial use requires a separate
licence from the Qwen team (see the model card). The service code in this folder is covered by this repository's licence.
