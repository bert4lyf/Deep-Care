#!/usr/bin/env bash
set -euo pipefail

MODEL_DIR="$(dirname "$0")/model"
MODEL_PATH="$MODEL_DIR/deepcare-llm.gguf"
MODEL_URL="https://huggingface.co/bartowski/Llama-3.2-1B-Instruct-GGUF/resolve/main/Llama-3.2-1B-Instruct-Q4_K_M.gguf"

mkdir -p "$MODEL_DIR"

if [ -f "$MODEL_PATH" ] && [ -s "$MODEL_PATH" ]; then
  echo "Model already exists at $MODEL_PATH"
  exit 0
fi

echo "Downloading GGUF model to $MODEL_PATH"
if command -v curl >/dev/null 2>&1; then
  curl -L --fail -o "$MODEL_PATH" "$MODEL_URL"
elif command -v wget >/dev/null 2>&1; then
  wget -O "$MODEL_PATH" "$MODEL_URL"
else
  echo "Error: curl or wget is required to download the model." >&2
  exit 1
fi

echo "Download complete: $MODEL_PATH"
