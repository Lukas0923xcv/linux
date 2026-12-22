SUMMARY = "Settings, firewall, access control and units of Gneis"
LICENSE = "CLOSED"

# files/rootfs has the same layout as the image.
SRC_URI = "file://rootfs"
S = "${UNPACKDIR}/rootfs"

inherit allarch

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
	cp -R --no-dereference --preserve=mode,links ${S}/. ${D}
	install -d ${D}${sysconfdir}
	ln -s ../var/lib/gneis/config ${D}${sysconfdir}/gneis
	ln -s ../run/gneis/shadow ${D}${sysconfdir}/shadow
	ln -s multi-user.target ${D}${systemd_system_unitdir}/default.target
}

FILES:${PN} = "${prefix} ${sysconfdir}"
RDEPENDS:${PN} = "busybox nftables openssh-keygen systemd"
