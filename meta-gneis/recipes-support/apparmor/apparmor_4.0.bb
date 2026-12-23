SUMMARY = "AppArmor library and the compiler for its profiles"
HOMEPAGE = "https://apparmor.net"
LICENSE = "GPL-2.0-only & LGPL-2.1-only"
LICENSE:${PN} = "LGPL-2.1-only"
LICENSE:${PN}-parser = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://COPYING.LGPL;md5=a6f89e2100d9b6cdffcea4f398e37343 \
                    file://../../parser/COPYING.GPL;md5=900b1f443f37d7354394fb08a813d3be"

# The recipe of meta-security always builds the Perl and Python tools and the
# profiles for other programs as well. systemd needs the library, and the parser
# compiles the profiles of Gneis during the build.
PV = "4.0.3"
SRC_URI = "git://gitlab.com/apparmor/apparmor.git;branch=apparmor-4.0;protocol=https"
SRCREV = "b4dfdf50f50ed1d64161424d036a2453645f0cfe"
S = "${UNPACKDIR}/${BP}/libraries/libapparmor"
# The parser is outside of S, and no build path may stay in its debug information.
DEBUG_PREFIX_MAP_EXTRA:append = " -ffile-prefix-map=${UNPACKDIR}/${BP}=${TARGET_DBGSRC_DIR}"

DEPENDS = "autoconf-archive-native bison-native flex-native"

inherit autotools-brokensep pkgconfig

EXTRA_OECONF = "--disable-man-pages --without-perl --without-python --without-ruby"
# The parser has the library built in.
DISABLE_STATIC = ""

do_compile:append() {
	oe_runmake -C ${S}/../../parser apparmor_parser
}

do_install:append() {
	install -D -m 0755 ${S}/../../parser/apparmor_parser ${D}${sbindir}/apparmor_parser
}

PACKAGE_BEFORE_PN = "${PN}-parser"
FILES:${PN}-parser = "${sbindir}"

BBCLASSEXTEND = "native"
