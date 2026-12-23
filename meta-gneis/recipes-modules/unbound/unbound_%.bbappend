# The newest release. The recipe has 1.24.2, without the fixes for 25 published holes.
PV = "1.26.3"
SRCREV = "23ce5c3b5d2e28160abe81a5cb9cc2741ca4f5f6"
unset SRC_URI
SRC_URI = "git://github.com/NLnetLabs/unbound.git;protocol=https;nobranch=1;tag=release-${PV}"

# Only the server. The configuration, the unit and the account come from
# gneis-unbound, and nobody starts the other programs.
PACKAGECONFIG = ""
RDEPENDS:${PN} = ""
SYSTEMD_SERVICE:${PN} = ""

do_install:append() {
	# The keys of the DNS root that unbound-anchor starts with. The server keeps its
	# own copy of them up to date.
	install -d ${D}${datadir}/unbound
	grep -o '\. IN DS [0-9]* [0-9]* [0-9]* [0-9A-F]*' ${S}/smallapp/unbound-anchor.c > ${D}${datadir}/unbound/root.key
}

PACKAGE_BEFORE_PN = "${PN}-tools"
FILES:${PN}-tools = "${sbindir}/unbound-* ${libdir}/libunbound.so.* ${sysconfdir} ${systemd_system_unitdir}"
