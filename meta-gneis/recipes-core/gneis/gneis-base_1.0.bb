SUMMARY = "Settings, firewall, access control and units of Gneis"
LICENSE = "CLOSED"

# files/rootfs has the same layout as the image.
SRC_URI = "file://rootfs file://apparmor file://apparmor-features"
S = "${UNPACKDIR}/rootfs"
B = "${WORKDIR}/build"

DEPENDS = "apparmor-native"

inherit allarch

do_configure[noexec] = "1"

# systemd loads the compiled profiles before it starts anything else. It finds
# them under a checksum of what the kernel can do, so the image needs no compiler.
# When a new kernel can do more, "make apparmor-features" updates the list.
do_compile() {
	apparmor_parser --config-file /dev/null --features-file ${UNPACKDIR}/apparmor-features \
		--Include ${UNPACKDIR}/apparmor/include --skip-kernel-load --write-cache --cache-loc ${B}/policy \
		$(find ${UNPACKDIR}/apparmor -maxdepth 1 -type f | LC_ALL=C sort)
}

do_install() {
	cp -R --no-dereference --preserve=mode,links ${S}/. ${D}
	install -d ${D}${sysconfdir}/apparmor
	cp -R ${B}/policy ${D}${sysconfdir}/apparmor/earlypolicy
	chmod -R u=rwX,go=rX ${D}${sysconfdir}/apparmor
	ln -s ../var/lib/gneis/config ${D}${sysconfdir}/gneis
	ln -s ../run/gneis/shadow ${D}${sysconfdir}/shadow
	ln -s multi-user.target ${D}${systemd_system_unitdir}/default.target
}

FILES:${PN} = "${prefix} ${sysconfdir}"
RDEPENDS:${PN} = "busybox nftables openssh-keygen systemd"
