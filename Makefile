PY ?= python3

.PHONY: test read lint instruments control
test:
	$(PY) -m unittest discover -s tests -p 'test_*.py'

read:
	$(PY) -m basis.cli read examples/claims.json; test $$? -eq 1

lint:
	$(PY) -m compileall -q basis tests

.PHONY: conformance
conformance:
	$(PY) -m unittest discover -s tests -p test_conformance.py -v
instruments:
	$(PY) -m basis.cli instruments --family-root ..

# The one command: read every trace in the corpus against the policy and say what it caught,
# what it missed, and what nobody has read. Exit 1 is a confirmed violation, exit 3 is "not
# proven" - a flag nobody has read, a rule that could not run, or nothing to look at.
control:
	$(PY) -m basis.cli control check --policy examples/control/must-never.policy.json \
		--traces examples/control/corpus/planted.jsonl --labels examples/control/labels.json
