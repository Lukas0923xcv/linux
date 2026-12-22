# Only the way to the TPM device of the kernel.
EXTRA_OECONF += "--disable-fapi --disable-policy --disable-tcti-cmd --disable-tcti-libtpms \
                 --disable-tcti-mssim --disable-tcti-pcap --disable-tcti-spi-helper \
                 --disable-tcti-spi-ltt2go --disable-tcti-swtpm --disable-weakcrypto \
                 --with-maxloglevel=error"
