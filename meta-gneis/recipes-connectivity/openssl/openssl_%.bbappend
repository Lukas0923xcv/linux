# These are Perl scripts, and Perl would have to be built for them.
do_install:append:class-target() {
	rm -r ${D}${libdir}/ssl-3/misc ${D}${bindir}/c_rehash
}
RDEPENDS:${PN}-misc:class-target = ""
