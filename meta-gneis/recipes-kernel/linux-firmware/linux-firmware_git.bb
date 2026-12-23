SUMMARY = "Firmware for the network cards of physical machines, and microcode for processors of AMD"
HOMEPAGE = "https://gitlab.com/kernel-firmware/linux-firmware"

# Yocto's recipe is seven months older, and new microcode closes security holes. This one
# takes only what the kernel for physical machines asks for. scripts/check-image compares
# the list with the drivers in the image.
PV = "20261124"
SRC_URI = "${KERNELORG_MIRROR}/linux/kernel/firmware/linux-firmware-${PV}.tar.xz;unpack=0"
SRC_URI[sha256sum] = "2cabe10253005f55bf4bbc0ebb25c0964d66f7c4121ffa47853ff1e70ea1aa54"

FIRMWARE = " \
    amd-ucode/microcode_amd.bin \
    amd-ucode/microcode_amd_fam15h.bin \
    amd-ucode/microcode_amd_fam16h.bin \
    amd-ucode/microcode_amd_fam17h.bin \
    amd-ucode/microcode_amd_fam19h.bin \
    amd-ucode/microcode_amd_fam1ah.bin \
    bnx2x/bnx2x-e1-7.13.21.0.fw \
    bnx2x/bnx2x-e1h-7.13.21.0.fw \
    bnx2x/bnx2x-e2-7.13.21.0.fw \
    intel/ice/ddp/ice-*.pkg \
    rtl_nic/rtl8105e-1.fw \
    rtl_nic/rtl8106e-1.fw \
    rtl_nic/rtl8106e-2.fw \
    rtl_nic/rtl8107e-2.fw \
    rtl_nic/rtl8125a-3.fw \
    rtl_nic/rtl8125b-2.fw \
    rtl_nic/rtl8125bp-2.fw \
    rtl_nic/rtl8125d-1.fw \
    rtl_nic/rtl8125d-2.fw \
    rtl_nic/rtl8126a-2.fw \
    rtl_nic/rtl8126a-3.fw \
    rtl_nic/rtl8127a-1.fw \
    rtl_nic/rtl8168d-1.fw \
    rtl_nic/rtl8168d-2.fw \
    rtl_nic/rtl8168e-1.fw \
    rtl_nic/rtl8168e-2.fw \
    rtl_nic/rtl8168e-3.fw \
    rtl_nic/rtl8168f-1.fw \
    rtl_nic/rtl8168f-2.fw \
    rtl_nic/rtl8168fp-3.fw \
    rtl_nic/rtl8168g-2.fw \
    rtl_nic/rtl8168g-3.fw \
    rtl_nic/rtl8168h-2.fw \
    rtl_nic/rtl8402-1.fw \
    rtl_nic/rtl8411-1.fw \
    rtl_nic/rtl8411-2.fw \
    tigon/tg3.bin \
    tigon/tg357766.bin \
    tigon/tg3_tso.bin \
    tigon/tg3_tso5.bin \
"

LICENSE = "Firmware-amd-ucode & Firmware-bnx2x & Firmware-ice & Firmware-r8169 & Firmware-tigon"
LICENSE:${PN} = "Firmware-bnx2x & Firmware-ice & Firmware-r8169 & Firmware-tigon"
LICENSE:${PN}-amd-ucode = "Firmware-amd-ucode"
NO_GENERIC_LICENSE[Firmware-amd-ucode] = "LICENSES/LICENSE.amd-ucode"
NO_GENERIC_LICENSE[Firmware-bnx2x] = "LICENSES/LICENCE.bnx2x"
NO_GENERIC_LICENSE[Firmware-ice] = "LICENSES/LICENSE.ice"
NO_GENERIC_LICENSE[Firmware-r8169] = "LICENSES/LICENSE.r8169"
NO_GENERIC_LICENSE[Firmware-tigon] = "LICENSES/LICENCE.tigon"
LIC_FILES_CHKSUM = " \
    file://LICENSES/LICENCE.bnx2x;md5=9494ec1462e461dec5322d1a1f0adf81 \
    file://LICENSES/LICENCE.tigon;md5=49d104a32337f4a4c89478a86ce9ae4f \
    file://LICENSES/LICENSE.amd-ucode;md5=450f217aadc787514165e9568652d700 \
    file://LICENSES/LICENSE.ice;md5=742ab4850f2670792940e6d15c974b2f \
    file://LICENSES/LICENSE.r8169;md5=a9909160e6bd81b8770711918b418ef2 \
"

inherit allarch

# The whole collection would take 2 GB.
unpack_firmware() {
	tar -xJf ${UNPACKDIR}/${BP}.tar.xz -C ${UNPACKDIR} --wildcards '${BP}/LICENSES/LICEN?E.*' \
		$(for file in ${FIRMWARE}; do echo ${BP}/$file; done)
	rm ${UNPACKDIR}/${BP}.tar.xz
}
do_unpack[postfuncs] =+ "unpack_firmware"

do_install() {
	for file in ${FIRMWARE}; do
		install -D -m 0644 $file ${D}${nonarch_base_libdir}/firmware/$file
	done
	# The driver asks for it without the version.
	cd ${D}${nonarch_base_libdir}/firmware/intel/ice/ddp
	ln -s ice-*.pkg ice.pkg
}

# The microcode is compiled into the kernel, so no image needs its package.
PACKAGES = "${PN}-amd-ucode ${PN}"
FILES:${PN}-amd-ucode = "${nonarch_base_libdir}/firmware/amd-ucode"
FILES:${PN} = "${nonarch_base_libdir}/firmware"
