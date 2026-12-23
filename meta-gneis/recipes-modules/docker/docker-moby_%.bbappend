# The newest release. Docker repairs only that one, and the layer is ten versions
# behind it.
PV = "29.10.2"
SRCREV_moby = "d47b4722349508a1cdad9fe684a649feedec33de"
SRCREV_cli = "57d3ebd50e85d419aea23dcbab0d012e0863e930"
SRC_URI = "git://github.com/moby/moby.git;protocol=https;branch=docker-29.x;name=moby;destsuffix=${GO_SRCURI_DESTSUFFIX} \
           git://github.com/docker/cli.git;protocol=https;branch=29.x;name=cli;destsuffix=${BB_GIT_DEFAULT_DESTSUFFIX}/cli"

inherit gneis-go

GNEIS_GO_SET = "github.com/moby/moby/v2/dockerversion.Version=${PV} \
                github.com/moby/moby/v2/dockerversion.GitCommit=${SRCREV_moby} \
                github.com/moby/moby/v2/dockerversion.BuildTime= \
                github.com/docker/cli/cli/version.Version=${PV} \
                github.com/docker/cli/cli/version.GitCommit=${SRCREV_cli} \
                github.com/docker/cli/cli/version.BuildTime="

# systemd has the library that reads the journal, for "docker logs".
DEPENDS = "systemd"
DEPENDS:remove = "lvm2"
PACKAGECONFIG = ""

# The daemon only writes nftables rules and stores its images with overlayfs. The proxy
# for published ports is left out, the kernel does that.
do_compile() {
	gneis_go dockerd ${S}/src/import ./cmd/dockerd \
		grpcnotrace journald no_embedded_containerd nri_no_wasm exclude_disk_quota \
		exclude_graphdriver_btrfs exclude_graphdriver_fuseoverlayfs exclude_graphdriver_zfs
	ln -sf vendor.mod ${S}/cli/go.mod
	ln -sf vendor.sum ${S}/cli/go.sum
	gneis_go docker ${S}/cli ./cmd/docker grpcnotrace
}

# gneis-docker has the units.
do_install() {
	install -D -m 0755 -t ${D}${bindir} ${B}/docker ${B}/dockerd
}

RDEPENDS:${PN} = "containerd ${PN}-cli nftables runc"
RDEPENDS:${PN}-contrib = ""
RRECOMMENDS:${PN} = ""
SYSTEMD_SERVICE:${PN} = ""
USERADD_PACKAGES = ""
USERADD_DEPENDS = "base-passwd"
