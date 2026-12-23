# The newest release of the series 17, which gets fixes until November 2029.
PV = "17.12"
CHECKSUM = "9cf136a703d8ee2f83465c43be4e9e8e7930c82b0bfba13be7e2537be769ac55"
SRC_URI[sha256sum] = "${CHECKSUM}"
# This patch has the version number in it, so it only fits one release.
SRC_URI:remove = "file://0003-configure.ac-bypass-autoconf-2.69-version-check.patch"

# The server, the programs an administrator needs, and the extensions. The unit, the
# configuration and the account in the image come from gneis-postgresql.
PACKAGECONFIG = "openssl zlib"
# configure does not know --without-uuid. gen_random_uuid() is there without it.
PACKAGECONFIG[uuid] = "--with-uuid=e2fs,,util-linux"
DEPENDS:remove = "libnsl2 perl"
EXTRA_PYTHON_DEPENDS:class-target = ""
# These two let the perl of the build use the settings of one for the target, which is not built.
unset PERLCONFIGTARGET
unset PERL_ARCHLIB
SYSTEMD_SERVICE:${PN} = ""
INITSCRIPT_PACKAGES = ""

# The recipe gives files to this account while it builds. The package that would make
# the account in the image is never installed.
usernum = "202"
groupnum = "202"
USERADD_PACKAGES = "${PN}-server-dev"
USERADD_PARAM:${PN}-server-dev = "${USERADD_PARAM:${PN}}"
GROUPADD_PARAM:${PN}-server-dev = "${GROUPADD_PARAM:${PN}}"

do_configure:prepend() {
	# What the patch did: another version of autoconf is fine.
	sed -i '/^m4_if(m4_defn(\[m4_PACKAGE_VERSION\])/,/^your responsibility/d' ${S}/configure.ac
	# Clients look for the server there, and it is not open to every program like /tmp.
	sed -i 's,\(#define DEFAULT_PGSOCKET_DIR *\)"/tmp",\1"/run/postgresql",' ${S}/src/include/pg_config_manual.h
}

GNEIS_POSTGRESQL_PROGRAMS = "\
    createdb createuser dropdb dropuser initdb pg_basebackup pg_checksums \
    pg_controldata pg_dump pg_dumpall pg_isready pg_restore postgres psql \
    reindexdb vacuumdb"

do_install:append() {
	mkdir ${D}/keep
	for program in ${GNEIS_POSTGRESQL_PROGRAMS}; do
		mv ${D}${bindir}/$program ${D}/keep/
	done
	rm -r ${D}${bindir} ${D}${sysconfdir} ${D}${localstatedir} ${D}${systemd_unitdir} ${D}${libdir}/${BPN}/tutorial
	mv ${D}/keep ${D}${bindir}
}

# One package for all of it.
RDEPENDS:${PN} = "${PN}-client ${PN}-contrib ${PN}-timezone"
FILES:${PN} = "${bindir} ${libdir}/${BPN} ${datadir}/${BPN}"
FILES:${PN}-server-dev += "${libdir}/${BPN}/pgxs"
pkg_postinst:${PN}() {
}
