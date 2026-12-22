.DEFAULT_GOAL := help
.PHONY: help init lint security check docs clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

init: ## Set up the environment: all dependency groups, git hooks, .env
	uv sync
	uv run pre-commit install
	@test -f .env || { cp .env.example .env && echo "Created .env from .env.example: fill in the values."; }

lint: ## Run all pre-commit hooks on all files (ruff, mypy, gitleaks...)
	uv run pre-commit run --all-files


security: ## Scan the code (bandit) and the dependencies (pip-audit) for vulnerabilities
	uv sync --all-groups
	uv run --with bandit bandit -r src/ -c pyproject.toml --severity-level medium
	# CVE-2026-137940 (pillow, via matplotlib): no fixed release yet; remove once there is one
	uv run --with pip-audit pip-audit --ignore-vuln CVE-2026-137940

check: lint security ## Run everything CI runs

docs: ## Serve the documentation with live reload on http://127.0.0.1:8000
	uv run --group docs mkdocs serve

clean: ## Remove caches and build artifacts
	rm -rf .mypy_cache .pytest_cache .ruff_cache .coverage htmlcov build dist site
	find . -type d -name __pycache__ -not -path "./.venv/*" -exec rm -rf {} +
