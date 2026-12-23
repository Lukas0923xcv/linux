# Run "make hooks" once after cloning.
.PHONY: keys build apparmor-features parse lint secret-scan test test-host release hooks

VERSION := $(shell sed -n 's/^DISTRO_VERSION = "\(.*\)"/\1/p' meta-gneis/conf/distro/gneis.conf)

# Existing keys are never replaced.
keys:
	scripts/keys

build:
	scripts/build

# Needed after a kernel update that changed what AppArmor can do. "make test" fails
# in that case.
apparmor-features:
	scripts/apparmor-features

# Boots the image from "make build" in QEMU. ONLY=text runs only the scenarios
# with that text in their name. KEEP_DISKS=1 keeps the disks of the VMs, 2 GB in all.
RESULTS ?= $(shell date +%Y%m%d-%H%M%S)
test:
	scripts/container test tests/run --work /work/tests/$(notdir $(RESULTS)) \
		$(if $(KEEP_DISKS),--keep-disks) $(if $(ONLY),--only $(ONLY)) /work/images/gneis-vm-$(VERSION).qcow2

parse:
	scripts/build --parse

lint:
	scripts/lint

secret-scan:
	scripts/secret-scan

# Tests of the host scripts, without a VM.
test-host:
	tests/host/secret-scan
	tests/host/settings
	tests/host/updates
	tests/host/cves

# Moves to the newest point releases, builds, checks for known vulnerabilities, tests
# and puts the result into build/release. VERSION=0.2.0 sets the version.
release:
	scripts/release $(if $(filter command line,$(origin VERSION)),$(VERSION))

hooks:
	git config core.hooksPath .githooks
