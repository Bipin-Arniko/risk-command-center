.PHONY: help setup run test lint report clean

help:  ## Show this help message
	@echo "Risk Command Center - Available commands:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

setup:  ## Install dependencies and setup pre-commit hooks
	pip install -r requirements.txt
	pre-commit install

run:  ## Launch Streamlit application
	streamlit run app.py

test:  ## Run test suite
	pytest -v

lint:  ## Check code quality
	ruff check .
	black --check .
	mypy .

format:  ## Format code
	ruff check . --fix
	black .

report:  ## Generate risk memo
	python -m reporting.report --positions data/positions.csv --tickers NIFTYBEES.NS,HDFCBANK.NS,TCS.NS,RELIANCE.NS,SBIN.NS --start 2018-01-01 --end 2024-12-31

clean:  ## Clean cache and temporary files
	rm -rf cache/
	rm -rf reports/
	rm -rf __pycache__/
	rm -rf .pytest_cache/
	rm -rf .mypy_cache/
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -delete

install-dev:  ## Install development dependencies
	pip install -r requirements.txt
	pre-commit install

build:  ## Build distribution packages
	python -m build

docker-build:  ## Build Docker image
	docker build -t risk-command-center .

docker-run:  ## Run Docker container
	docker run -p 8501:8501 risk-command-center
