# Three kernels come from the same source: for virtual machines, for physical ones and
# for the installer on the USB stick. They differ in the drivers.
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

# Each module is a package of its own, and no name carries the version.
KERNEL_MODULE_PACKAGE_SUFFIX = ""
KERNEL_MODULE_PROVIDE_VIRTUAL = "0"
python () {
    d.delVar('PKG:' + d.getVar('KERNEL_PACKAGE_NAME') + '-base')
}

# Every image gets the list of all modules, so that modprobe finds those that a
# module of Gneis adds later. depmod would only list the ones in the image itself.
# gneis-image.inc puts the files in their place.
do_install:append() {
	modules=${D}${nonarch_base_libdir}/modules
	install -d ${WORKDIR}/index/lib ${D}${nonarch_libdir}/gneis/kernel/${KERNEL_VERSION}
	ln -sfn $modules ${WORKDIR}/index/lib/modules
	depmod -b ${WORKDIR}/index -F System.map ${KERNEL_VERSION}
	mv $modules/${KERNEL_VERSION}/modules.*.bin $modules/${KERNEL_VERSION}/modules.softdep \
		${D}${nonarch_libdir}/gneis/kernel/${KERNEL_VERSION}
	rm $modules/${KERNEL_VERSION}/modules.*
	# The kernel of the installer has no modules, and an empty directory fits in no package.
	rmdir --ignore-fail-on-non-empty $modules/${KERNEL_VERSION} $modules
}
FILES:${KERNEL_PACKAGE_NAME}-base = "${nonarch_libdir}/gneis/kernel"

# The SBOM lists the files that the kernel was built from, and the CVE check skips what
# is only in others. Yocto takes them from debug information, which is not built here,
# but the build system of the kernel has the same names.
SPDX_INCLUDE_COMPILED_SOURCES = "1"
do_package[postfuncs] += "save_kernel_sources"
python save_kernel_sources() {
    import re
    from pathlib import Path
    from oe.package import save_debugsources_info
    file_in_source = re.compile(re.escape(d.getVar('S')) + r'/(\S+)')
    names = set()
    for file in Path(d.getVar('B')).rglob('.*.o.cmd'):
        names.update(file_in_source.findall(file.read_text()))
    save_debugsources_info([('vmlinux', [d.getVar('KERNEL_SRC_PATH') + '/' + name for name in names])], d)
}

# scripts/check-image compares the configuration with the recommendations for a
# hardened kernel. scripts/assemble signs the modules with sign-file.
do_deploy:append() {
	install -m 0644 ${B}/.config ${DEPLOYDIR}/${KERNEL_DEPLOYSUBDIR}/kernel-config
	install -m 0755 ${B}/scripts/sign-file ${DEPLOYDIR}/${KERNEL_DEPLOYSUBDIR}/sign-file
}
# For the SBOM, Yocto unpacks the source of every kernel but the preferred one again, and
# that empties the directory in which the kernel was built.
addtask deploy before do_create_spdx
