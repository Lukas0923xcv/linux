# The newest release of the series. The layer is a few behind, and the last ones were
# mostly security fixes.
PV = "5.8.11"
SRCREV = "2fe8b50c2bfba110e8b9dfd28828d77c64973056"
SRC_URI = "git://github.com/containers/podman.git;protocol=https;branch=v5.8;destsuffix=${GO_SRCURI_DESTSUFFIX}"

# Containers of root, started on the command line or by systemd (Quadlet). Left out
# are the client for remote systems, containers of other users, and CNI. podman can
# check image signatures itself, without GnuPG.
BUILDTAGS = "apparmor seccomp systemd containers_image_openpgp \
             exclude_disk_quota exclude_graphdriver_btrfs exclude_graphdriver_zfs"
DEPENDS:remove = "gpgme gettext-native"

EXTRA_OEMAKE += "BUILDTAGS='${BUILDTAGS}' GIT_COMMIT=${SRCREV} NATIVE_GOOS=${BUILD_GOOS} NATIVE_GOARCH=${BUILD_GOARCH}"
# The Makefile replaces Yocto's flags for the linker, so they come back here.
EXTRA_OEMAKE += 'EXTRA_LDFLAGS="-linkmode external -extldflags \"${TARGET_LDFLAGS}\""'

# make does not notice that the tags have changed.
do_compile[cleandirs] = "${S}/src/import/bin"
do_compile() {
	cd ${S}/src/import
	export GOROOT="${STAGING_DIR_NATIVE}/${nonarch_libdir}/${HOST_SYS}/go"
	oe_runmake podman quadlet
}

do_install() {
	install -D -m 0755 ${S}/src/import/bin/podman ${D}${bindir}/podman
	install -D -m 0755 ${S}/src/import/bin/quadlet ${D}${libexecdir}/podman/quadlet
}

# gneis-podman has the units and the configuration.
SYSTEMD_SERVICE:${PN} = ""
RDEPENDS:${PN}:remove = "container-host-config gpgme iptables libdevmapper"
RRECOMMENDS:${PN} = ""
