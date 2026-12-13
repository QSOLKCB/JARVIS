#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .runtime
if [ ! -d .runtime/whisper.cpp ]; then
  git clone --depth 1 --branch v1.7.6 https://github.com/ggml-org/whisper.cpp.git .runtime/whisper.cpp
fi
test "$(git -C .runtime/whisper.cpp rev-parse HEAD)" = a8d002cfd879315632a579e73f0148d06959de36
cmake -S .runtime/whisper.cpp -B .runtime/whisper.cpp/build -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=OFF
cmake --build .runtime/whisper.cpp/build --config Release -j 2 --target whisper-cli
uv run --no-project python scripts/assets.py
