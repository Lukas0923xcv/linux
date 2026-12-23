# Capabilities matter only to setuid programs. This saves libcap.
PACKAGECONFIG:class-target = ""

do_install:append:class-target() {
	rm ${D}${bindir}/mpicalc
}
