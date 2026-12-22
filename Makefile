# Run "make hooks" once after cloning.
.PHONY: build parse lint secret-scan test test-host hooks

build:
	scripts/build

parse:
	scripts/build --parse

lint:
	scripts/lint

secret-scan:
	scripts/secret-scan

# Tests of the host scripts, without a VM.
test-host:
	tests/host/secret-scan

hooks:
	git config core.hooksPath .githooks
