# The newest release of the series that docker tests with.
PV = "1.5.4"
SRCREV = "396869f8ff34a6f357d6fd0b43494825620c726d"
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI = "git://github.com/opencontainers/runc.git;protocol=https;branch=release-1.5;destsuffix=${GO_SRCURI_DESTSUFFIX} \
           file://runc-user-namespaces.patch;patchdir=src/import \
           file://runc-keep-mount-flags.patch;patchdir=src/import"

inherit gneis-go

GNEIS_GO_SET = "main.gitCommit=${SRCREV}"
PACKAGECONFIG = "seccomp"

# Without libpathrs, a library in Rust. runc then opens paths with its own code.
do_compile() {
	gneis_go runc ${S}/src/import . seccomp urfave_cli_no_docs
}

do_install() {
	install -D -m 0755 ${B}/runc ${D}${bindir}/runc
}
RDEPENDS:${PN}-check = ""
