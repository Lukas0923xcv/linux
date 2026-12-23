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
share the userland and the signed module images. `metal` gets its own kernel
build with the drivers for real hardware, so that `vm` contains no driver it
cannot use.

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

### Newest point release of systemd

Yocto 6.0.5 ships systemd 259.5. The stable series was at 259.12 on 22.12.2026,
with corrections in code that reads foreign data: the DNS parser, netlink, the
partition table in the boot loader and the list of checksums that updates use.
`systemd-version.inc` moves all recipes of systemd to 259.12.

The hardening tests led to it. In 259.5, services could write to `/sys` in spite of
`ProtectKernelTunables=yes` and to `/run` in spite of `ProtectSystem=strict`.
systemd left out the read-only flag for file systems that were mounted already. The
tests now check both. `make release` has to move this pin as well.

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
restarts. A VM without Secure Boot keys installs those of Gneis at its first
start. On physical hardware this only happens when it is chosen in the boot menu.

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
the text. Yocto's security layer has a recipe for AppArmor, but it always brings
the Python and Perl tools. `apparmor_4.0.3.bb` builds the library for systemd and
the compiler for the build machine, nothing else.

systemd loads the compiled profiles as its first step, before any other program
runs. It looks for them under a checksum of what the kernel's AppArmor can do. The
list of these features is in `files/apparmor-features`. When a new kernel can do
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
and `sshd@`. The units of systemd itself get a stricter sandbox through files in
their `.d` directories.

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
helper path. A module that needs a driver names it in `modules-load.d`.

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

## Settings

### One file, checked line by line

All settings are in `/etc/gneis/gneis.conf`, which is on `/var` and survives
updates. The file has `KEY=VALUE` lines. It is parsed against a list of known
keys and never executed. One bad line means that nothing is applied.

### Root password hash

`ROOT_PASSWORD` takes a `$y$` (yescrypt) or `$6$` (SHA-512) hash. Without it no
password matches. If there is no SSH key either, the console says that the system
is locked.

### No ping

`ping` would need a setuid bit, a capability or an open sysctl. `networkctl`,
`ip` and the journal show whether the network works.
