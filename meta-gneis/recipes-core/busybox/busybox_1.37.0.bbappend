FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

SRC_URI += "file://gneis.cfg"

# No applet in gneis.cfg needs setuid, so there is a single binary.
BUSYBOX_SPLIT_SUID = "0"

# journald logs, so BusyBox has no syslogd and no unit for it.
SYSTEMD_PACKAGES = ""

# The recipe starts from a full default config and lets fragments change it.
# Here gneis.cfg is the complete list: whatever it does not name is off.
do_configure() {
	export KCONFIG_NOTIMESTAMP=1
	unset CFLAGS CPPFLAGS CXXFLAGS LDFLAGS

	oe_runmake allnoconfig
	merge_config.sh -m -O ${B} ${B}/.config ${UNPACKDIR}/gneis.cfg
	echo 'CONFIG_EXTRA_CFLAGS="${CFLAGS} ${HOST_CC_ARCH}"' > ${WORKDIR}/build.cfg
	merge_config.sh -m -O ${B} ${B}/.config ${WORKDIR}/build.cfg
	yes '' | oe_runmake oldconfig

	# Options that only become visible now get their default. Switch those off.
	sed -n 's/^\(CONFIG_[A-Za-z0-9_]*\)=y$/\1/p' ${B}/.config | while read -r option; do
		grep -q "^$option=y" ${UNPACKDIR}/gneis.cfg || echo "# $option is not set"
	done > ${WORKDIR}/off.cfg
	merge_config.sh -m -O ${B} ${B}/.config ${WORKDIR}/off.cfg
	yes '' | oe_runmake oldconfig

	while read -r line; do
		case $line in
			CONFIG_*|"# CONFIG_"*) grep -qxF -- "$line" ${B}/.config || bbfatal "not in the final config: $line" ;;
		esac
	done < ${UNPACKDIR}/gneis.cfg

	cp .config .config.orig
	cp include/autoconf.h include/autoconf.h.orig
}

do_install:append() {
	# Scripts for services that are not built.
	rm -rf ${D}${sysconfdir}/init.d
}
