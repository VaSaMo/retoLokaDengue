PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

.PHONY: oro oro-prueba predicciones predicciones-casos predicciones-prueba test

# Reconstruye la tabla oro desde un clon limpio: entrega_modelo/ -> plata/ -> oro/.
oro:
	$(PYTHON) scripts/preparar_plata.py
	$(PYTHON) scripts/validar_contrato.py
	$(PYTHON) scripts/construir_oro.py

oro-prueba:
	$(PYTHON) scripts/construir_oro.py --prueba

predicciones:
	$(PYTHON) -m modelo.cli

predicciones-casos:
	$(PYTHON) -m modelo.cli --casos

predicciones-prueba:
	$(PYTHON) -m modelo.cli --prueba

test:
	$(PYTHON) -m pytest -q
