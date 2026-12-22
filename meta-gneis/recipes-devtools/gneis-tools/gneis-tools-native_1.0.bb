SUMMARY = "Programs that scripts/assemble and scripts/check-image run outside of the build"
LICENSE = "CLOSED"

inherit native deploy

DEPENDS = "dosfstools-native erofs-utils-native mtools-native systemd-boot-native systemd-tools-native \
           kernel-hardening-checker-native python3-native python3-pefile-native python3-pyelftools-native"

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
