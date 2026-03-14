#!/bin/bash
set -euo pipefail

# Activate virtual environment
if [[ ! -d ".venv" ]]; then
    echo "ERROR: Virtual environment not found. Run ./setup.sh first."
    exit 1
fi

source .venv/bin/activate

# Suppress harmless warnings
export TOKENIZERS_PARALLELISM=false
export PYTHONWARNINGS="ignore::UserWarning,ignore::FutureWarning"

echo "======================================"
echo "  Qwen3-TTS Web App"
echo "======================================"
echo "  URL: http://localhost:8765"
echo "  API: http://localhost:8765/docs"
echo "  Press Ctrl+C to stop"
echo "======================================"
echo ""

# Start the FastAPI server
uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8765 \
    --reload \
    --log-level info
