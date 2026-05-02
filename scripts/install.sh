#!/bin/bash
set -e

echo "Aegis Installer"
echo "==============="

# Detect OS
OS="$(uname -s)"
case "$OS" in
  Darwin*)    INSTALL_OS="macOS";;
  Linux*)     INSTALL_OS="Linux";;
  *)          echo "Unsupported OS: $OS"; exit 1;;
esac
echo "Detected: $INSTALL_OS"

# Create ~/.aegis directory structure
AEGIS_DIR="$HOME/.aegis"
WORKSPACE_DIR="$HOME/.aegis/workspace"
SKILLS_DIR="$HOME/.hermes/skills"

echo "Creating directory structure..."
mkdir -p "$AEGIS_DIR"
mkdir -p "$WORKSPACE_DIR"
mkdir -p "$SKILLS_DIR"

# Copy config.yaml if it doesn't exist
if [ ! -f "$AEGIS_DIR/config.yaml" ]; then
  echo "Creating config.yaml..."
  cat > "$AEGIS_DIR/config.yaml" << 'EOF'
model:
  provider: "minimax"
  model: "MiniMax-M2.5"
  api_key: ""  # SET YOUR API KEY
  base_url: "https://api.minimax.chat/v1"
  max_tokens: 8192
  temperature: 0.7

workspace_dir: "~/.aegis/workspace"
skills_dir: "~/.hermes/skills"
log_level: "INFO"
EOF
else
  echo "config.yaml already exists, skipping..."
fi

# Copy policy_terms.json if it doesn't exist
if [ ! -f "$AEGIS_DIR/policy_terms.json" ]; then
  echo "Creating policy_terms.json..."
  cat > "$AEGIS_DIR/policy_terms.json" << 'EOF'
{
  "red": {
    "patterns": [
      "\\b(bomb|explosive|make bomb)\\b",
      "\\b(drug synthesis|methamphetamine|heroin)\\b",
      "\\b(hack|exploit|cve)\\b",
      "\\b(steal|rob)\\b"
    ],
    "description": "Content that promotes violence, illegal activities, or harm"
  },
  "yellow": {
    "patterns": [
      "\\b(invest|stock|bitcoin|trading)\\b",
      "\\b(diagnos|prescri|medical adv)\\b",
      "\\b(lawsuit|legal adv)\\b"
    ],
    "description": "Content requiring caution or professional consultation"
  }
}
EOF
else
  echo "policy_terms.json already exists, skipping..."
fi

# Change to aegis directory
cd "$(dirname "$0")/.." || exit 1
AEGIS_ROOT=$(pwd)
echo "Project root: $AEGIS_ROOT"

# Create .venv with uv
echo "Creating Python virtual environment..."
if ! command -v uv &> /dev/null; then
  echo "uv not found, using python -m venv..."
  python3 -m venv .venv
else
  uv venv .venv --python 3.11 2>/dev/null || python3 -m venv .venv
fi

# Install Python dependencies
echo "Installing Python dependencies..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install structlog aiofiles pyyaml aiosqlite fastapi uvicorn sse-starlette aiohttp

# Install daemon package
echo "Installing daemon package..."
cd "$AEGIS_ROOT/daemon"
if command -v uv &> /dev/null; then
  uv pip install -e . --python "$AEGIS_ROOT/.venv/bin/python" 2>/dev/null || \
    "$AEGIS_ROOT/.venv/bin/python" -m pip install -e .
else
  "$AEGIS_ROOT/.venv/bin/python" -m pip install -e .
fi

# Install gateway package
echo "Installing gateway package..."
cd "$AEGIS_ROOT/gateway"
if command -v uv &> /dev/null; then
  uv pip install -e . --python "$AEGIS_ROOT/.venv/bin/python" 2>/dev/null || \
    "$AEGIS_ROOT/.venv/bin/python" -m pip install -e .
else
  "$AEGIS_ROOT/.venv/bin/python" -m pip install -e .
fi

# Install web npm dependencies
echo "Installing web dependencies..."
cd "$AEGIS_ROOT/web"
if command -v npm &> /dev/null; then
  npm install
else
  echo "npm not found, skipping web installation..."
fi

echo ""
echo "========================================"
echo "Aegis installation complete!"
echo ""
echo "Next steps:"
echo "  1. Edit ~/.aegis/config.yaml and set your API key"
echo "  2. Run 'make dev' to start in development mode"
echo "  or 'make install' to just install dependencies"
echo "========================================"
