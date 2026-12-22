# One zone instead of the whole database.
PACKAGES = "${PN}"
RDEPENDS:${PN} = ""
FILES:${PN} = "${datadir}/zoneinfo ${sysconfdir}/localtime"

do_install() {
	install -D -m 0644 ${B}/zoneinfo/${DEFAULT_TIMEZONE} ${D}${datadir}/zoneinfo/${DEFAULT_TIMEZONE}
	install -d ${D}${sysconfdir}
	ln -s ..${datadir}/zoneinfo/${DEFAULT_TIMEZONE} ${D}${sysconfdir}/localtime
}
