PYTHON ?= python3

.PHONY: install check test lint types config
install:
	$(PYTHON) -m pip install -r requirements-dev.txt

check: lint types config test

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

types:
	$(PYTHON) -m mypy

config:
	$(PYTHON) -m geoheat validate-config

test:
	$(PYTHON) -m pytest --cov=geoheat --cov-report=term-missing
