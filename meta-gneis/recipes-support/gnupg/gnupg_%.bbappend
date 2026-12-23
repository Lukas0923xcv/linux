# Only gpgv goes into the image, for the signature of downloads.
PACKAGECONFIG = ""
EXTRA_OECONF += "--disable-bzip2 --disable-dirmngr --disable-gpgsm --disable-gpgtar --disable-keyboxd \
                 --disable-nls --disable-scdaemon --disable-tpm2d --disable-wks-tools"

PACKAGES =+ "${PN}-gpgv"
FILES:${PN}-gpgv = "${bindir}/gpgv"
