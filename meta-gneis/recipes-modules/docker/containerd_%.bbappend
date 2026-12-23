# The series with long support. The layer's 2.2 has had no fixes since 06.11.2026.
PV = "2.3.9"
SRCREV = "8a49e16a35e363c2e9887bbaa8a6f8916e4923ef"
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI = "git://github.com/containerd/containerd.git;protocol=https;branch=release/2.3;destsuffix=git/src/github.com/containerd/containerd/v2 \
           file://cni-containerd-net.conflist \
           file://containerd-user-namespaces.patch"

inherit gneis-go

GNEIS_GO_SET = "github.com/containerd/containerd/v2/version.Version=v${PV} \
                github.com/containerd/containerd/v2/version.Revision=${SRCREV}"

# docker starts it. k3s has its own, so the plugins for Kubernetes are left out. Only the
# program that looks after a container is the same for both.
do_compile() {
	tags="no_btrfs no_cri no_devmapper no_tracing no_zfs nri_no_wasm urfave_cli_no_docs"
	gneis_go containerd ${S} ./cmd/containerd $tags
	gneis_go containerd-shim-runc-v2 ${S} ./cmd/containerd-shim-runc-v2 $tags no_grpc
}

do_install() {
	install -D -m 0755 -t ${D}${bindir} ${B}/containerd ${B}/containerd-shim-runc-v2
}

DEPENDS:remove = "cni"
PACKAGE_BEFORE_PN = "${PN}-shim"
FILES:${PN}-shim = "${bindir}/containerd-shim-runc-v2"
RDEPENDS:${PN}-shim = "runc"
RDEPENDS:${PN} = "${PN}-shim"
RDEPENDS:${PN}-cni = ""
SYSTEMD_SERVICE:${PN} = ""
