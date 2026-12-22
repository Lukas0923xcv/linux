# Only "nft -f" is used: no Python, no JSON, no line editor and no libgmp.
PACKAGECONFIG = "mini-gmp"

do_install:append() {
	# Example rules and the passive OS fingerprints.
	rm -r ${D}${sysconfdir}/nftables ${D}${datadir}/nftables
}
