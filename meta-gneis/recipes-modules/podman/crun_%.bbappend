# The newest release. The layer has 1.26, which lacks the fixes for several ways out of
# a container, and which starts a container with its own user IDs without its AppArmor
# profile and says nothing.
PV = "1.32"
SRCREV = "c5854df6fcc308c181a2381db570f953935132c3"
SRC_URI = "gitsm://github.com/containers/crun.git;protocol=https;nobranch=1"

PACKAGECONFIG = "caps seccomp systemd"
PACKAGECONFIG[external-yajl] = ""
DEPENDS += "json-c"
# Without the code that loads other runtimes, such as WebAssembly.
EXTRA_OECONF += "--disable-dl --enable-embedded-blake3 --disable-criu"
CRUN_AS_RUNC = ""

# The source does not know its version without the tags of the repository.
do_configure:prepend() {
	echo ${PV} >${S}/.tarball-version
}
