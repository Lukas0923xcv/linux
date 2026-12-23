# The build only needs protoc, and neither the C library for the format nor tests.
DEPENDS:remove = "protobuf-c protobuf-c-native"
DEPENDS += "protobuf-native"

# Its own Makefile installs only netavark as well. The other programs are for its tests.
do_install:append() {
	rm ${D}${libexecdir}/podman/netavark-*
}
