SUMMARY = "The program on the USB stick that installs Gneis on a disk"
LICENSE = "CLOSED"

# files/rootfs has the same layout as the image. What is in /etc there takes the place of
# a file with the same name in gneis-base.
SRC_URI = "file://rootfs file://apparmor"
S = "${UNPACKDIR}/rootfs"
B = "${WORKDIR}/build"

inherit allarch gneis-apparmor

do_configure[noexec] = "1"

do_compile() {
	${GNEIS_APPARMOR_PARSER} --write-cache --cache-loc ${B}/policy ${UNPACKDIR}/apparmor/gneis-installer
}

do_install() {
	cp -R --no-dereference --preserve=mode,links ${S}/. ${D}
	install -d ${D}${sysconfdir}/apparmor
	cp -R ${B}/policy ${D}${sysconfdir}/apparmor/earlypolicy
	chmod -R u=rwX,go=rX ${D}${sysconfdir}/apparmor
	# The list of features is the same as in gneis-base.
	rm ${D}${sysconfdir}/apparmor/earlypolicy/*/.features
}

FILES:${PN} = "${prefix} ${sysconfdir}"
RDEPENDS:${PN} = "busybox dosfstools gneis-base systemd"
