# Every recipe with an account of its own asks for this package. In Gneis the
# accounts come from the tables of base-passwd and /etc/shadow is written at each
# start, so nothing is left to do here. The image recipe removes the package.
pkg_postinst:${PN}:class-target() {
	:
}
