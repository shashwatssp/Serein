SHELL := /bin/sh
PYTHON ?= .venv/bin/python

ifeq ($(OS),Windows_NT)
PYTHON := .venv/Scripts/python.exe
endif

.PHONY: help setup doctor models chat talk eval bench test lint

help:
	@echo "Serein targets:"
	@echo "  make setup    create .venv and install the harness"
	@echo "  make doctor   check Python, audio, RAM, disk and models"
	@echo "  make models   download and verify models into ./models"
	@echo "  make chat     text chat in the terminal (full safety layer)"
	@echo "  make talk     full voice conversation"
	@echo "  make eval     run the 40-prompt evaluation"
	@echo "  make bench    latency and memory benchmark"
	@echo "  make test     pytest, including shared crisis vectors"
	@echo "  make lint     ruff check"

setup:
	python -m venv .venv
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -e "harness[dev]"

doctor:
	$(PYTHON) scripts/doctor.py

models:
	$(PYTHON) scripts/download_models.py

chat:
	$(PYTHON) -m serein_harness chat

talk:
	$(PYTHON) -m serein_harness voice

eval:
	$(PYTHON) scripts/eval.py

bench:
	$(PYTHON) scripts/bench.py

test:
	$(PYTHON) -m pytest harness/tests -q

lint:
	$(PYTHON) -m ruff check --config harness/pyproject.toml harness scripts
