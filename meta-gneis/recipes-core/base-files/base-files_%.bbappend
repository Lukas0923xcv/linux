FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# The root file system is read-only. It has mount points and links to the few
# files that change, which are on /run and /var.
do_install() {
	install -d -m 0555 ${D}/proc ${D}/sys
	install -d -m 1777 ${D}/tmp
	install -d -m 0755 ${D}/dev ${D}/efi ${D}/run ${D}${localstatedir} ${D}${sysconfdir}
	ln -s var/roothome ${D}/root
	ln -s ../proc/self/mounts ${D}${sysconfdir}/mtab
	for file in fstab hosts nsswitch.conf profile shells; do
		install -m 0644 ${S}/$file ${D}${sysconfdir}/$file
	done
	echo gneis > ${D}${sysconfdir}/hostname
}
