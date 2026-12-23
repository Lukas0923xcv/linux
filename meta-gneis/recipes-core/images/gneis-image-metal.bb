SUMMARY = "Gneis for physical machines: SATA, NVMe, network cards, USB keyboards"
GNEIS_PROFILE = "metal"

require gneis-image.inc

# udev loads the driver of each network card. r8169 does not start without realtek,
# but only udev knows that.
IMAGE_INSTALL += "\
    kernel-metal-module-atlantic \
    kernel-metal-module-bnx2x \
    kernel-metal-module-bnxt-en \
    kernel-metal-module-e1000e \
    kernel-metal-module-i40e \
    kernel-metal-module-ice \
    kernel-metal-module-igb \
    kernel-metal-module-igc \
    kernel-metal-module-ixgbe \
    kernel-metal-module-mlx5-core \
    kernel-metal-module-r8169 \
    kernel-metal-module-realtek \
    kernel-metal-module-tg3 \
    linux-firmware \
"
