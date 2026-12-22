PACKAGECONFIG:class-target = "blkid internal-argon2 kernel_crypto keyring luks2 openssl"
# The recipe still has the defaults of cryptsetup 2.3.
LUKS2_PBKDF = "argon2id"

# systemd uses only the library.
PACKAGES =+ "libcryptsetup"
FILES:libcryptsetup = "${libdir}/libcryptsetup${SOLIBS}"
