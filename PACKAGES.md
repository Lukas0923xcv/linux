# Packages

Every package that ends up in an image, with the reason. The build stops when
this list and an image differ. Names are those of the packages in Yocto, so a
library carries its version.

BusyBox stands in for coreutils, a shell, getty, login and the small network
tools. There is no package manager, no Python or Perl and no D-Bus daemon.

## Base system

In `gneis-image-vm`.

| Package | Why it is there |
| --- | --- |
| base-files | Directories, `/etc/profile`, `/etc/hosts` and the mount points |
| busybox | Shell, login and the usual small programs in one binary |
| ca-certificates | Public certificate authorities, to check the servers for logs, updates and modules |
| e2fsprogs-e2fsck | Checks and repairs the file system of `/var` before it is mounted |
| e2fsprogs-mke2fs | Makes the file system of `/var` at the first start |
| glibc-binary-localedata-c | The C.UTF-8 locale, so that umlauts work on the console and over SSH |
| gneis-base | The command `gneis`, settings, firewall and units of this system |
| kmod | Loads kernel modules when a device or a module of Gneis needs one |
| libapparmor1 | Loads the AppArmor profiles, for systemd |
| libblkid1 | Tells systemd what is on a partition |
| libc6 | C library |
| libcom-err2 | Error messages of the two e2fsprogs programs |
| libcrypt2 | Checks the password hash at the console login |
| libcrypto3 | Cryptography for OpenSSH, systemd and disk encryption |
| libcryptsetup12 | Opens the encrypted `/var` and checks signed module images |
| libcurl4 | HTTPS for updates and for sending the journal to a log server |
| libdevmapper | Sets up the encrypted `/var` and verified images in the kernel |
| libe2p2 | Names of file system features, for mke2fs |
| libext2fs2 | The ext4 code that e2fsck and mke2fs share |
| libfdisk1 | Partition table, for systemd-repart |
| libjson-c5 | Reads the LUKS2 header, for libcryptsetup |
| libkmod2 | Loads kernel modules, for systemd and udev |
| liblzma5 | Decompresses downloads, for systemd-pull |
| libmnl0 | Talks to the packet filter in the kernel, for libnftnl |
| libmount1 | Mounts file systems, for systemd |
| libnftnl11 | Rule format of the packet filter, for nftables |
| libnss-systemd2 | Names for the accounts that systemd creates for a single service |
| libseccomp | Limits the system calls of each service |
| libssl3 | TLS, for libcurl |
| libsystemd-shared | Common code of the systemd programs |
| libtss2 | Commands to the TPM, for systemd-cryptsetup and systemd-repart |
| libtss2-mu0 | Encodes these commands |
| libtss2-tcti-device0 | Sends them to the TPM device of the kernel |
| libudev1 | Waits for new devices, for libdevmapper |
| libuuid1 | Partition IDs, for libcryptsetup and libfdisk |
| libz1 | Decompresses downloads, for libcurl and systemd-pull |
| libzstd1 | Compresses the journal |
| locale-base-c | Belongs to glibc-binary-localedata-c |
| nftables | Loads the firewall |
| openssh-keygen | Makes the host key on the first start of SSH |
| openssh-sshd | SSH server, off until `gneis ssh enable` |
| os-release | Name and version of the system |
| systemd | Starts and supervises everything, keeps the journal |
| systemd-container | systemd-pull, which fetches updates, and systemd-sysext, which adds modules |
| systemd-crypt | Unlocks the encrypted `/var` |
| systemd-extra-utils | systemd-repart, which creates and grows partitions |
| systemd-journal-upload | Sends the journal to a log server, off without one |
| systemd-networkd | Network addresses and routes |
| systemd-udev-rules | Names and permissions of devices |
| tzdata | Local time |
| udev | Recognises devices |
| util-linux-mount | `mount`, which systemd calls for every file system |
| util-linux-umount | `umount`, for the same reason |
