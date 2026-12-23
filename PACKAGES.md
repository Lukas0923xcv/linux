# Packages

Every package that ends up in an image, with the reason. The build stops when
this list and an image differ. Names are those of the packages in Yocto, so a
library carries its version.

BusyBox stands in for coreutils, a shell, getty, login and the small network
tools. There is no package manager, no Python or Perl and no D-Bus daemon.

## Base system

### Everywhere

In `gneis-image-vm` for virtual machines, `gneis-image-metal` for physical machines and
`gneis-image-installer`, the system on the USB stick.

| Package | Why it is there |
| --- | --- |
| base-files | Directories, `/etc/profile`, `/etc/hosts` and the mount points |
| busybox | Shell, login and the usual small programs in one binary |
| glibc-binary-localedata-c | The C.UTF-8 locale, so that umlauts work on the console and over SSH |
| gneis-base | The command `gneis`, settings, firewall and units of this system |
| kmod | Loads kernel modules when a device or a module of Gneis needs one. The stick has none, but systemd asks for the program |
| libapparmor1 | Loads the AppArmor profiles, for systemd |
| libblkid1 | Tells systemd what is on a partition |
| libc6 | C library |
| libcrypt2 | Checks the password hash at the console login |
| libcrypto3 | Cryptography for systemd, libcurl and disk encryption |
| libcryptsetup12 | Opens the encrypted `/var` and checks signed module images |
| libdevmapper | Sets up the encrypted `/var` and verified images in the kernel |
| libfdisk1 | Partition table, for systemd-repart |
| libjson-c5 | Reads the LUKS2 header, for libcryptsetup |
| libkmod2 | Loads kernel modules, for systemd and udev |
| libmount1 | Mounts file systems, for systemd |
| libnss-systemd2 | Names for the accounts that systemd creates for a single service |
| libseccomp | Limits the system calls of each service |
| libssl3 | TLS, for libcurl and systemd-resolved |
| libsystemd-shared | Common code of the systemd programs |
| libtss2 | Commands to the TPM, for systemd-cryptsetup and systemd-repart |
| libtss2-mu0 | Encodes these commands |
| libtss2-tcti-device0 | Sends them to the TPM device of the kernel |
| libudev1 | Waits for new devices, for libdevmapper |
| libuuid1 | Partition IDs, for libcryptsetup and libfdisk |
| libzstd1 | Compresses the journal |
| locale-base-c | Belongs to glibc-binary-localedata-c |
| os-release | Name and version of the system |
| systemd | Starts and supervises everything, keeps the journal |
| systemd-extra-utils | systemd-repart, which creates and grows partitions |
| systemd-udev-rules | Names and permissions of devices |
| udev | Recognises devices |
| util-linux-mount | `mount`, which systemd calls for every file system |
| util-linux-umount | `umount`, for the same reason |

### Installed systems

In `gneis-image-vm` and `gneis-image-metal`.

| Package | Why it is there |
| --- | --- |
| ca-certificates | Public certificate authorities, to check the servers for logs, updates and modules |
| e2fsprogs-e2fsck | Checks and repairs the file system of `/var` before it is mounted |
| e2fsprogs-mke2fs | Makes the file system of `/var` at the first start |
| gnupg-gpgv | Checks the signature of what the update server offers |
| libassuan9 | gpgv is linked with it |
| libcom-err2 | Error messages of the two e2fsprogs programs |
| libcurl4 | HTTPS for updates and for sending the journal to a log server |
| libe2p2 | Names of file system features, for mke2fs |
| libext2fs2 | The ext4 code that e2fsck and mke2fs share |
| libgcrypt20 | Cryptography for gpgv |
| libgpg-error0 | Error messages of libgcrypt, libassuan and gpgv |
| libjansson4 | Rules in JSON for nft, the way podman passes them |
| liblzma5 | Decompresses downloads, for systemd-pull |
| libmnl0 | Talks to the packet filter in the kernel, for libnftnl |
| libnftnl11 | Rule format of the packet filter, for nftables |
| libnpth0 | gpgv is linked with it |
| libz1 | Decompresses downloads, for systemd-pull |
| nftables | Loads the firewall |
| openssh-keygen | Makes the host key on the first start of SSH |
| openssh-sshd | SSH server, off until `gneis ssh enable` |
| systemd-container | systemd-pull, which fetches updates, and systemd-sysext, which adds modules |
| systemd-crypt | Unlocks the encrypted `/var` |
| systemd-journal-upload | Sends the journal to a log server, off without one |
| systemd-networkd | Network addresses and routes |
| tzdata | Local time |

### Virtual machines

In `gneis-image-vm`.

| Package | Why it is there |
| --- | --- |
| kernel-base | List of all kernel modules, so that those in a module of Gneis are found |

### Physical machines

In `gneis-image-metal`. The drivers for disks and keyboards are a part of its kernel, and so
is the microcode for processors. The README lists the network cards.

| Package | Why it is there |
| --- | --- |
| kernel-metal-base | List of all kernel modules, so that those in a module of Gneis are found |
| kernel-metal-module-atlantic | Network cards of Aquantia and Marvell |
| kernel-metal-module-bnx2x | Network cards of Broadcom, BCM577xx and BCM578xx with 10 Gbit/s |
| kernel-metal-module-bnxt-en | Network cards of Broadcom, BCM573xx and later |
| kernel-metal-module-e1000e | Network cards of Intel with 1 Gbit/s, also those on boards |
| kernel-metal-module-i2c-algo-bit | igb reads the type of a plugged transceiver with it |
| kernel-metal-module-i40e | Network cards of Intel, X710 and its relatives |
| kernel-metal-module-ice | Network cards of Intel, E810 and its relatives |
| kernel-metal-module-igb | Network cards of Intel with 1 Gbit/s, for servers |
| kernel-metal-module-igc | Network cards of Intel with 2.5 Gbit/s |
| kernel-metal-module-ixgbe | Network cards of Intel with 10 Gbit/s |
| kernel-metal-module-libeth | Code that ice shares with other drivers of Intel |
| kernel-metal-module-libeth-xdp | The same, for sending packets |
| kernel-metal-module-libie | Code that i40e and ice have in common |
| kernel-metal-module-libie-adminq | The same, for commands to the card |
| kernel-metal-module-libphy | Runs the chip between card and cable, for ixgbe, r8169 and tg3 |
| kernel-metal-module-mdio | Asks this chip for its state, for bnx2x and ixgbe |
| kernel-metal-module-mdio-bus | The connection to this chip, for libphy |
| kernel-metal-module-mdio-devres | The same, for ixgbe and r8169 |
| kernel-metal-module-mlx5-core | Network cards of Mellanox and NVIDIA |
| kernel-metal-module-r8169 | Network cards of Realtek |
| kernel-metal-module-realtek | The chip between card and cable, for r8169 |
| kernel-metal-module-tg3 | Network cards of Broadcom with 1 Gbit/s |
| kernel-metal-module-zlib-inflate | Unpacks the firmware of bnx2x |
| linux-firmware | Firmware for the network cards above, only the files that their drivers ask for |

### USB stick

In `gneis-image-installer`.

| Package | Why it is there |
| --- | --- |
| dosfstools | Makes the file system of the boot partition |
| gneis-installer | Shows the disks and installs the system on one of them |
| kernel-installer-base | Belongs to every kernel in Yocto. This one has no kernel modules |

## Modules

What a module adds to the base system. Kernel modules are packages of their own. An image
has each of them twice, because the kernel for physical machines is another one:
`kernel-metal-module-veth` next to `kernel-module-veth`. The tables name the first kind only.

### docker

In `gneis-module-docker`.

| Package | Why it is there |
| --- | --- |
| catatonit | First process of a container that is started with `--init` |
| containerd | Stores images and starts containers, for dockerd |
| containerd-shim | Stays with each container, takes its output and reports when it ends |
| docker-moby | The service, `dockerd` |
| docker-moby-cli | The command `docker` |
| gneis-apparmor-parser | Stands in for `apparmor_parser`. Without a program of that name docker starts containers without a profile |
| gneis-docker | Unit, firewall rules, settings and the AppArmor profile of the containers |
| kernel-module-br-netfilter | Lets the firewall see what goes from one container to another. Without it docker does not start |
| kernel-module-bridge | Connects the containers with each other and with the system |
| kernel-module-llc | bridge needs it |
| kernel-module-nf-conntrack-netlink | Removes connections from the table when a container is gone |
| kernel-module-nf-nat | Changes addresses, for the three below |
| kernel-module-nft-chain-nat | Rules that change addresses |
| kernel-module-nft-masq | Connections of a container leave with the address of the system |
| kernel-module-nft-nat | Passes a published port on to a container |
| kernel-module-stp | bridge needs it |
| kernel-module-veth | The network card of a container |
| libsystemd0 | dockerd writes the output of the containers into the journal with it |
| runc | Makes the namespaces and limits of a container and starts it |

### example

In `gneis-module-example`, a template that the tests install. It is no part of a
release.

| Package | Why it is there |
| --- | --- |
| gneis-example | Units, firewall rule, settings and AppArmor profile of the module |
| kernel-module-veth | Only shows how a module names a kernel module |

### k3s

In `gneis-module-k3s`.

| Package | Why it is there |
| --- | --- |
| containerd-shim | Stays with each pod, takes the output of its containers and reports when they end |
| gneis-apparmor-parser | Stands in for `apparmor_parser`. Without a program of that name k3s starts pods without a profile |
| gneis-k3s | Unit, firewall rules, settings, rules for pods and their AppArmor profile |
| k3s | Kubernetes with its database and containerd in one program, `kubectl`, and the plugins that connect the pods |
| kernel-module-br-netfilter | Lets the network policies see what goes from one pod to another |
| kernel-module-bridge | Connects the pods with each other and with the system |
| kernel-module-llc | bridge needs it |
| kernel-module-nf-conntrack-netlink | Removes connections from the table when a pod is gone |
| kernel-module-nf-nat | Changes addresses, for the three below |
| kernel-module-nfnetlink-log | Reports what a network policy refused |
| kernel-module-nft-chain-nat | Rules that change addresses |
| kernel-module-nft-masq | Connections of a pod leave with the address of the system |
| kernel-module-nft-nat | Passes a published port on to a pod |
| kernel-module-nft-numgen | Spreads the connections to a service over its pods |
| kernel-module-stp | bridge needs it |
| kernel-module-veth | The network card of a pod |
| runc | Makes the namespaces and limits of a container and starts it |

### nginx

In `gneis-module-nginx`.

| Package | Why it is there |
| --- | --- |
| gneis-nginx | Unit, firewall rules, configuration and AppArmor profile of the module |
| libpcre2 | Regular expressions in the configuration |
| nginx | The web server |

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

### postgresql

In `gneis-module-postgresql`.

| Package | Why it is there |
| --- | --- |
| gneis-postgresql | Units, configuration and AppArmor profiles of the module |
| libpq5 | Connects psql and pg_dump to the server |
| postgresql | The database server |
| postgresql-client | `psql`, and `pg_dump` for backups |
| postgresql-contrib | The extensions that belong to PostgreSQL, such as pgcrypto and pg_stat_statements |
| postgresql-timezone | Time zones, because the base only has the one of the system |

### unbound

In `gneis-module-unbound`.

| Package | Why it is there |
| --- | --- |
| gneis-unbound | Unit, firewall rule, configuration and AppArmor profile of the module |
| unbound | The DNS server |

### wireguard

In `gneis-module-wireguard`.

| Package | Why it is there |
| --- | --- |
| gneis-wireguard | Unit, firewall rules and AppArmor profile of the module |
| kernel-module-ip6-udp-tunnel | Sends the packets of a tunnel over IPv6 |
| kernel-module-libchacha | Encrypts, for libchacha20poly1305 |
| kernel-module-libchacha20poly1305 | Encrypts and checks each packet |
| kernel-module-libcurve25519 | Agrees on a key with the other side |
| kernel-module-libpoly1305 | Detects a changed packet, for libchacha20poly1305 |
| kernel-module-udp-tunnel | Sends the packets of a tunnel over IPv4 |
| kernel-module-wireguard | The tunnels themselves |
| wireguard-tools | `wg`, which makes keys and shows the state of the tunnels |
