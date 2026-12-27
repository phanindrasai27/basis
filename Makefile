PY ?= python3

.PHONY: test read lint
test:
	$(PY) -m unittest discover -s tests -p 'test_*.py'

read:
	$(PY) -m basis.cli read examples/claims.json; test $$? -eq 1

lint:
	$(PY) -m compileall -q basis tests

.PHONY: conformance
conformance:
	$(PY) -m unittest discover -s tests -p test_conformance.py -v
