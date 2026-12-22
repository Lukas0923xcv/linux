# Run "make hooks" once after cloning.
.PHONY: keys build apparmor-features parse lint secret-scan test test-host hooks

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
test:
	scripts/container test tests/run --work /work/tests/$(shell date +%Y%m%d-%H%M%S) \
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

hooks:
	git config core.hooksPath .githooks
