# The newest stable release. Its makers have ended the series 1.28 of the recipe. The two
# patches are for a build that cannot run programs for the target.
PV = "1.30.9"
CHECKSUM = "ac9d2bdee6da1f98e12eedf25775048dab2ca2253a4979f54f0402eaaf414039"
unset SRC_URI
SRC_URI = "https://github.com/nginx/nginx/releases/download/release-${PV}/nginx-${PV}.tar.gz;sha256sum=${CHECKSUM} \
           file://nginx-cross.patch \
           file://0001-Allow-the-overriding-of-the-endianness-via-the-confi.patch"
LIC_FILES_CHKSUM = "file://LICENSE;md5=79da1c70d587d3a199af9255ad393f99"

# Only the program and its list of file types. The configuration, the unit and the
# account come from gneis-nginx.
PACKAGECONFIG = "http2 ssl"
USERADD_PACKAGES = ""
USERADD_DEPENDS = "base-passwd"
SYSTEMD_SERVICE:${PN} = ""

do_install() {
	install -D -m 0755 ${B}/objs/nginx ${D}${sbindir}/nginx
	install -D -m 0644 ${S}/conf/mime.types ${D}${datadir}/nginx/mime.types
}

# The records of some holes call every later version affected. The change log names the
# version with the fix.
python read_change_log() {
    import re
    version = None
    with open(d.expand('${S}/CHANGES')) as f:
        for line in f:
            if line.startswith('Changes with nginx '):
                version = line.split()[3]
            for hole in re.findall(r'CVE-\d+-\d+', line):
                if not d.getVarFlag('CVE_STATUS', hole):
                    d.setVarFlag('CVE_STATUS', hole, f'fixed-version: fixed in nginx {version}')
}
do_create_recipe_spdx[prefuncs] += "read_change_log"
do_create_recipe_spdx[depends] += "${PN}:do_unpack"
