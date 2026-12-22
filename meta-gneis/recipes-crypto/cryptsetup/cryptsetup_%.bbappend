# Argon2 comes from OpenSSL like everything else.
PACKAGECONFIG:class-target = "blkid kernel_crypto keyring luks2 openssl"
# The recipe still has the defaults of cryptsetup 2.3.
LUKS2_PBKDF = "argon2id"

# systemd uses only the library.
do_install:append:class-target() {
	rmdir ${D}${sbindir}
}

PACKAGES =+ "libcryptsetup"
FILES:libcryptsetup = "${libdir}/libcryptsetup${SOLIBS}"
# Yocto does not find this library itself, because lvm2 packages it.
RDEPENDS:libcryptsetup = "libdevmapper"
