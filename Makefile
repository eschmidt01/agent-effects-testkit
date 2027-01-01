.PHONY: install test property lint format typecheck coverage build demo check clean \
        compile check-docs check-langgraph typecheck-langgraph coverage-langgraph require-langgraph

install:
	python -m pip install -e '.[dev]'

test:
	pytest

property:
	pytest tests/test_hypothesis_refund.py

lint:
	ruff check .
	ruff format --check .

format:
	ruff format .

typecheck-langgraph: EXTRA_SOURCES = examples/langgraph
typecheck typecheck-langgraph:
	mypy --strict src tests $(EXTRA_SOURCES)

compile:
	python -m compileall -q src tests examples scripts

# Guard against silently skipping the integration suite when its extra is missing.
coverage-langgraph: require-langgraph
require-langgraph:
	python -c "from langgraph.checkpoint.memory import InMemorySaver; from importlib.metadata import version; print(version('langgraph')); InMemorySaver()"

coverage: COVERAGE_SCOPE = --omit='*/agent_effects/integrations/*'
coverage coverage-langgraph:
	python -m coverage run -m pytest
	python -m coverage report $(COVERAGE_SCOPE)
	python -m coverage xml $(COVERAGE_SCOPE)

build:
	python -m build

demo:
	agent-effects demo --agent naive || test $$? -eq 1
	agent-effects demo --agent idempotent
	agent-effects demo --agent reconcile

check: lint typecheck coverage compile

check-langgraph: lint typecheck-langgraph coverage-langgraph compile

check-docs:
	mkdocs build --strict
	python scripts/check_docs_site.py site

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist site
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
