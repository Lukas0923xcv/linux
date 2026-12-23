# The image of a module: the base with the packages of the module in it.
# scripts/assemble takes out what the base has already and signs the rest.
LICENSE = "CLOSED"
GNEIS_PROFILE = "vm"

require gneis-image.inc

IMAGE_INSTALL += "${@d.getVar('PN').replace('gneis-module-', 'gneis-')}"
