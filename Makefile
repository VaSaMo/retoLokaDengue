PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

.PHONY: predicciones predicciones-casos predicciones-prueba test

predicciones:
	$(PYTHON) -m modelo.cli

predicciones-casos:
	$(PYTHON) -m modelo.cli --casos

predicciones-prueba:
	$(PYTHON) -m modelo.cli --prueba

test:
	$(PYTHON) -m pytest -q
