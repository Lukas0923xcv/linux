require systemd-version.inc

FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

SRC_URI += "file://0001-stub-ignore-kernel-options-from-the-host.patch"
