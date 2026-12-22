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

# The only key whose modules and module images the kernel accepts. The private
# half never enters the build.
GNEIS_MODULE_CERT = "${GNEIS_CERTIFICATES}/module.crt"
do_configure[file-checksums] += "${GNEIS_MODULE_CERT}:True"
do_configure:prepend() {
	[ -f ${GNEIS_MODULE_CERT} ] || bbfatal "${GNEIS_MODULE_CERT} is missing. Run: make keys build"
	install -m 0644 ${GNEIS_MODULE_CERT} ${B}/gneis-module.crt
}

# The seed decides how structures are laid out in memory. With a random one no
# build could be repeated, so it comes from the certificate: every owner of keys
# gets another layout, and the same one each time.
python () {
    import hashlib, os
    cert = d.getVar('GNEIS_MODULE_CERT')
    bb.parse.mark_dependency(d, cert)
    seed = d.getVar('LINUX_VERSION').encode()
    if os.path.exists(cert):
        with open(cert, 'rb') as f:
            seed += f.read()
    d.setVar('RANDSTRUCT_SEED', hashlib.sha256(seed).hexdigest())
}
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

# scripts/check-image compares it with the recommendations for a hardened kernel.
do_deploy:append() {
	install -m 0644 ${B}/.config ${DEPLOYDIR}/kernel-config-${MACHINE}
}
