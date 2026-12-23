SUMMARY = "Linux kernel for virtual machines: virtio drivers, no firmware"

require linux-gneis.inc

SRC_URI += "file://gneis-vm.cfg file://gneis-modules.cfg"
