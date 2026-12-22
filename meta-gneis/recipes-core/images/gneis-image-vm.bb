SUMMARY = "Probe image used to list the sources"
LICENSE = "MIT"
inherit core-image
IMAGE_INSTALL = "packagegroup-core-boot openssh-sshd openssh-keygen nftables cryptsetup kbd curl gnupg-gpg e2fsprogs-e2fsck e2fsprogs-mke2fs"
IMAGE_FSTYPES = "erofs"
WKS_FILE = "efi-uki-bootdisk.wks.in"
