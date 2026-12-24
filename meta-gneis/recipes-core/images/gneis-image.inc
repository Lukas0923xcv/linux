# Shared by all profiles. PACKAGES.md says why each package is here.
LICENSE = "CLOSED"

inherit image

# Each profile has a kernel of its own: "kernel" for vm, "kernel-metal" and so on.
GNEIS_KERNEL = "${@'' if d.getVar('GNEIS_PROFILE') == 'vm' else '-' + d.getVar('GNEIS_PROFILE')}"
KERNELDEPMODDEPEND = "linux-gneis${GNEIS_KERNEL}:do_packagedata"
KERNEL_DEPLOY_DEPEND = "linux-gneis${GNEIS_KERNEL}:do_deploy"

IMAGE_INSTALL = "\
    base-files \
    base-passwd \
    busybox \
    ca-certificates \
    e2fsprogs-e2fsck \
    e2fsprogs-mke2fs \
    gneis-base \
    gnupg-gpgv \
    kernel${GNEIS_KERNEL}-base \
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

# The names of the files leave out the time of the build. With it, the CVE check of a release
# does not find the SBOM that an earlier build of the same image made.
IMAGE_NAME = "${IMAGE_BASENAME}${IMAGE_MACHINE_SUFFIX}${IMAGE_NAME_SUFFIX}"
IMAGE_LINK_NAME = ""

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
	# The next files could not come with a package, because the account tools of Yocto
	# write to them while the image is made.
	ln -sfn ../run/gneis/shadow ${IMAGE_ROOTFS}${sysconfdir}/shadow
	# The user IDs of containers. podman takes a range of its own for each container
	# out of the first line. docker has one range for all, and wants an account for it.
	printf '%s\n' containers:524288:1878458368 nobody:1878982656:65536 | \
		tee ${IMAGE_ROOTFS}${sysconfdir}/subuid > ${IMAGE_ROOTFS}${sysconfdir}/subgid
	# The list of all kernel modules, in place of the one that depmod made from the
	# modules in this image.
	for index in ${IMAGE_ROOTFS}${nonarch_libdir}/gneis/kernel/*; do
		modules=${IMAGE_ROOTFS}${nonarch_base_libdir}/modules/$(basename $index)
		install -d $modules
		rm -f $modules/modules.*
		mv $index/* $modules
	done
	rm -r ${IMAGE_ROOTFS}${nonarch_libdir}/gneis/kernel
	rm -rf ${IMAGE_ROOTFS}${nonarch_base_libdir}/depmod.d
	# /var is a separate file system. systemd-tmpfiles creates what it needs.
	find ${IMAGE_ROOTFS}${localstatedir} -mindepth 1 -delete

	found=$(find ${IMAGE_ROOTFS} -type f -perm /6000 -printf '%P ')
	[ -z "$found" ] || bbfatal "setuid or setgid files: $found"
	found=$(find ${IMAGE_ROOTFS} ! -type l -perm /022 ! -path ${IMAGE_ROOTFS}/tmp -printf '%P ')
	[ -z "$found" ] || bbfatal "writable by others than root: $found"
}
