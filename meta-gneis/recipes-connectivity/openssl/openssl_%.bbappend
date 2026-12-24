# The newest point release of the branch 3.5. OpenSSL reads what strangers send, and Yocto
# follows only with its own releases. The programs for the build keep Yocto's version.
PV:class-target = "3.5.10"
CHECKSUM = "809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03"
SRC_URI:remove:class-target = "http://www.openssl.org/source/openssl-${PV}.tar.gz"
SRC_URI:append:class-target = " https://github.com/openssl/openssl/releases/download/openssl-${PV}/openssl-${PV}.tar.gz;sha256sum=${CHECKSUM}"

# These are Perl scripts, and Perl would have to be built for them.
do_install:append:class-target() {
	rm -r ${D}${libdir}/ssl-3/misc ${D}${bindir}/c_rehash
}
RDEPENDS:${PN}-misc:class-target = ""
