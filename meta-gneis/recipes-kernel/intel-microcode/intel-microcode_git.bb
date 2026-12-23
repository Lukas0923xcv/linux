SUMMARY = "Microcode for processors of Intel"
HOMEPAGE = "https://github.com/intel/Intel-Linux-Processor-Microcode-Data-Files"

# The layer that Yocto has for Intel took over the last four releases 40 to 77 days late.
PV = "20261110"
SRCREV = "d71fe4e2f0f70a49ebbac7f2c7e915f181361974"
SRC_URI = "git://github.com/intel/Intel-Linux-Processor-Microcode-Data-Files.git;protocol=https;branch=main"

LICENSE = "Intel-Microcode-License"
NO_GENERIC_LICENSE[Intel-Microcode-License] = "license"
LIC_FILES_CHKSUM = "file://license;md5=d8405101ec6e90c1d84b082b0c40c721"

inherit allarch

# The file in the second directory must not be loaded into a running system. The kernel for
# physical machines has all of them built in and loads its own at the very start.
do_install() {
	install -d ${D}${nonarch_base_libdir}/firmware/intel-ucode
	install -m 0644 intel-ucode/* intel-ucode-with-caveats/* ${D}${nonarch_base_libdir}/firmware/intel-ucode/
}

FILES:${PN} = "${nonarch_base_libdir}/firmware"
