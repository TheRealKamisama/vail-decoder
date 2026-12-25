# SPDX-License-Identifier: GPL-3.0-or-later
# cw-rivals: runs the decoders written in Python and those that are a network (tools/rivals/worker.py)
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake meson ninja-build pkg-config \
    libsndfile1 libfftw3-dev libsamplerate0-dev git && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir torch torchaudio --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir numpy scipy onnxruntime soundfile pyyaml tqdm huggingface_hub einops
