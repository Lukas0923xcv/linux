# The root file system is compressed with zstd. Upstream's configure script would
# only use it if it happened to find the library.
PACKAGECONFIG[zstd] = "--with-libzstd,--without-libzstd,zstd"
PACKAGECONFIG:append:class-native = " zstd"
