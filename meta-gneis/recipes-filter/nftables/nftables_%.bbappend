# No Python, no line editor and no libgmp. Podman passes its rules as JSON.
PACKAGECONFIG = "json mini-gmp"

do_install:append() {
	# Example rules and the passive OS fingerprints.
	rm -r ${D}${sysconfdir}/nftables ${D}${datadir}/nftables
}
