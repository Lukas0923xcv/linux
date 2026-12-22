SUMMARY = "Stable Linux kernel with the Gneis configuration"
LIC_FILES_CHKSUM = "file://COPYING;md5=6bc538ed5bd9a7fc9398086aedcd7e46"

require recipes-kernel/linux/linux-yocto.inc
include recipes-kernel/linux/cve-exclusion.inc

# linux-yocto follows the stable releases weeks to months later, so security
# fixes would arrive late. "make release" moves this pin to the latest release.
LINUX_VERSION = "6.18.70"
SRCREV_machine = "faea3d7bf80f735e5d82e7aff9702cf9001fdb07"
KBRANCH = "linux-6.18.y"
PV = "${LINUX_VERSION}"

SRC_URI = "git://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git;protocol=https;name=machine;branch=${KBRANCH} \
           file://defconfig \
           file://gneis-vm.cfg \
           file://gneis-storage.cfg \
           file://gneis-net.cfg \
           file://gneis-hardening.cfg \
           file://0001-randstruct-accept-a-fixed-seed.patch"

COMPATIBLE_MACHINE = "^gneis-x86-64$"

KCONFIG_MODE = "--allnoconfig"
# A feature of Yocto's kernel metadata, which this recipe does not use.
KERNEL_FEATURES:remove = "cfg/efi.scc"

# Stop when an option from the files above does not reach the final config.
KCONF_AUDIT_LEVEL = "2"
KMETA_AUDIT_WERROR = "1"

LINUX_VERSION_EXTENSION = "-gneis"

# Without a fixed seed, structure layouts and entropy constants would differ in
# every build.
RANDSTRUCT_SEED = "${@__import__('hashlib').sha256(d.getVar('LINUX_VERSION').encode()).hexdigest()}"
export RANDSTRUCT_SEED
EXTRA_OEMAKE += "KCFLAGS=-frandom-seed=${RANDSTRUCT_SEED}"

# The Swiss German keymap is compiled in, so the image needs neither loadkeys
# nor keymap files, and it is active when the passphrase is asked for.
DEPENDS += "kbd-native"
do_configure:append() {
	loadkeys --mktable --unicode \
		${STAGING_DATADIR_NATIVE}/keymaps/i386/qwertz/de_CH-latin1.map.gz \
		> ${S}/drivers/tty/vt/defkeymap.c_shipped
}
