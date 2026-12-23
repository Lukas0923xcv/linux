SUMMARY = "Kubernetes as one program, and the plugins that connect its pods"
HOMEPAGE = "https://k3s.io"
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://src/${GO_IMPORT}/LICENSE;md5=2ee41112a44fe7014dce33e26468ba93"

# The recipe of meta-virtualization is for 1.35, which gets its last fixes in
# February 2027, and unpacks its programs into /var, where nothing may run here.
RELEASE = "v1.37.4+k3s1"
PV = "${@d.getVar('RELEASE')[1:].partition('+')[0]}"
CVE_PRODUCT = "k3s kubernetes:kubernetes"
# The databases have no version for the old ones, and only a text for the last.
CVE_STATUS[CVE-2016-1905] = "fixed-version: fixed in Kubernetes 1.2.0"
CVE_STATUS[CVE-2016-1906] = "cpe-incorrect: only in OpenShift"
CVE_STATUS[CVE-2016-7075] = "fixed-version: fixed in Kubernetes 1.2.7, 1.3.9 and 1.4.2"
CVE_STATUS[CVE-2025-4563] = "fixed-version: only in Kubernetes 1.32.0 to 1.32.5, 1.33.0 and 1.33.1"

GO_IMPORT = "github.com/k3s-io/k3s"
GO_INSTALL = "${GO_IMPORT}/cmd/server"

inherit deploy go-mod go-mod-update-modules gneis-go

# The libraries, each with its checksum, and their licenses. scripts/update-pins writes
# both lists.
require k3s-go-mods.inc
require k3s-licenses.inc

# One patch is for the containerd that docker uses, too.
FILESEXTRAPATHS:prepend := "${THISDIR}/../docker/files:"
# The plugins are those that scripts/version.sh in this release of k3s names.
SRCREV_FORMAT = "k3s"
SRCREV_k3s = "7543011913203918f19d4049d8cc58ab42d67605"
SRCREV_plugins = "413c9c219e9021d7bd8ab64a696655ab45382382"
SRCREV_flannel = "0940aaf4a0edda6c9bcd9bc34b3466a0d579ddda"
SRC_URI += "git://github.com/k3s-io/k3s.git;protocol=https;branch=release-1.37;name=k3s;destsuffix=${GO_SRCURI_DESTSUFFIX} \
            git://github.com/rancher/plugins.git;protocol=https;nobranch=1;name=plugins;destsuffix=${BB_GIT_DEFAULT_DESTSUFFIX}/plugins \
            git://github.com/flannel-io/cni-plugin.git;protocol=https;nobranch=1;name=flannel;destsuffix=${BB_GIT_DEFAULT_DESTSUFFIX}/flannel \
            https://github.com/k3s-io/k3s/releases/download/${@d.getVar('RELEASE').replace('+', '%2B')}/k3s-airgap-images-amd64.tar.zst;name=images;downloadfilename=${IMAGES};unpack=0 \
            file://nftables.patch;patchdir=src/${GO_IMPORT} \
            file://containerd-user-namespaces.patch;apply=no \
            file://containerd-pod-apparmor.patch;apply=no"
# The container images of this release. The build only takes their checksums from it, and
# the test takes the images.
IMAGES = "k3s-images-${RELEASE}.tar.zst"
SRC_URI[images.sha256sum] = "9bd1081c012605c23abab108706f6b6e6a21901018c7525ae189893dbfe7dc08"

DEPENDS = "libseccomp"

GNEIS_GO_SET = "github.com/k3s-io/k3s/pkg/version.Version=${RELEASE} \
                github.com/k3s-io/k3s/pkg/version.GitCommit=${@d.getVar('SRCREV_k3s')[:8]} \
                k8s.io/client-go/pkg/version.gitVersion=${RELEASE} \
                k8s.io/client-go/pkg/version.gitCommit=${SRCREV_k3s} \
                k8s.io/client-go/pkg/version.gitTreeState=clean \
                k8s.io/component-base/version.gitVersion=${RELEASE} \
                k8s.io/component-base/version.gitCommit=${SRCREV_k3s} \
                k8s.io/component-base/version.gitTreeState=clean"

# Tags and settings of SQLite as in its own scripts/build
export GOFLAGS = "-buildvcs=false -modcacherw -tags=${@','.join(d.getVar('GNEIS_GO_TAGS').split())}"
GNEIS_GO_TAGS = "apparmor ctrd netcgo osusergo providerless seccomp urfave_cli_no_docs \
                 sqlite_column_metadata sqlite_dbstat sqlite_math_functions sqlite_preupdate_hook \
                 sqlite_stat4 sqlite_unlock_notify sqlite_vtable"
CGO_CFLAGS:append = " \
    -DSQLITE_DEFAULT_MEMSTATUS=0 -DSQLITE_DISABLE_INTRINSIC -DSQLITE_ENABLE_COLUMN_METADATA \
    -DSQLITE_ENABLE_DBPAGE_VTAB -DSQLITE_ENABLE_DBSTAT_VTAB -DSQLITE_ENABLE_MATH_FUNCTIONS \
    -DSQLITE_ENABLE_MEMORY_MANAGEMENT -DSQLITE_ENABLE_OFFSET_SQL_FUNC -DSQLITE_ENABLE_PREUPDATE_HOOK \
    -DSQLITE_ENABLE_RBU -DSQLITE_ENABLE_RTREE -DSQLITE_ENABLE_SESSION -DSQLITE_ENABLE_SNAPSHOT \
    -DSQLITE_ENABLE_STAT4 -DSQLITE_ENABLE_UNLOCK_NOTIFY -DSQLITE_LIKE_DOESNT_MATCH_BLOBS \
    -DSQLITE_THREADSAFE=1 -DSQLITE_WITHOUT_ZONEMALLOC"

# What k3s starts by itself in the cluster: DNS, storage on this machine, and the use of
# memory and CPU. Traefik is left out, it would answer on ports 80 and 443.
MANIFESTS = "ccm.yaml coredns.yaml local-storage.yaml metrics-server rolebindings.yaml"

# The collection of plugins has an old copy of the one for flannel. k3s replaces it in the
# same way.
do_configure:append() {
	for file in ${MANIFESTS}; do
		cp -r ${S}/src/${GO_IMPORT}/manifests/$file ${S}/src/${GO_IMPORT}/pkg/deploy/embed/
	done
	for file in flannel.go flannel_linux.go; do
		sed 's/^package main$/package flannel/; s/^func main()/func Main()/' ${S}/flannel/$file > ${S}/plugins/plugins/meta/flannel/$file
	done
}

# A tag can lead to another image tomorrow, a checksum cannot. So each image gets the one
# that it has in the archive.
python do_pin_images() {
    import glob, json, re, subprocess
    index = subprocess.check_output(d.expand('zstd -dc ${UNPACKDIR}/${IMAGES} | tar -xO index.json'), shell=True)
    digests = {image['annotations']['io.containerd.image.name'].removeprefix('docker.io/'): image['digest']
               for image in json.loads(index)['manifests']}
    source = d.expand('${S}/src/${GO_IMPORT}/pkg')
    for path in [f'{source}/cli/cmds/agent.go', *glob.glob(f'{source}/deploy/embed/**/*.yaml', recursive=True)]:
        with open(path) as f:
            text = f.read()
        text = re.sub(r'\b(rancher/[\w-]+:[\w.-]+)"', lambda match: f'{match[1]}@{digests[match[1]]}"', text)
        for line in re.findall(r'^.*(?:image: |"rancher/mirrored-pause).*$', text, re.M):
            if '@sha256:' not in line:
                bb.fatal(f'{path} names an image without a checksum: {line}')
        with open(path, 'w') as f:
            f.write(text)
}
addtask pin_images after do_configure before do_compile

do_compile() {
	cd ${S}/src/${GO_IMPORT}
	# These change a library, and Go has to unpack that first.
	library=$(${GO} list -f '{{.Module.Dir}}' github.com/containerd/containerd/v2/pkg/sys)
	for name in containerd-user-namespaces containerd-pod-apparmor; do
		patch --dry-run --reverse --force -p1 -d $library < ${UNPACKDIR}/$name.patch ||
			patch -p1 -d $library < ${UNPACKDIR}/$name.patch
	done
	${GO} build ${GOBUILDFLAGS} -o ${B}/k3s ./cmd/server
	gneis_go cni ${S}/plugins .
}

# k3s finds its plugins, and itself under the name containerd, in its PATH.
do_install() {
	install -D -m 0755 ${B}/k3s ${D}${bindir}/k3s
	install -D -m 0755 ${B}/cni ${D}${libexecdir}/k3s/cni
	ln -s k3s ${D}${bindir}/kubectl
	ln -s ../../bin/k3s ${D}${libexecdir}/k3s/containerd
	for plugin in bridge flannel host-local loopback portmap; do
		ln -s cni ${D}${libexecdir}/k3s/$plugin
	done
}

RDEPENDS:${PN} = "containerd-shim nftables"

do_deploy() {
	install -m 0644 ${UNPACKDIR}/${IMAGES} ${DEPLOYDIR}/k3s-images.tar.zst
}
addtask deploy after do_unpack

# "bitbake -c update_modules k3s" asks Go for the lists. A build cannot change this
# repository, so they go into the directory with the other results.
python do_update_modules:prepend() {
    import oe.license_finder, tempfile
    # Otherwise it would read all licenses that Yocto knows again for each of 2500 packages.
    known = oe.license_finder._crunch_known_licenses(d)
    oe.license_finder._crunch_known_licenses = lambda d: known
    tempfile.tempdir = d.getVar('WORKDIR')
    os.environ.update(bb.fetch2.get_fetcher_environment(d), GOPROXY='https://proxy.golang.org', GOTOOLCHAIN='local')
    # The program "go" in PATH only builds the compiler and is older.
    os.environ['PATH'] = d.expand('${STAGING_LIBDIR_NATIVE}/${TARGET_SYS}/go/bin:') + os.environ['PATH']
    d.setVar('THISDIR', d.expand('${DEPLOY_DIR}/go-modules'))
    bb.utils.mkdirhier(d.getVar('THISDIR'))
}
