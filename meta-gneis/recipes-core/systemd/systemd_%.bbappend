require systemd-version.inc

FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

SRC_URI += "file://0002-mount-setup-start-no-programs-from-run-and-dev-shm.patch \
            file://unused-files"

# No D-Bus, no logind, no polkit: one admin, who is root, talks to systemd over
# its private socket. What is not listed here is not compiled.
PACKAGECONFIG = "apparmor cryptsetup efi importd journal-upload kmod link-udev-shared networkd \
                 no-dns-fallback no-ntp-fallback nss openssl pni-names randomseed repart \
                 resolved seccomp serial-getty-generator set-time-epoch sysext timesyncd \
                 tpm2 xz zlib zstd"
# meta-tpm turns this on for the command cryptsetup, which is not in the image.
PACKAGECONFIG:remove = "cryptsetup-plugins"
# importd only brings systemd-pull here, which does not use GLib.
PACKAGECONFIG[importd] = "-Dimportd=enabled,-Dimportd=disabled"
# The package tpm2-tss only has an account and rules for a service that is not here.
PACKAGECONFIG[tpm2] = "-Dtpm2=enabled,-Dtpm2=disabled,tpm2-tss,libtss2 libtss2-mu libtss2-tcti-device"

EXTRA_OEMESON += "-Dsysupdate=enabled -Dsysupdated=disabled \
                  -Ddefault-mdns=no -Ddefault-llmnr=no \
                  -Dhwdb=false -Dstoragetm=false -Dvmspawn=disabled -Dnspawn=disabled \
                  -Denvironment-d=false -Dkernel-install=false -Dipe=false -Dukify=disabled \
                  -Dlibarchive=disabled -Dgnutls=disabled -Dgcrypt=disabled \
                  -Dpwquality=disabled -Dpasswdqc=disabled \
                  -Ddefault-compression=zstd \
                  -Dsbat-distro=gneis -Dsbat-distro-summary=Gneis \
                  -Dsbat-distro-url=https://github.com/Lukas0923xcv/linux"

RESOLV_CONF = "stub-resolv"
# system.conf.d/gneis.conf has the watchdog settings.
WATCHDOG_TIMEOUT = ""

# gneis-log.service takes its place, with a sandbox and endless retries.
SYSTEMD_SERVICE:${PN}-journal-upload = ""

# BusyBox provides getty. There is no swap, no serial getty config to generate
# and no writable directory on the root file system to bind.
RDEPENDS:${PN}:remove = "util-linux-agetty util-linux-fsck util-linux-swaponoff util-linux-mkswap \
                         systemd-serialgetty volatile-binds"
RDEPENDS:udev:remove = "iproute2-devlink"
# systemd loads these libraries at run time, so the linker does not know them.
RDEPENDS:${PN} += "apparmor libkmod libseccomp libzstd util-linux-libblkid util-linux-libmount"

# Not in the image, but they would still be built, with GLib, Python and QEMU.
DEPENDS:remove = "shared-mime-info"
PACKAGE_WRITE_DEPS:remove = "qemuwrapper-cross shared-mime-info-native"
RRECOMMENDS:${PN} = ""
RDEPENDS:${PN}-ukify = ""

do_install:append() {
	while read -r pattern; do
		case $pattern in ''|\#*) continue ;; esac
		found=
		for file in ${D}/$pattern; do
			if [ -e "$file" ] || [ -L "$file" ]; then
				rm -r "$file"
				found=yes
			fi
		done
		[ -n "$found" ] || bbfatal "unused-files: nothing matches $pattern"
	done < ${UNPACKDIR}/unused-files
}
