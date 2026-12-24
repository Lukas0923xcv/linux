# Decisions

Each entry says what was decided and why. `PROMPT.md` is the original request;
where an entry changes it, the entry says so.

## Scope

### SSH is installed but off

Changes `PROMPT.md` ("boots, gets network, accepts SSH"), requested by the owner
on 22.12.2026. OpenSSH is part of the base image, the service is off and port 22
is closed in the firewall. `gneis ssh enable` turns it on, `gneis ssh disable`
turns it off again. `enable` refuses to run without an ed25519 key and a
management subnet.

A fresh machine therefore has no open port, so the first login happens on the
console. The owner sets a root password hash at installation. It is valid on the
local console only, SSH accepts keys and nothing else. For machines without a
screen, the setting `SSH=on` starts SSH at first boot.

The port scan test follows from this: nothing is open by default, and only SSH
is open after `gneis ssh enable`.

## Build

### Yocto 6.0 (Wrynose)

6.0 is the current LTS release, supported until April 2030. Release 6.1 is newer
but has no long-term support. `kas/gneis.yml` pins every repository to a commit
and, where a release tag exists, to the tag as well.

### Everything from source

Yocto normally downloads a prebuilt glibc for its host tools (uninative) and can
use prebuilt objects from public sstate mirrors. Both are off. The first build
takes longer in return.

Go and Rust are the exception. Both compilers are written in their own language, so
each needs an earlier version of itself. Yocto downloads these two as programs from
go.dev and static.rust-lang.org, with checksums in the recipes, and builds the
compilers that make the modules with them.

### Private keys stay out of the build container

Bitbake runs the build scripts of about 200 upstream projects. That container
never sees a private key. It gets the public certificates it needs and produces
unsigned parts. `scripts/assemble` signs them and makes the disk image in a
second container without network access. `uki.bbclass` would sign inside the
build, so Gneis does not use it.

The assembly step uses `mkfs.erofs`, `ukify`, `systemd-repart` and the FAT tools
that the build compiled (`gneis-tools-native`). Only the conversion to qcow2 uses
`qemu-img` from the Ubuntu test container, because compiling QEMU for one command
is not worth it. The raw image is the reproducible one.

### No suggested packages

`NO_RECOMMENDATIONS` is on, so a package comes in only when something needs it.
systemd loads some libraries at run time, which Yocto counts as suggestions. The
systemd append names them.

### Accounts from one table

`meta-gneis/files/gneis-passwd` and `gneis-group` list every account with a fixed
ID, and `useradd-staticids` skips each recipe that wants another one. Files on
`/var` therefore keep their owner across updates.

### One list decides what starts

`00-gneis.preset` names every unit that starts by itself. Packages in Yocto can
enable their own units while the image is made, which would have started the
journal upload unasked. `SYSTEMD_AUTO_ENABLE` turns that off.

### PACKAGES.md is checked, not only written

`scripts/check-image` compares the list with the packages of each image, and the
build stops when they differ. A new dependency therefore cannot get in without a
line that explains it. The packages with the account tools of Yocto are removed
once the root file system is complete.

### One machine, two profiles

`vm` and `metal` are image recipes for the same machine `gneis-x86-64`. They
share the userland and the signed module images. Each has a kernel of its own, from one
common configuration and the drivers for its hardware, so that `vm` contains no driver it
cannot use. The installer has a third one, because only it may read USB sticks. An
image of a module has the kernel modules of both profiles. No module needs more than
nine, so two copies of them are smaller than two sets of images.

### CPU baseline x86-64-v2

This is what Proxmox gives a VM by default (`x86-64-v2-AES`). Building for v3
would make the default Proxmox CPU type fail to boot.

### The keys

`make keys` generates them once, in `~/.local/share/gneis/keys` with mode 700:

| Key | Signs |
|---|---|
| PK, KEK | the lists of keys that the firmware accepts |
| db | boot loader and boot images |
| module | kernel modules and the images of optional software |
| update | the checksums of a release (OpenPGP, ed25519) |

They are RSA-4096 except the last one, because the kernel and the firmware both
take it. They have no passphrase, since a release signs hundreds of files without
questions. The directory belongs on an encrypted disk, with a copy in a second
place.

The Microsoft keys are not in the lists. A graphics or network card in a physical
machine whose firmware is signed by Microsoft may therefore not start in the
firmware menu. Gneis itself does not need it.

### Layout of kernel structures

The kernel is built with randomised structure layouts. A random seed would make
every build different, so the seed is derived from the kernel version and the
certificate of the module key. Two owners of keys get different layouts, the same
owner always gets the same one.

## Boot

### Stable kernel in place of linux-yocto

Yocto 6.0.5 ships Linux 6.18.59. On 22.12.2026 the stable series was at 6.18.70,
so eleven releases of fixes were missing. 6.18.59 also ignores the ACPI power
button, which is what Proxmox uses for "Shutdown". The recipe `linux-gneis` takes
the kernel from kernel.org and reuses Yocto's kernel classes. `make release` has
to move this pin together with the Yocto pins.

The configuration starts from `allnoconfig`: an option is off unless a file in
`recipes-kernel/linux/files` turns it on. The build stops when an option from
these files is missing in the final configuration.

### No transparent huge pages

With this feature the kernel gives programs pages of 2 MB. To have some ready, it keeps
up to 34 MB free on a machine with more than 512 MB, and counts less of the file cache as
available. The same idle VM showed 54 MB in use with 512 MB of memory and 119 MB with
1 GB. No program here needs such pages, so the feature is off, and the VM with 1 GB
shows 59 MB.

### Newest point release of systemd

Yocto 6.0.5 ships systemd 259.5. The stable series was at 259.12 on 22.12.2026,
with corrections in code that reads foreign data: the DNS parser, netlink, the
partition table in the boot loader and the list of checksums that updates use.
`systemd-version.inc` moves all recipes of systemd to 259.12.

The hardening tests led to it. In 259.5, services could write to `/sys` in spite of
`ProtectKernelTunables=yes` and to `/run` in spite of `ProtectSystem=strict`.
systemd left out the read-only flag for file systems that were mounted already. The
tests now check both. `make release` has to move this pin as well.

### Newest point release of Go

Yocto 6.0.5 ships Go 1.26.10. The programs of the modules podman, docker and k3s are
written in Go, and each has a copy of its standard library inside. 1.26.11 and 1.26.12
closed 18 security holes, two of them in net/http (CVE-2026-97047, CVE-2026-97049).
`go-version.inc` moves the compiler and the library to 1.26.12. Yocto's CVE check does
not look into programs, so it would not have reported this.

### Newest point release of OpenSSL

Yocto 6.0.5 ships OpenSSL 3.5.9. On 01.12.2026, OpenSSL 3.5.10 closed 13 holes in it. All
of them are in parts that no program here uses, such as QUIC, CMS and DANE, but the next
one may be in the code that reads a certificate. Updates come through OpenSSL, and the
modules nginx, postgresql and unbound answer strangers with it. Yocto follows only with its
own next release, so `make release` moves this pin by itself. The branch 3.5 gets
corrections until April 2030, as long as Yocto 6.0.

### Newest release of curl

Yocto 6.0.5 ships curl 8.19.0 with patches for single holes. The CVE check of 23.12.2026
still found 35 open ones in it, five of them with a score above 9.0. Gneis cannot run into
these five: Digest, proxies, `.netrc` and wolfSSL are not built, and with OpenSSL curl has
a native certificate store only on Windows. Yet every release would need a written
exception for each, so the image gets curl 8.24.0, which no published report names. curl
has no long-term branch, only its newest release has every fix. The programs for the build
keep Yocto's version, since a change there would rebuild the compilers.

systemd uses curl to fetch updates and to send the journal. FTP, cookies, WebSockets and
whatever else HTTP and HTTPS do not need is left out.

### No initrd

The kernel mounts the root file system itself, using parameters inside the boot
image. An initrd would be a second userland to harden and to keep current. Only
`/var` needs a passphrase or the TPM, and programs on the root file system open
it.

### Every mount is a unit

There is no `/etc/fstab`, and the systemd generators that turn the kernel command
line, SMBIOS strings or partition types into units are not in the image. The boot
image switches off the import of systemd credentials as well. Only `gneis` reads
the one string that Proxmox may pass in.

### The root hash is part of the signed boot image

The firmware checks the signature of the boot loader and of the boot image. The
boot image holds the kernel, its command line and in it the dm-verity table with
the root hash. The kernel compares every block it reads from the root partition
with this hash. A changed block stops the system (`panic_on_corruption`) before
anything can use it.

### The kernel inside the boot image has no signature of its own

`ukify` can sign it separately. A signed kernel could be cut out of the image and
started with any command line, so this is switched off. The boot stub of systemd
does not need the signature.

### The host cannot add kernel options

The boot stub of systemd appends options that a hypervisor passes in an SMBIOS
string, also with Secure Boot on. A patch removes this. The patch is one
condition in one file and has to be checked with every new systemd version.

## Disk encryption

### Partition 6 is `/var`

The disk image has a boot partition, one root partition and its hash partition.
At the first start, `systemd-repart` adds the second pair for updates and gives
the rest of the disk to `/var`. The partition gets its encryption at the moment it
is created. The kernel only knows the number of a partition that was added while
it runs, not its name, so the number is fixed.

If the virtual disk grows, `/var` grows with it at the next start.

### What the TPM checks before it gives out the key

Register 7 has to be as it was at installation: Secure Boot is on and accepts the
same keys. Register 12 has to be zero: nobody added options to the boot image.
Register 15 has to be zero: nothing was unlocked since power on. systemd extends
register 15 with the volume key when it opens the disk, so the TPM refuses the key
to every program in the running system, root included.

An update changes none of these three, so it needs no new binding. The price is
that an older signed boot image can unlock the disk as well.

systemd has services that write to register 15 before the disk is open. They are
not in the image.

### Secure Boot is required

With Secure Boot off, neither the disk nor a new passphrase would be protected,
because any program could take the place of Gneis. The system says so and
restarts, and the installer does the same before it touches a disk. A VM without Secure
Boot keys installs those of Gneis at its first start. On physical hardware this only
happens when it is chosen in the boot menu, because new keys can make a machine unusable
whose cards need firmware that Microsoft signed.

### Without a TPM

The first start asks for a new passphrase of at least 16 characters, every later
start asks for it again. There is no limit on tries or time, and nothing typed is
shown. The key derivation is Argon2id.

### The recovery key

It is made at the first start and shown at the first login of an admin. It stays
on the encrypted disk until the admin has typed its last eight characters, because
a key that nobody wrote down is worthless. Showing it at the boot screen would
leave it in the console log of a hypervisor.

Before the key is stored, the disk is opened with it. Someone who swaps the
partition against one of their own therefore does not get a key that fits the real
one.

### A failed start shows its reason

The emergency screen prints the last ten log lines of every failed part and what
can be done. It takes no input and restarts after 60 seconds.

## Userland

### BusyBox with an own applet list

`gneis.cfg` names every applet, everything else is off. There is no `su`, `ping`,
`telnet`, `wget`, `nc` or `passwd`, so nothing needs a setuid bit. BusyBox also
provides `getty` and `login`.

### OpenSSH without OpenSSL

OpenSSH brings its own ed25519, X25519, ML-KEM and ChaCha20-Poly1305. Built
without OpenSSL, `sshd` contains no RSA or ECDSA code, so the rule "only ed25519
keys" does not depend on a configuration file. The configure script calls this
mode experimental. The tests check that login works with an ed25519 key and fails
with RSA and ECDSA keys.

### No D-Bus, no logind, no PAM

One administrator talks to systemd through its private socket. `systemctl`,
`journalctl` and `networkctl` work without a bus. `resolvectl` and `timedatectl`
do not and are left out.

### A failed boot never ends in a shell

systemd's emergency and rescue shells are not in the image. The emergency target
prints the failed units on every console, waits 60 seconds and restarts.
Ctrl+Alt+Del does nothing.

## Hardening

### Profiles are compiled in the build

AppArmor profiles are text that `apparmor_parser` turns into the form the kernel
takes. That happens in the build, so the image contains neither the compiler nor
the text. The profiles of a module are compiled the same way. Yocto's security layer has
a recipe for AppArmor, but it always brings the Python and Perl tools.
`apparmor_4.0.bb` builds the library for systemd and the compiler for the build machine,
nothing else.

systemd loads the compiled profiles as its first step, before any other program
runs. It looks for them under a checksum of what the kernel's AppArmor can do. The
list of these features is in `files/apparmor-common/features`. When a new kernel can do
more, the checksum changes, no profile is found, and no confined service starts.
`make apparmor-features` boots the new kernel in QEMU and updates the list. The
tests notice when somebody forgets it.

### What has no profile

The admin is root and has to be able to do everything, so the login programs, the
listening part of `sshd` and the shell are not confined. `sshd-auth`, the part of
sshd that talks to a client before the login, has a profile.

### Every service has a limit of 4.5

`systemd-analyze security` rates a sandbox from 0 (closed) to 10 (open) and calls
everything up to 5 good enough. The build stops when a service is above 4.5. Three
services are exempt because they start the shell of the admin: both login prompts
and `sshd@`. `docker.service` and `k3s.service` have a limit of 6.0, because containers
inherit what the service may not do. The units of systemd itself get a stricter sandbox
through files in their `.d` directories.

### No program starts from a writable place

`/var`, `/tmp` and `/dev` are mounted `noexec` by configuration. systemd mounts
`/run` and `/dev/shm` itself and only knows this option for them when it was told
at build time, which is what the second patch does. A module can lift this for its
own directory and has to say so.

### Hyper-threading

`mitigations=auto,nosmt` turns it off on processors where one thread can read the
data of the other, and leaves it on everywhere else. A VM should get its processors
as cores in Proxmox. As threads, it would lose half of them.

### The kernel cannot start programs

The kernel normally starts `/sbin/modprobe` when a program asks for an unknown
protocol, and a crash handler from a path that root can change. Both are common
ways to turn a kernel bug into a root shell. Gneis builds the kernel with an empty
helper path. A module names the drivers it needs in its file `kernel-modules`, and
`gneis` loads them.

### The question for the passphrase

The program that asks for a passphrase on the consoles needs a `/sys` that is
mounted writable. With a read-only one it takes the system for a container and asks
only on the last console of the kernel command line, which is the screen. Nobody
would see the question on the serial console. For this service every directory
below `/sys` is mounted read-only instead.

### Units that are not there

The image leaves out every unit of systemd that nothing in Gneis uses. The list is
`files/unused-files`. The build stops when an entry in it no longer matches
anything, so a new systemd version cannot bring them back unnoticed.

### Sending the journal to a log server

`LOG_URL` takes the address of a server that runs `systemd-journal-remote`, over
HTTPS only. The unit `gneis-log` starts the program that systemd has for this. The
unit from systemd gives up after a few failures, `gneis-log` tries again for as
long as it takes. The server certificate is checked against the public authorities
and against those that the owner puts into `/etc/gneis/certificates`. The firewall
lets this one program reach this one port.

## Modules

### One signed file per module

A module is a disk image with a file system, its dm-verity hash tree and a signature
of the root hash. `systemd-sysext` lays its content over `/usr`. The kernel checks
the signature against the certificate that is built into it, the same one that it
uses for kernel modules, and compares every block it reads with the hash tree. No
other key counts: `systemd.allow_userspace_verity=no` is part of the signed command
line, because systemd would also take certificates from `/etc` and `/run`.

`systemd-sysext` accepts plain directories and images without a signature as well.
So it runs with a policy that asks for a signature, `/var/lib/extensions` is covered
by an empty read-only file system, and only images that `gneis` has checked are
linked in `/run/extensions`. `gneis module add` reads the whole image once. At a
start, the signature and the description are enough, since the kernel answers a
changed block with a read error at any time.

### One bad module does not stop the others

`systemd-sysext` gives up on all images when one of them does not fit. `gneis` looks
at each image before that, leaves out what is damaged, unsigned or made for another
version, and says so above the login prompt.

### Downloads run without rights

`systemd-sysupdate` fetches modules as the user `gneis-fetch`, in a sandbox that can
write to one directory. It accepts a file when its checksum is in a list that is
signed with the update key. `gneis` then copies the file to a place where only root
can write and checks the signature of the module itself. A bug in the code that
talks to the server does not lead to root this way.

`systemd-sysupdate` runs `gpg` to check the list. The image has `gpgv`, the small
program that only checks signatures, and a script with the name `gpg` that calls it.

### A module describes itself

Its needs are plain files in `/usr/lib/gneis/modules/NAME`: kernel settings, kernel
modules, firewall rules, AppArmor profiles and directories. `gneis module add` can
therefore show them before anything is active, and `gneis module remove` can take
back each of them. No module brings a script that runs as root at its installation.

The unit `gneis-module@NAME` sets this up before the units of the module start.
When it stops, they stop first.

### Removing a module removes its data

`PROMPT.md` asks for no leftovers. `gneis module remove` lists what it deletes,
including the configuration of the module, and asks. `--keep-data` keeps all of it.

### Ports have their own command

A module declares the ports that are part of its purpose, and `gneis module add`
shows them. Everything else needs `gneis port open`. The rules are settings in
`gneis.conf`, so they survive a restart and can come from the host as well.

### The list of all kernel modules is in the base

`modprobe` finds a kernel module through an index that covers all of them. A module
that brings a new index would replace the one of another module, so the base has the
complete list and the files come with the module that needs them.

## Updates

### Three steps with different rights

`gneis-fetch` downloads and has no rights. It runs `systemd-sysupdate`, which only
takes files from the signed list. `gneis-verify` then compares the files with the list
once more, without a network, because the first step talks to the server and somebody
who took it over could leave any file. Only after that, root copies them and lets
`systemd-sysupdate` write them to the disk.

The list says which version a boot image is, and the update key signs the list. The
boot image has its own signature and its own version number inside. `gneis` compares the
two, so whoever has the update key alone cannot pass off an old version as a new one.

### The boot image comes last

`systemd-sysupdate` writes the root file system, then its hash tree, then the boot
image. A machine that loses its power in between still starts the version it had, and
the next run repairs the rest. The modules for the new version are there before any of
this begins.

The boot partition is FAT, where a power cut can leave a new file that has its name and no
content. `systemd-sysupdate` takes it for an installed version. So `gneis` keeps a note on
`/var` while a version is written, and if it is still there at the next run, everything but
the running version is written again.

### What counts as a version that works

The boot loader starts a new version three times at most. `gneis-health.service` ends
this counting when the start is finished, the firewall is loaded, the network has an
address, SSH listens if it is on, all modules are active and no service has failed or is
started again and again. It has to find that six times in a row, within half a minute,
because a service can also fail a moment after its start. A service that had failed before
the update does not count. After ten minutes without success it restarts the machine, and
after three such starts the old version is back.

A network that is down at the first start of a new version therefore makes it look
broken. That is on purpose: a server that nobody can reach is the worst result of an
update, and `gneis update retry` is one command.

A service watches the time from the first moment that the disk is open, and the
hardware watchdog restarts a machine where systemd itself hangs. Nothing watches the
time before that, so a kernel that hangs early needs a reset by hand. It counts as one
of the three tries.

### Restarts only at night

A new version needs a restart, and a security fix is of no use without one. So the
machine restarts by itself, between 02:00 and 06:00. If nobody could type the
passphrase at that time, it waits. `UPDATE=manual` leaves everything to the admin.

### The boot loader is replaced after the first good start

There is only one boot loader on the disk, and both versions start with it. The new one
is part of the verified root file system and gets its place when the new version has
shown that it works. The keys for the firmware come the same way.

### One release at a time carries two sets of keys

To replace the keys, one release is signed by the old and the new ones and accepts
both. For Secure Boot this is a second signature in the same file, so a machine starts
it before and after its firmware got the new keys. Whoever is not ready for the release
after that simply stays on this one.

The other way would be a list of accepted keys that the running system extends by
itself. That needs the key above it, KEK, for every change, and the TPM would refuse the
disk afterwards all the same.

### The CVE check of Yocto decides about a release

`make release` stops at every open vulnerability with a score of 9.0 or more, unless
`cve-exceptions` has the reason why the release is fine. The reason is part of the report
and of the history of this repository.

The databases are always the newest ones, not a pinned state. For the kernel, the SBOM
lists the files that it was built from, so a hole in a driver that is not there does not
count. Yocto normally takes this list from debug information, which Gneis does not build.

The files of an image have no time in their names, which Yocto would put there. The check
looks for the SBOM under the time of its own build. After a `make build` of the same images,
`make release` stopped there with "No such file or directory".

### Point releases only

`scripts/update-pins` stays on the same long-term branches: Yocto 6.0, Linux 6.18, systemd
259, OpenSSL 3.5 and AppArmor 4.0. A new branch is a decision for a person, with a look at
what changed.
curl and unbound have no such branch and move to every new release of curl 8 and unbound 1.
nginx moves to the newest stable release, because a stable series ends when the next one
comes.
The build container and the tools for the checks keep their versions as well, because they
do not end up in the image.

### Accounts of a module are in its image

`/etc/passwd` belongs to the base and cannot be changed. A module brings its account
as a record in `/usr/lib/userdb`, which nss-systemd reads without any service. So the
account is there exactly as long as the module. The IDs are fixed, since the files in
`/var` keep them.

## Physical machines

### The installer is an image like the others

It has the same chain as the system: a signed boot image, a verified root file system, no
initrd. The files for the disk lie in that root file system. The kernel checks them while
the installer reads them, so the installer needs no signature check of its own. It has no
network, no login and no shell, and it stores nothing.

### `gneis.conf` waits on the boot partition

The settings belong on the encrypted `/var`. That one is made at the first start of the
new system, because the TPM binds the key to the state of the machine at that moment. The
installer cannot do it from the stick. It puts the file on the boot partition of the
disk, and the first start moves it to `/var` and overwrites the original. From then on, a
file with this name on the boot partition is ignored.

### The settings are on a partition of their own

Windows and most Linux desktops hide a boot partition. The stick therefore has a fourth
partition with the type of an ordinary data partition, which holds nothing but
`gneis.conf`.

### A disk is chosen by its serial number

A disk without a serial number, or with the same one as another disk, cannot be chosen.
The same goes for every disk while another one has Gneis already: the partitions of one
version have the same IDs everywhere, and the machine could start from the wrong disk.

### Microcode is built into the kernel

The usual way needs an initrd, and Gneis has none. The kernel for physical machines
contains the microcode for all processors of Intel and AMD that the two companies publish,
19.6 MB in all. The boot partition of a physical machine is 300 MB because of that, and
because FAT32 needs at least 256 MB on a disk with sectors of 4096 bytes.

### Firmware only for the drivers that are there

`scripts/check-image` reads from each driver which files it asks for, and compares them
with those in the image. For `bnx2x` the newest set is enough, the older one is for the
case that the new one is missing.

### Own recipes for firmware and microcode

Yocto 6.0.5 has the firmware from 10.04.2026. The layer for Intel took over the last four
releases of microcode 40 to 77 days late. New microcode closes security holes, so both
come from their makers here, and `make release` moves them to the newest version.

### No drivers for USB disks, RAID and SAS

The installed system uses USB for the keyboard only. So a stick that somebody plugs in is
never read. Controllers with RAID or SAS have large drivers and firmware of their own.
Servers with such a controller need another disk for Gneis, or the controller in the
mode where it works as plain AHCI.

### A network card can be named by its address

The name of a card depends on its slot, and nobody knows it before the first start. So
`INTERFACE` also takes a MAC address, which is on the card or in the firmware.

### Broadcom cards from 2009 to 2011

`tg3` needs a second driver for the families BCM5785 and BCM57780. They were built into
machines without Secure Boot, where Gneis does not run, so the second driver is missing.

## podman

### Without a service

There is no API socket. `podman` runs as root when the admin calls it or when
systemd starts a container from a Quadlet file. Left out are the parts for remote
clients, for containers of other users and for CNI.

### Each container in its own user namespace

`userns=auto` gives every container a range of 65536 user IDs that nothing else on
the system uses. Root in a container is then nobody outside of it. This needs user
namespaces, which the base switches off. `user.max_user_namespaces` is 1024 while
podman is installed. The AppArmor profile of the containers and the sandboxes of all
services still forbid to create one.

### Newer versions than the layer has

The layer meta-virtualization builds podman 5.8.3 and crun 1.26. Several ways out of a
container were closed after that, for example CVE-2026-133553 in crun 1.32 and
CVE-2026-111361 (images with a wrong signature) in podman 5.8.10. crun 1.26 also
starts a container with its own user IDs without its AppArmor profile, and without
a message: podman hides `/sys/kernel/security` from it, and crun takes that for a
system without AppArmor. The test of the module found this. `podman_%.bbappend` and
`crun_%.bbappend` build podman 5.8.11 and crun 1.32 with the recipes of the layer.

### No image is trusted at first

The policy of `containers/image` refuses every image until `podman image trust set`
allows a name. Without this, one mistyped name would run the program of a stranger.
`signedBy` and `sigstoreSigned` ask for a signature on top of that.

### No macvlan, ipvlan and TUN

Packets of a container on a macvlan or ipvlan network go past the firewall of the
host, and TUN devices are for containers without root. The kernel has no modules for
them.

### cgroupfs in place of systemd

crun can ask systemd to create a control group for each container, but only over
D-Bus, which Gneis does not have. It writes to the cgroup file system itself. A
container from a Quadlet file still runs inside of the control group of its service.

## docker

### Newer versions than the layer has

meta-virtualization builds docker 29.3 and containerd 2.2. Docker only repairs its
newest release, and the 2.2 series of containerd ended on 06.11.2026. Gneis builds
docker 29.10.2, containerd 2.3.9 (supported until April 2028) and runc 1.5.4, with
build steps of its own, because the patches of the layer do not fit these versions.

### User IDs of their own for all containers

`--userns-remap` maps root in every container to a user that does not exist on the
system. Docker has one range for all of them. It cannot give each container its own,
as podman does.

### nftables, and no program for published ports

With `--firewall-backend=nftables` docker writes tables of its own, next to the one of
Gneis. A packet has to pass both, so a published port stays closed until the firewall
of Gneis opens it. This saves iptables. `docker-proxy` is left out, so a published
port is not reachable over 127.0.0.1 of the system itself.

### Packets between containers pass the firewall

Without `docker-proxy`, docker only starts if the kernel shows the firewall what two
containers on the same bridge send each other (`br_netfilter`). A rule of the module lets
a packet through if its receiver is in the network that it came from. A broadcast has no
such receiver and is dropped.

### The daemon sees only its own data

The unit hides the socket of systemd, `/etc/gneis` and all of `/var` except
`/var/lib/docker` and `/etc/gneis/docker`. A volume like `-v /var/lib/nginx:/data` does
not work, which is the price for a daemon that cannot give away the keys of the system.

### No program starts from a volume

`/var` is mounted `noexec`, and podman keeps that for the volumes of a container. runc,
which docker and k3s use, clears it as soon as a volume has any option, even `ro`. A patch
of a few lines keeps it. Somebody who breaks into a container with a read-only image then
has no place for a program of their own. Images that count on starting a program from a
volume do not work.

### Left out

BuildKit (`docker buildx`) and `docker compose`. Both are separate programs, and
building images is not the work of this server. Docker also refuses its swarm mode with
nftables.

## k3s

### Version 1.37 in place of 1.35

The recipe of meta-virtualization is for k3s 1.35, which gets its last fixes in February
2027. It also builds the usual k3s: one file that unpacks its programs into `/var` at the
first start, where nothing may run here. Gneis builds the program inside of that file and
the network plugins from source, and takes `runc` and the shim of containerd from the
recipes of docker. That leaves out iptables, ipset, BusyBox and the other tools that k3s
brings along.

### nftables only

k3s 1.37 uses iptables for flannel and for network policies, and leaves out the policies
without an error if ipset is missing. Both libraries can use nftables, so a patch of a few
lines calls that half of them. `kube-proxy` and the plugin for host ports have an option.
As with docker, what these tables accept still has to pass the firewall of Gneis.

### User namespaces without tracing

For a pod with `hostUsers: false`, containerd and runc need a process that holds a new
user namespace for a moment. They start one in tracing mode, and Gneis refuses tracing to
everybody (`kernel.yama.ptrace_scope=3`), so that nobody can read the memory of a running
program. A patch for each of them starts `sleep` in place of that. The one for containerd
is in k3s, which has it as a library, and in the program that looks after a container.

### One machine

The module is a server that runs its pods itself. So flannel needs no tunnel (`host-gw`),
and no port for other machines is there. The load balancer of k3s would open ports on the
system for every service that asks, Traefik would answer on 80 and 443, and the Helm
controller installs what an object in the cluster names, with all rights. All three are
left out.

### Pods are restricted unless a namespace says otherwise

By default Kubernetes lets every pod be root and take over the machine. Here the pod
security admission enforces `restricted` everywhere but in `kube-system`, where the parts
of k3s run. The owner can weaken one namespace with a label, and that is visible in the
cluster.

### The first process of a pod is confined as well

Each pod has a small program that only holds its namespaces. containerd gives AppArmor
profiles to the containers and none to this one. A patch closes that gap, so nothing
that comes from an image runs without a profile unless the owner allows it.

### Images are downloaded, and named by checksum

The four images that k3s starts itself, and the one that holds a pod together, are built by
the project. In a signed module they would add 66 MB of programs that nobody here built,
and building all five from source would mean five more projects to follow. So the cluster
downloads them, as it does with every other image. The manifests name them by the
checksums from the official archive of the release, whose own checksum is in the recipe.

### The timeouts of connections stay

`kube-proxy` normally changes the size and the timeouts of the connection table. These
settings would stay after the module is gone, and the values of the kernel are enough
for one machine.

### User IDs of pods

A pod with `hostUsers: false` gets IDs from 65536 on, chosen by the kubelet. With more
than seven such pods they reach the range that podman uses. If both modules are installed,
a pod and a container of podman can therefore have the same IDs.

## nginx, PostgreSQL, unbound and WireGuard

### Newer versions than the layers have

Yocto's layers have unbound 1.24.2, nginx 1.28.3 and PostgreSQL 17.11, with patches for
single holes. The CVE check of 23.12.2026 still found 25 open ones in unbound, 7 in nginx
and 9 in PostgreSQL. The two worst are in DNS over QUIC of unbound, which is not built.
Others are in parts that are used: the check of DNSSEC signatures, TLS, and code that any
user of a database can reach. unbound 1.26.3, nginx 1.30.9 and PostgreSQL 17.12 close all
of them, so the modules have these. PostgreSQL stays on 17, because data of another major
version has to be converted first.

The public records of 19 holes in nginx call every later version affected, also those with
the fix. For nginx, the check therefore goes by its change log, which names the version that
fixed each hole.

### nginx and unbound start as root

Their first process reads the configuration and the keys, which belong to root and
are closed to everyone else, and opens the ports. The processes that talk to the
network then run as `nginx` or `unbound` without any rights. The other way would be
to start without root and to copy the files with `LoadCredential=`. Then the private
key of a web server is readable for the processes that parse requests, and a reload
does not see new files. The first process has three capabilities, sees only the
directories of its module in `/var/lib`, and its AppArmor profile allows nothing else.

### PostgreSQL starts no other program

`COPY ... TO PROGRAM` and `archive_command` run a shell command on behalf of a
database role. The AppArmor profile forbids both, so an account of the database never
becomes one of the system. For backups there are `pg_dump` and `pg_basebackup`.

`initdb` needs a shell. It runs once, in a unit with a profile of its own. That unit
also refuses to start next to data of another major version, because an empty
database would look as if everything were gone.

### unbound listens only on this system at first

An open DNS server is used for attacks on others within days. Its port is therefore
not part of the module, and `gneis port open` asks for whom it is.

### WireGuard ends at this system

A tunnel is a way to this system, for example for SSH. Passing packets on to a
network behind it needs `ip_forward` and rules for addresses that only the owner
knows. The module leaves that to a router. `systemd-networkd` makes the tunnels, so
`wg-quick` and the shell that it needs are not there.

## Settings

### One file, checked line by line

All settings are in `/etc/gneis/gneis.conf`, which is on `/var` and survives
updates. The file has `KEY=VALUE` lines. It is parsed against a list of known
keys and never executed. One bad line means that nothing is applied.

The one exception is a setting whose name this version does not know, which can happen
after `gneis update back`. At the start such a line becomes a comment and the console says
so. Without this, going back would drop the address and the SSH key of a server too.

### Root password hash

`ROOT_PASSWORD` takes a `$y$` (yescrypt) or `$6$` (SHA-512) hash. Without it no
password matches. If there is no SSH key either, the console says that the system
is locked.

### No ping

`ping` would need a setuid bit, a capability or an open sysctl. `networkctl`,
`ip` and the journal show whether the network works.
