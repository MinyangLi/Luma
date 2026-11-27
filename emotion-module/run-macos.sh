#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
unset PYTHONPATH
export PYTHONNOUSERSITE=1
export PATH="$PWD/.venv/bin:$PWD/.ffmpeg/bin:$PATH"
export FFMPEG="${FFMPEG:-$(command -v ffmpeg)}"
export FFPROBE="${FFPROBE:-$(command -v ffprobe)}"
export EMOTION_MODELS_DIR="${EMOTION_MODELS_DIR:-$PWD/models}"
export MPLCONFIGDIR="$PWD/.runtime/matplotlib"
mkdir -p "$MPLCONFIGDIR"
exec python -m uvicorn emotion_module.api:app \
  --host 127.0.0.1 --port "${EMOTION_PORT:-8765}" --workers 1 --no-access-log
