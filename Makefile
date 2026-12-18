PYTHON ?= python3
PYTHONPATH := src

.PHONY: hygiene lint test experiments receipts evidence verify clean

hygiene:
	$(PYTHON) tools/check_repo_hygiene.py

lint:
	$(PYTHON) tools/check_lint.py

test:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) tools/run_tests.py

experiments:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) experiments/run_all.py

receipts:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) tools/collect_metrics.py --skip-tests
	$(PYTHON) tools/check_numbers.py

evidence:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) tools/generate_evidence.py

verify: hygiene lint test
	$(PYTHON) tools/check_numbers.py

clean:
	rm -rf junit.xml coverage.json .coverage __pycache__ src/**/__pycache__ tests/__pycache__
