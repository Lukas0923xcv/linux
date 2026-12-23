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
| gnupg-gpgv | Checks the signature of what the update server offers |
| kernel-base | List of all kernel modules, so that those in a module of Gneis are found |
| kmod | Loads kernel modules when a device or a module of Gneis needs one |
| libapparmor1 | Loads the AppArmor profiles, for systemd |
| libassuan9 | gpgv is linked with it |
| libblkid1 | Tells systemd what is on a partition |
| libc6 | C library |
| libcom-err2 | Error messages of the two e2fsprogs programs |
| libcrypt2 | Checks the password hash at the console login |
| libcrypto3 | Cryptography for systemd, libcurl and disk encryption |
| libcryptsetup12 | Opens the encrypted `/var` and checks signed module images |
| libcurl4 | HTTPS for updates and for sending the journal to a log server |
| libdevmapper | Sets up the encrypted `/var` and verified images in the kernel |
| libe2p2 | Names of file system features, for mke2fs |
| libext2fs2 | The ext4 code that e2fsck and mke2fs share |
| libfdisk1 | Partition table, for systemd-repart |
| libgcrypt20 | Cryptography for gpgv |
| libgpg-error0 | Error messages of libgcrypt, libassuan and gpgv |
| libjansson4 | Rules in JSON for nft, the way podman passes them |
| libjson-c5 | Reads the LUKS2 header, for libcryptsetup |
| libkmod2 | Loads kernel modules, for systemd and udev |
| liblzma5 | Decompresses downloads, for systemd-pull |
| libmnl0 | Talks to the packet filter in the kernel, for libnftnl |
| libmount1 | Mounts file systems, for systemd |
| libnftnl11 | Rule format of the packet filter, for nftables |
| libnpth0 | gpgv is linked with it |
| libnss-systemd2 | Names for the accounts that systemd creates for a single service |
| libseccomp | Limits the system calls of each service |
| libssl3 | TLS, for libcurl and systemd-resolved |
| libsystemd-shared | Common code of the systemd programs |
| libtss2 | Commands to the TPM, for systemd-cryptsetup and systemd-repart |
| libtss2-mu0 | Encodes these commands |
| libtss2-tcti-device0 | Sends them to the TPM device of the kernel |
| libudev1 | Waits for new devices, for libdevmapper |
| libuuid1 | Partition IDs, for libcryptsetup and libfdisk |
| libz1 | Decompresses downloads, for systemd-pull |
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

## Modules

What a module adds to the base system. Kernel modules are packages of their own.

### example

In `gneis-module-example`, a template that the tests install. It is no part of a
release.

| Package | Why it is there |
| --- | --- |
| gneis-example | Units, firewall rule, settings and AppArmor profile of the module |
| kernel-module-veth | Only shows how a module names a kernel module |

### podman

In `gneis-module-podman`.

| Package | Why it is there |
| --- | --- |
| aardvark-dns | Names for the containers in a network of podman |
| catatonit | First process of a container that is started with `--init` |
| conmon | Stays with each container, takes its output and reports when it ends |
| crun | Makes the namespaces and limits of a container and starts it |
| gneis-apparmor-parser | Stands in for `apparmor_parser`. Without a program of that name podman starts containers without a profile |
| gneis-podman | Units, firewall rules, settings and AppArmor profiles of the module |
| kernel-module-bridge | Connects the containers with each other and with the system |
| kernel-module-llc | bridge needs it |
| kernel-module-nf-nat | Changes addresses, for the three below |
| kernel-module-nft-chain-nat | Rules that change addresses |
| kernel-module-nft-masq | Connections of a container leave with the address of the system |
| kernel-module-nft-nat | Passes a published port on to a container |
| kernel-module-stp | bridge needs it |
| kernel-module-veth | The network card of a container |
| libcap | Rights of a container, for crun |
| libgcc1 | aardvark-dns and netavark are linked with it, like every program in Rust |
| libglib-2.0-0 | conmon is built on it |
| libpcre2 | libglib needs it |
| libsystemd0 | conmon and podman write into the journal and read from it with this |
| netavark | Makes the networks of the containers and their firewall rules |
| podman | The command `podman`, and `quadlet`, which makes units from container files |
