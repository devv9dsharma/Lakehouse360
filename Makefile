PYTHON ?= python3.11
ENV_PYTHON := .venv/bin/python
WORK ?= .work
PORT ?= 8765
ORDERS ?= 12000
SEED ?= 360
TRIALS ?= 3

.PHONY: setup test reproduce demo serve
setup:
	$(PYTHON) -c 'import sys; assert sys.version_info[:2] == (3, 11), "Python 3.11 is required"'
	$(PYTHON) -m venv .venv
	$(ENV_PYTHON) -m pip install --disable-pip-version-check --no-cache-dir -r requirements.lock
	$(ENV_PYTHON) -m pip check

test:
	$(ENV_PYTHON) -m pytest -q

reproduce:
	$(ENV_PYTHON) -m lakehouse.evaluate --out "$(WORK)" --orders "$(ORDERS)" --seed "$(SEED)" --trials "$(TRIALS)"

demo:
	$(ENV_PYTHON) -m lakehouse.demo --out "$(WORK)"

serve:
	$(ENV_PYTHON) -m lakehouse serve --work "$(WORK)" --port "$(PORT)"
