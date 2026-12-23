SUMMARY = "Settings, firewall, access control and units of Gneis"
LICENSE = "CLOSED"

# files/rootfs has the same layout as the image.
SRC_URI = "file://rootfs file://apparmor"
S = "${UNPACKDIR}/rootfs"
B = "${WORKDIR}/build"

inherit allarch gneis-apparmor useradd

# Downloads run in this account.
USERADD_PACKAGES = "${PN}"
USERADD_PARAM:${PN} = "--system --user-group --home-dir / --no-create-home --shell /usr/sbin/nologin gneis-fetch"

# The only key whose downloads this system accepts. Its private half never enters
# the build.
GNEIS_UPDATE_KEY = "${GNEIS_CERTIFICATES}/update.pgp"
do_install[file-checksums] += "${GNEIS_UPDATE_KEY}:True"

# "gneis module list" shows the first line of what each module says about itself.
def gneis_module_list(d):
    lines = []
    for name in sorted(d.getVar('GNEIS_MODULES').split()):
        file = f'recipes-modules/{name}/files/rootfs/usr/lib/gneis/modules/{name}/about'
        path = bb.utils.which(d.getVar('BBPATH'), file)
        if not path:
            bb.fatal(f'GNEIS_MODULES has "{name}", but no layer has {file}')
        bb.parse.mark_dependency(d, path)
        with open(path, encoding='utf-8') as f:
            lines.append(name + ' ' + f.readline().strip())
    return '\\n'.join(lines)
GNEIS_MODULE_LIST = "${@gneis_module_list(d)}"

do_configure[noexec] = "1"

# systemd loads the compiled profiles before it starts anything else. It looks for
# them under a checksum of the features of the kernel.
do_compile() {
	${GNEIS_APPARMOR_PARSER} --write-cache --cache-loc ${B}/policy \
		$(find ${UNPACKDIR}/apparmor -type f | LC_ALL=C sort)
}

do_install() {
	cp -R --no-dereference --preserve=mode,links ${S}/. ${D}
	install -d ${D}${sysconfdir}/apparmor
	cp -R ${B}/policy ${D}${sysconfdir}/apparmor/earlypolicy
	chmod -R u=rwX,go=rX ${D}${sysconfdir}/apparmor
	ln -s ../var/lib/gneis/config ${D}${sysconfdir}/gneis
	# Fixed places in the software of modules. Without the module they lead nowhere.
	ln -s ../var/lib/gneis/config/containers ${D}${sysconfdir}/containers
	ln -s ../var/lib/gneis/config/docker ${D}${sysconfdir}/docker
	ln -s ../var/lib/gneis/config/rancher ${D}${sysconfdir}/rancher
	ln -s multi-user.target ${D}${systemd_system_unitdir}/default.target
	printf '%b\n' "${GNEIS_MODULE_LIST}" > ${D}${nonarch_libdir}/gneis/module-list
	[ -f ${GNEIS_UPDATE_KEY} ] || bbfatal "${GNEIS_UPDATE_KEY} is missing. Run: make keys build"
	install -m 0644 ${GNEIS_UPDATE_KEY} ${D}${nonarch_libdir}/systemd/import-pubring.pgp
}

FILES:${PN} = "${prefix} ${sysconfdir}"
# What only an installed system needs is in gneis-image.inc, because the installer has this
# package too: gnupg-gpgv, nftables and openssh-keygen.
RDEPENDS:${PN} = "busybox systemd"
