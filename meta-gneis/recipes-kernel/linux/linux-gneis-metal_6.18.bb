SUMMARY = "Linux kernel for physical machines: SATA, NVMe, network cards, microcode"
KERNEL_PACKAGE_NAME = "kernel-metal"
PROVIDES:remove = "virtual/kernel"

require linux-gneis.inc

SRC_URI += "file://gneis-metal.cfg file://gneis-network-cards.cfg file://gneis-modules.cfg"
LINUX_VERSION_EXTENSION = "-gneis-metal"

# The processor gets its microcode before anything else runs. There is no initrd that
# could hold it, so it is compiled in. Each processor takes the one file that fits.
DEPENDS += "intel-microcode linux-firmware"
do_configure:append() {
	# The configuration must not have a path of this build in it, so there is a link.
	ln -sfn ${STAGING_DIR_HOST}${nonarch_base_libdir}/firmware ${S}/gneis-firmware
	files=$(cd ${S}/gneis-firmware && find intel-ucode amd-ucode -type f | LC_ALL=C sort | tr '\n' ' ')
	printf 'CONFIG_EXTRA_FIRMWARE="%s"\nCONFIG_EXTRA_FIRMWARE_DIR="gneis-firmware"\n' "${files% }" >> ${B}/.config
	oe_runmake -C ${S} O=${B} olddefconfig
	grep -q '^CONFIG_EXTRA_FIRMWARE=".*intel-ucode/.*amd-ucode/\|^CONFIG_EXTRA_FIRMWARE=".*amd-ucode/.*intel-ucode/' ${B}/.config ||
		bbfatal "the microcode is not in the kernel configuration"
}
