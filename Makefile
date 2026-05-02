.PHONY: help install dev daemon gateway web test clean

PYTHON = .venv/bin/python
PIP = .venv/bin/python -m pip

help:
	@echo "Aegis - Personal AI Agent System"
	@echo "  make install    - Install all dependencies"
	@echo "  make dev        - Run in development mode"
	@echo "  make daemon     - Start daemon only"
	@echo "  make gateway    - Start gateway only"
	@echo "  make web        - Build web client"
	@echo "  make test       - Run tests"
	@echo "  make clean      - Clean build artifacts"

install:
	# Create venv with uv if not exists
	uv venv .venv --python 3.11 2>/dev/null || true
	uv pip install structlog aiofiles pyyaml aiosqlite fastapi uvicorn sse-starlette aiohttp --python .venv/bin/python 2>/dev/null || \
		.venv/bin/python -m pip install structlog aiofiles pyyaml aiosqlite fastapi uvicorn sse-starlette aiohttp
	cd daemon && uv pip install -e . --python ../.venv/bin/python 2>/dev/null || cd daemon && ../.venv/bin/python -m pip install -e .
	cd gateway && uv pip install -e . --python ../.venv/bin/python 2>/dev/null || cd gateway && ../.venv/bin/python -m pip install -e .
	cd web && npm install

dev:
	# Run both daemon and gateway
	$(PYTHON) -m aegis_daemon &  # daemon in background
	sleep 2
	uvicorn aegis_gateway.main:app --host 0.0.0.0 --port 18792 --reload &

daemon:
	$(PYTHON) -m aegis_daemon

gateway:
	uvicorn aegis_gateway.main:app --host 0.0.0.0 --port 18792 --reload

web:
	cd web && npm run build

test:
	$(PYTHON) -m pytest

clean:
	rm -rf .venv
	rm -rf daemon/build daemon/dist daemon/*.egg-info
	rm -rf gateway/build gateway/dist gateway/*.egg-info
	rm -rf web/dist
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
