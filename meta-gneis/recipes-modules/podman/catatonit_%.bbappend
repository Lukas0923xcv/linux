# podman puts this program into containers that have no C library of their own.
EXTRA_OEMAKE += "catatonit_LDFLAGS=-static-pie"
