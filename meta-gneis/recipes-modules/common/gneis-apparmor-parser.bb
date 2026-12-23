SUMMARY = "Answer for container engines that look for the AppArmor compiler"
LICENSE = "CLOSED"

SRC_URI = "file://apparmor_parser"
S = "${UNPACKDIR}"

inherit allarch

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
	install -D -m 0755 ${S}/apparmor_parser ${D}${sbindir}/apparmor_parser
}
