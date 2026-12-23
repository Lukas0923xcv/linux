# The newest release. curl has no long-term branch, and 8.19.0 in Yocto lacks the fixes
# for 35 published holes. The programs for the build keep Yocto's version.
PV:class-target = "8.24.0"
CHECKSUM = "fc2186817a3966cc99567da5d7284bcd5ed0538d654a634f666ebeeeebe4b174"
SRC_URI:class-target = "https://curl.se/download/curl-${PV}.tar.xz;sha256sum=${CHECKSUM}"

# systemd fetches updates and sends the journal over HTTP and HTTPS. It needs nothing else
# of curl, but asks for "file" as well and stops when curl does not know it.
PACKAGECONFIG:class-target = "ipv6 openssl threaded-resolver verbose"
EXTRA_OECONF:append:class-target = " --disable-alt-svc --disable-bindlocal --disable-cookies --disable-doh \
    --disable-form-api --disable-ftp --disable-get-easy-options --disable-headers-api --disable-hsts \
    --disable-http-auth --disable-httpsig --disable-mime --disable-netrc --disable-sha512-256 \
    --disable-unix-sockets"
# Yocto's recipe passes them, and this release no longer knows them.
UNKNOWN_CONFIGURE_OPT_IGNORE:append:class-target = " --disable-smb --without-librtmp"
