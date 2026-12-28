PY ?= python3

.PHONY: test read lint instruments
test:
	$(PY) -m unittest discover -s tests -p 'test_*.py'

read:
	$(PY) -m basis.cli read examples/claims.json; test $$? -eq 1

lint:
	$(PY) -m compileall -q basis tests

instruments:
	$(PY) -m basis.cli instruments --family-root ..
