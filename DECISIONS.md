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

### No unencrypted `/var`, not even for a while

Until stage 2 adds encryption, `/var` is a tmpfs. Nothing on it survives a restart.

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
