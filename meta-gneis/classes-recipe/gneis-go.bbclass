# For programs in Go whose own Makefile drops the flags of Yocto. "gneis_go" builds
# them without it: position independent, read-only after the start, and without paths
# of the build in them. Their sources bring all the libraries they need.

GO_LINKMODE = "-linkmode=external"
GO_RPATH = ""
GO_EXTRA_LDFLAGS = "-w ${GNEIS_GO_VARIABLES}"
export GOPROXY = "off"

# Values that a program shows as its version: NAME=VALUE with the full package name
GNEIS_GO_SET ?= ""
GNEIS_GO_VARIABLES = "${@' '.join('-X ' + value for value in d.getVar('GNEIS_GO_SET').split())}"

# gneis_go PROGRAM DIRECTORY PACKAGE TAG...
gneis_go() {
	program=$1 directory=$2 package=$3
	shift 3
	cd $directory
	${GO} build ${GOBUILDFLAGS} -mod=vendor -tags "$*" -o ${B}/$program $package
}
