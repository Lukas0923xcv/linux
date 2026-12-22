FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

SRC_URI += "file://auth-passwd-stdlib.patch"

# OpenSSH brings ed25519, X25519, ML-KEM, sntrup and ChaCha20 itself. Without
# OpenSSL it contains no RSA or ECDSA code and does not load libcrypto.
DEPENDS:remove = "zlib openssl"
PACKAGECONFIG = "systemd-sshd-socket-mode hostkey-ed25519"
# The recipe's "off" would also remove sk-ssh-ed25519 from sshd.
PACKAGECONFIG[fido2] = "--with-security-key-builtin,--without-security-key-builtin,libfido2"
EXTRA_OECONF += "--without-openssl --without-zlib --disable-pkcs11 \
                 --disable-lastlog --disable-utmp --disable-utmpx --disable-wtmp --disable-wtmpx \
                 --with-sandbox=seccomp_filter"

OPENSSH_HOST_KEY_DIR = "/var/lib/gneis/ssh"

do_install:append() {
	# moduli is for a key exchange that needs OpenSSL. The rest is for sysvinit
	# and for images without a persistent key.
	rm ${D}${sysconfdir}/ssh/moduli ${D}${sysconfdir}/ssh/sshd_config_readonly
	rm -r ${D}${sysconfdir}/default ${D}${sysconfdir}/init.d
}
