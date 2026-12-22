.DEFAULT_GOAL := help
# [mode:production]
.PHONY: help init-dev init-prod lint test security check docs release clean
# [/mode]
# [mode:research]
.PHONY: help init lint security check docs clean
# [/mode]

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

# [mode:production]
init-dev: ## Set up a dev environment: all dependency groups, git hooks, .env
	uv sync
	uv run pre-commit install
	@test -f .env || { cp .env.example .env && echo "Created .env from .env.example: fill in the values."; }

init-prod: ## Set up production: runtime dependencies only, exactly as in uv.lock
	@test -f .env || { echo "Missing .env: copy .env.example to .env and fill in the values."; exit 1; }
	uv sync --locked --no-default-groups --no-editable
# [/mode]
# [mode:research]
init: ## Set up the environment: all dependency groups, git hooks, .env
	uv sync
	uv run pre-commit install
	@test -f .env || { cp .env.example .env && echo "Created .env from .env.example: fill in the values."; }
# [/mode]

lint: ## Run all pre-commit hooks on all files (ruff, mypy, gitleaks...)
	uv run pre-commit run --all-files

# [mode:production]
test: ## Run the test suite with coverage
	uv run pytest --cov --cov-report=term-missing
# [/mode]

security: ## Scan the code (bandit) and the dependencies (pip-audit) for vulnerabilities
	uv sync --all-groups
# [mode:production]
	uv run --with bandit bandit -r src/ tests/ -c pyproject.toml --severity-level medium
# [/mode]
# [mode:research]
	uv run --with bandit bandit -r src/ -c pyproject.toml --severity-level medium
# [/mode]
	uv run --with pip-audit pip-audit

# [mode:research]
check: lint security ## Run everything CI runs
# [/mode]
# [mode:production]
check: lint test security ## Run everything CI runs
# [/mode]

docs: ## Serve the documentation with live reload on http://127.0.0.1:8000
	uv run --group docs mkdocs serve
# [mode:production]

release: ## Start the Release workflow on dev: make release BUMP=patch|minor|major
	@case "$(BUMP)" in patch|minor|major) ;; *) echo "Usage: make release BUMP=patch|minor|major" >&2; exit 1 ;; esac
	gh workflow run release.yml --ref dev -f bump=$(BUMP)
# [/mode]

clean: ## Remove caches and build artifacts
	rm -rf .mypy_cache .pytest_cache .ruff_cache .coverage htmlcov build dist site
	find . -type d -name __pycache__ -not -path "./.venv/*" -exec rm -rf {} +
