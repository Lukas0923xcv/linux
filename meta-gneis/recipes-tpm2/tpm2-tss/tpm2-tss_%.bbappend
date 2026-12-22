# Only the way to the TPM device of the kernel.
EXTRA_OECONF += "--disable-fapi --disable-policy --disable-tcti-cmd --disable-tcti-libtpms \
                 --disable-tcti-mssim --disable-tcti-pcap --disable-tcti-spi-helper \
                 --disable-tcti-spi-ltt2go --disable-tcti-swtpm --disable-weakcrypto \
                 --with-maxloglevel=error"

# The account tss is for a service that is not here. The class needs some name, and
# this one exists in every image.
USERADD_PARAM:${PN} = ""
GROUPADD_PARAM:${PN} = "--system nogroup"
