# For the recipe gneis-NAME of a module. Its package has everything that is not the
# software itself:
#
#   files/rootfs     files in the layout of the image
#   files/apparmor   AppArmor profiles, if the module has any
#
# In files/rootfs/usr/lib/gneis/modules/NAME the module describes itself. README.md
# lists the files there. This class adds what follows from them: the compiled
# profiles, the version, the packages with the kernel modules and the links that
# start the units.
#
# GNEIS_MODULE_USERS has the accounts of the module as NAME:ID. /etc/passwd belongs to
# the base, so they go into records that nss-systemd reads. The IDs start at 200, and
# no two modules may have the same.

LICENSE ?= "CLOSED"

inherit gneis-apparmor

GNEIS_MODULE = "${@d.getVar('PN').removeprefix('gneis-')}"
GNEIS_MODULE_USERS ?= ""
GNEIS_MODULE_DIR = "${nonarch_libdir}/gneis/modules/${GNEIS_MODULE}"

SRC_URI += "file://rootfs"
S = "${UNPACKDIR}/rootfs"
B = "${WORKDIR}/build"
PACKAGE_ARCH = "${MACHINE_ARCH}"

python () {
    import os
    files = os.path.join(d.getVar('THISDIR'), 'files')
    if os.path.isdir(os.path.join(files, 'apparmor')):
        d.appendVar('SRC_URI', ' file://apparmor')
    path = files + '/rootfs' + d.getVar('GNEIS_MODULE_DIR') + '/kernel-modules'
    bb.parse.mark_dependency(d, path)
    if os.path.exists(path):
        with open(path) as f:
            names = [line.partition('#')[0].strip() for line in f]
        # The same image works on virtual and on physical machines.
        for name in filter(None, names):
            name = name.lower().replace('_', '-')
            d.appendVar('RDEPENDS:' + d.getVar('PN'), f' kernel-module-{name} kernel-metal-module-{name}')
}

do_configure[noexec] = "1"
do_configure[cleandirs] = "${B}"

do_compile() {
	profiles=$(find ${UNPACKDIR}/apparmor -type f 2>/dev/null | LC_ALL=C sort)
	if [ -n "$profiles" ]; then
		cat $profiles > ${B}/profiles
		${GNEIS_APPARMOR_PARSER} --names ${B}/profiles > ${B}/apparmor-profiles
		${GNEIS_APPARMOR_PARSER} --ofile=${B}/apparmor ${B}/profiles
	fi
}

do_install() {
	cp -R --no-dereference --preserve=mode,links ${S}/. ${D}
	about=${D}${GNEIS_MODULE_DIR}
	[ -f $about/about ] || bbfatal "files/rootfs${GNEIS_MODULE_DIR}/about is missing"
	echo "${DISTRO_VERSION}" > $about/version
	if [ -f ${B}/apparmor ]; then
		install -m 0644 ${B}/apparmor ${B}/apparmor-profiles $about
	fi
	for account in ${GNEIS_MODULE_USERS}; do
		name=${account%:*} id=${account#*:} records=${D}${nonarch_libdir}/userdb
		install -d $records
		printf '{"userName":"%s","uid":%s,"gid":%s,"disposition":"system","locked":true,"homeDirectory":"/","shell":"/usr/sbin/nologin"}\n' \
			$name $id $id > $records/$name.user
		printf '{"groupName":"%s","gid":%s,"disposition":"system"}\n' $name $id > $records/$name.group
		ln -s $name.user $records/$id.user
		ln -s $name.group $records/$id.group
	done
	install -d ${D}${nonarch_libdir}/extension-release.d
	printf 'ID=%s\nVERSION_ID=%s\nEXTENSION_RELOAD_MANAGER=1\n' "${DISTRO}" "${DISTRO_VERSION}" \
		> ${D}${nonarch_libdir}/extension-release.d/extension-release.${GNEIS_MODULE}

	# The unit gneis-module@NAME.service prepares the system. All others start after
	# it, and stop when it stops.
	units=${D}${systemd_system_unitdir}
	setup=gneis-module@${GNEIS_MODULE}.service
	install -d $units/multi-user.target.wants
	ln -s ../gneis-module@.service $units/multi-user.target.wants/$setup
	printf '[Unit]\nRequires=%s\nAfter=%s\n' $setup $setup > $about/unit.conf
	for file in $units/*.*; do
		unit=$(basename $file)
		[ -f $file ] || continue
		install -d $units/$unit.d
		ln -s ../../../gneis/modules/${GNEIS_MODULE}/unit.conf $units/$unit.d/00-module.conf
		for target in $(sed -n 's/^WantedBy=//p' $file); do
			install -d $units/$target.wants
			ln -s ../$unit $units/$target.wants/$unit
		done
	done
}

FILES:${PN} = "${prefix}"
