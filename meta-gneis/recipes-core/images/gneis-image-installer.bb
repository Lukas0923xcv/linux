SUMMARY = "The system on the USB stick that installs Gneis on a physical machine"
GNEIS_PROFILE = "installer"

require gneis-image.inc

# It has no network and keeps nothing, so most of the base is missing.
IMAGE_INSTALL = "\
    base-files \
    base-passwd \
    busybox \
    dosfstools \
    gneis-base \
    gneis-installer \
    kernel-installer-base \
    os-release \
    systemd \
    systemd-extra-utils \
"
