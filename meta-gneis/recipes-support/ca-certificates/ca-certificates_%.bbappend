# Only the list of public authorities, in one file. "gneis apply" adds those of
# the owner to it, so the file that programs read is on /run.
do_install:append:class-target() {
	cat ${D}${datadir}/ca-certificates/mozilla/*.crt > ${B}/mozilla.crt
	rm -r ${D}${prefix} ${D}${sysconfdir}
	install -D -m 0644 ${B}/mozilla.crt ${D}${datadir}/ca-certificates/mozilla.crt
	install -d ${D}${sysconfdir}/ssl/certs
	ln -s ../../../run/gneis/ca-certificates.crt ${D}${sysconfdir}/ssl/certs/ca-certificates.crt
}

pkg_postinst:${PN}:class-target() {
	:
}
CONFFILES:${PN}:class-target = ""
RDEPENDS:${PN}:remove:class-target = "openssl-bin openssl"
