.PHONY: test demo doctor capabilities install

install:
	python3 -m pip install -e ".[dev]"

test:
	python3 tests/run_all.py

demo:
	python3 -m linuxlens.cli demo

doctor:
	python3 -m linuxlens.cli doctor

capabilities:
	python3 -m linuxlens.cli capabilities
