#!/bin/bash
set -euo pipefail

echo "======================================"
echo "  Qwen3-TTS Web App - Setup"
echo "======================================"

# Check macOS
if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "ERROR: This app requires macOS with Apple Silicon."
    exit 1
fi

# Check Apple Silicon
if [[ "$(uname -m)" != "arm64" ]]; then
    echo "ERROR: This app requires Apple Silicon (M1/M2/M3/M4)."
    exit 1
fi

echo "✓ Apple Silicon detected"

# Find Python 3.10+ (supports pyenv)
PYTHON=""

# Check if pyenv is available and has 3.10.x
if command -v pyenv &>/dev/null; then
    PYENV_VERSIONS=$(pyenv versions --bare 2>/dev/null | grep '^3\.1[0-9]\.' | sort -V | tail -1)
    if [[ -n "$PYENV_VERSIONS" ]]; then
        echo "→ Setting pyenv local version: $PYENV_VERSIONS"
        pyenv local "$PYENV_VERSIONS"
        PYTHON="python3"
    fi
fi

# Fallback: scan PATH
if [[ -z "$PYTHON" ]]; then
    for cmd in python3.11 python3.10 python3; do
        if command -v "$cmd" &>/dev/null; then
            VERSION=$("$cmd" --version 2>&1 | grep -oE '[0-9]+\.[0-9]+')
            MAJOR=$(echo "$VERSION" | cut -d. -f1)
            MINOR=$(echo "$VERSION" | cut -d. -f2)
            if [[ "$MAJOR" -ge 3 && "$MINOR" -ge 10 ]]; then
                PYTHON="$cmd"
                break
            fi
        fi
    done
fi

if [[ -z "$PYTHON" ]]; then
    echo "ERROR: Python 3.10+ is required."
    echo "Install via pyenv: pyenv install 3.10.13 && pyenv local 3.10.13"
    echo "Or via brew: brew install python@3.11"
    exit 1
fi

echo "✓ Found $PYTHON ($("$PYTHON" --version))"

# Create virtual environment
if [[ ! -d ".venv" ]]; then
    echo "→ Creating virtual environment..."
    "$PYTHON" -m venv .venv
    echo "✓ Virtual environment created"
else
    echo "✓ Virtual environment already exists"
fi

# Activate venv
source .venv/bin/activate
echo "✓ Virtual environment activated"

# Upgrade pip
echo "→ Upgrading pip..."
pip install --upgrade pip wheel setuptools -q

# Install dependencies
echo "→ Installing dependencies (this may take a few minutes)..."
pip install -r requirements.txt

echo "✓ Dependencies installed"

# Create directory structure
echo "→ Creating data directories..."
mkdir -p data/outputs data/voices data/uploads frontend

# Create .env if not exists
if [[ ! -f ".env" ]]; then
    cp .env.example .env
    echo "✓ Created .env from .env.example"
else
    echo "✓ .env already exists"
fi

echo ""
echo "======================================"
echo "  Setup Complete!"
echo "======================================"
echo ""
echo "Next steps:"
echo "  1. Download TTS models from HuggingFace:"
echo "     The app will auto-download them on first use."
echo "     Or pre-download with: huggingface-cli download mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit"
echo ""
echo "  2. Start the server:"
echo "     ./start.sh"
echo ""
echo "  3. Open http://localhost:8765 in your browser"
echo ""
