FILESEXTRAPATHS:prepend := "${GNEIS_FILES}:"

# Every account in the image is in these two files, with a fixed ID. The distro
# config uses them for useradd-staticids too.
SRC_URI += "file://gneis-passwd file://gneis-group"

do_install:append() {
	install -m 0644 ${UNPACKDIR}/gneis-passwd ${D}${datadir}/base-passwd/passwd.master
	install -m 0644 ${UNPACKDIR}/gneis-group ${D}${datadir}/base-passwd/group.master
}
