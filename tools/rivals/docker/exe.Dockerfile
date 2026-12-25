# SPDX-License-Identifier: GPL-3.0-or-later
# cw-rivals-exe: builds and runs the decoders that are programs of their own (tools/rivals/worker_exe.py)
FROM rust:1
RUN apt-get update && apt-get install -y --no-install-recommends libasound2-dev libudev-dev pkg-config cmake libfontconfig-dev \
    libxkbcommon-dev libssl-dev clang libliquid-dev libfftw3-dev libsndfile1-dev libsamplerate0-dev python3-numpy python3-scipy \
    && rm -rf /var/lib/apt/lists/*
