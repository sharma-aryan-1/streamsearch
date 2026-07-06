# StreamSearch — task runner.
# On Windows without `make`, run the underlying commands directly (see README),
# or install make (`winget install GnuWin32.Make`). The demo/proof hosts are
# Linux, where these targets run as-is.

PY ?= .venv/bin/python
ifeq ($(OS),Windows_NT)
	PY = .venv/Scripts/python.exe
endif

.PHONY: setup test build-index demo up produce stream record all

setup:            ## create venv deps
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt

test:             ## run the test suite
	$(PY) -m pytest -q

build-index:      ## build the baked-in demo index from the sample corpus
	$(PY) scripts/build_index.py

demo:             ## run the demo tier locally (FastAPI + Streamlit together)
	$(PY) app/dev.py

up:               ## start the proof-tier infra (redpanda, cassandra, qdrant)
	docker compose up -d

produce:          ## stream the corpus into the Kafka topic (proof tier)
	$(PY) producer/produce.py

stream:           ## run the Spark Structured Streaming job (proof tier, containerized)
	docker compose --profile stream up --build spark-job

record:           ## print the proof-tier recording steps
	@cat scripts/record_demo.md

all: build-index demo   ## build the demo index then launch the local demo
