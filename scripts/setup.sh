#!/usr/bin/env bash
# TradingDesk — local development setup for WSL Ubuntu
set -euo pipefail

echo "==> Setting up TradingDesk development environment"

# 1. Check Python version
python_version=$(python3 --version 2>&1 | awk '{print $2}')
required="3.11"
if ! python3 -c "import sys; assert sys.version_info >= (3,11), 'need 3.11+'" 2>/dev/null; then
  echo "ERROR: Python 3.11+ required. Got $python_version"
  echo "Install via: sudo apt install python3.11 python3.11-venv"
  exit 1
fi
echo "  Python: $python_version ✓"

# 2. Create virtual environment if not present
if [ ! -d ".venv" ]; then
  echo "==> Creating virtual environment"
  python3 -m venv .venv
fi
source .venv/bin/activate
echo "  venv: activated ✓"

# 3. Upgrade pip and install project
echo "==> Installing dependencies"
pip install --upgrade pip --quiet
pip install -e ".[dev]" --quiet
echo "  Dependencies installed ✓"

# 4. Create .env from example if not present
if [ ! -f ".env" ]; then
  cp config/.env.example .env
  echo "  Created .env from template — please fill in your API keys"
else
  echo "  .env already exists ✓"
fi

# 5. Create required directories
mkdir -p data/db memory/vectordb
echo "  Directories created ✓"

# 6. Install ChromaDB (local server)
if ! command -v chroma &> /dev/null; then
  echo "==> Installing ChromaDB CLI"
  pip install chromadb --quiet
fi

# 7. Install OpenClaw (Node.js)
if command -v npm &> /dev/null; then
  if ! command -v openclaw &> /dev/null; then
    echo "==> Installing OpenClaw"
    npm install -g openclaw@latest
  else
    echo "  OpenClaw: $(openclaw --version 2>/dev/null || echo 'installed') ✓"
  fi
else
  echo "  NOTE: Node.js not found. Install it to use OpenClaw:"
  echo "        curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -"
  echo "        sudo apt-get install -y nodejs"
fi

echo ""
echo "==> Setup complete!"
echo ""
echo "Next steps:"
echo "  1. Edit .env and add your API keys"
echo "  2. Start ChromaDB:     chroma run --path ./memory/vectordb"
echo "  3. Start API:          uvicorn analysis.api.main:app --reload --port 8000"
echo "  4. Start Dashboard:    streamlit run dashboard/app.py"
echo "  5. Setup OpenClaw:     openclaw onboard --install-daemon"
echo ""
