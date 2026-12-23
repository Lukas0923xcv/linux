SUMMARY = "Linux kernel for the installer: starts from a USB stick, has no network card"
KERNEL_PACKAGE_NAME = "kernel-installer"
PROVIDES:remove = "virtual/kernel"

require linux-gneis.inc

SRC_URI += "file://gneis-metal.cfg file://gneis-installer.cfg"
LINUX_VERSION_EXTENSION = "-gneis-installer"
