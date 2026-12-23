# The newest point release. Every Go program carries its own copy of the standard
# library, so a fix in it only arrives when the program is built with it.
PV = "1.26.12"
SRCREV = "2bab7dd73239631ce4e03c3bc847163ac9c931e9"
SRC_URI:remove = "https://golang.org/dl/go${PV}.src.tar.gz;name=main"
SRC_URI:prepend = "git://github.com/golang/go.git;protocol=https;nobranch=1;destsuffix=go "

# From the stable branch of Yocto, which has 1.26.11. The one in Yocto 6.0.5 does not fit.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
