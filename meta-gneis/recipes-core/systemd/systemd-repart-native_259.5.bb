SUMMARY = "Partition and signing tools of systemd for the build machine"

FILESEXTRAPATHS:prepend = "${COREBASE}/meta/recipes-core/systemd/systemd:"
require recipes-core/systemd/systemd.inc

inherit pkgconfig meson native

DEPENDS = "cryptsetup-native gperf-native libcap-native openssl-native python3-jinja2-native util-linux-native"

EXTRA_OEMESON += "-Dmode=release -Dauto_features=disabled -Dtests=false -Dpam=disabled \
                  -Dsysvinit-path= -Dsysvrcnd-path= \
                  -Dblkid=enabled -Dfdisk=enabled -Dlibcryptsetup=enabled -Dopenssl=enabled -Drepart=enabled"
MESON_TARGET = "systemd-repart:executable systemd-sbsign:executable"

do_install() {
	install -d ${D}${bindir} ${D}${libdir}
	install -m 0755 ${B}/systemd-repart ${B}/systemd-sbsign ${D}${bindir}
	install -m 0644 ${B}/src/shared/libsystemd-shared-*.so ${D}${libdir}
}
