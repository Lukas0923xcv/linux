# Shared by both profiles. PACKAGES.md says why each package is here.
LICENSE = "CLOSED"

inherit image

IMAGE_INSTALL = "\
    base-files \
    base-passwd \
    busybox \
    ca-certificates \
    e2fsprogs-e2fsck \
    e2fsprogs-mke2fs \
    gneis-base \
    libnss-systemd \
    nftables \
    openssh-keygen \
    openssh-sshd \
    os-release \
    systemd \
    systemd-container \
    systemd-crypt \
    systemd-extra-utils \
    systemd-journal-upload \
    systemd-networkd \
    tzdata \
"
IMAGE_LINGUAS = "c"
IMAGE_LOCALES_ARCHIVE = "0"

# scripts/assemble makes the file system, the boot image and the disk from it,
# together with the boot loader.
IMAGE_FSTYPES = "tar"
do_build[depends] += "systemd-boot:do_deploy"

# Fails the build if a package has something left to do at the first boot.
IMAGE_FEATURES = "read-only-rootfs"
# What the feature does besides that is for images with a writable copy of /etc.
read_only_rootfs_hook() {
	:
}
# Comes in with other packages and is only of use while the image is made.
ROOTFS_RO_UNNEEDED:append = " libattr1 shadow-base shadow-securetty util-linux-flock util-linux-sulogin"

IMAGE_PREPROCESS_COMMAND += "gneis_finish_rootfs"
gneis_finish_rootfs() {
	echo "VARIANT_ID=${GNEIS_PROFILE}" >> ${IMAGE_ROOTFS}${nonarch_libdir}/os-release
	rm -f ${IMAGE_ROOTFS}${sysconfdir}/timestamp ${IMAGE_ROOTFS}${sysconfdir}/version
	# Comes with a package, and nothing in the image reads it.
	rm -r ${IMAGE_ROOTFS}${sysconfdir}/busybox.links ${IMAGE_ROOTFS}${sysconfdir}/default \
		${IMAGE_ROOTFS}${bindir}/scmp_sys_resolver
	# /var is a separate file system. systemd-tmpfiles creates what it needs.
	find ${IMAGE_ROOTFS}${localstatedir} -mindepth 1 -delete

	found=$(find ${IMAGE_ROOTFS} -type f -perm /6000 -printf '%P ')
	[ -z "$found" ] || bbfatal "setuid or setgid files: $found"
	found=$(find ${IMAGE_ROOTFS} ! -type l -perm /022 ! -path ${IMAGE_ROOTFS}/tmp -printf '%P ')
	[ -z "$found" ] || bbfatal "writable by others than root: $found"
}
