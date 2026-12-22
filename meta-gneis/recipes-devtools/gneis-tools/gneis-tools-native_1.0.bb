SUMMARY = "Programs that scripts/assemble runs outside of the build"
LICENSE = "CLOSED"

inherit native deploy

DEPENDS = "dosfstools-native erofs-utils-native mtools-native systemd-boot-native systemd-repart-native \
           python3-native python3-pefile-native"

do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install[noexec] = "1"
do_populate_sysroot[noexec] = "1"

# Programs built by Yocto find their libraries relative to themselves, so the
# directory works from any place.
do_deploy() {
	tar --sort=name --owner=0 --group=0 --numeric-owner -C ${RECIPE_SYSROOT_NATIVE} \
		-cf ${DEPLOYDIR}/gneis-tools.tar --exclude=./usr/share --exclude=./usr/include ./usr
}
addtask deploy after do_prepare_recipe_sysroot before do_build
