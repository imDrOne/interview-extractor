.PHONY: test validate install install-cli

test:
	PYTHONPATH=. python3 -m unittest discover -s tests -v

validate:
	agy plugin validate --strict .

install:
	bash scripts/install.sh

install-cli:
	bash scripts/install.sh --cli-only
