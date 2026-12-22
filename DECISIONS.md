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

Bitbake runs the build scripts of several hundred upstream projects. That
container never sees a private key. It gets the public certificates it needs and
produces unsigned parts. A second container without network access signs them
and assembles the images. `uki.bbclass` would sign inside the build, so Gneis
does not use it.

### One machine, two profiles

`vm` and `metal` are image recipes for the same machine `gneis-x86-64`. They
share the kernel, the userland and the signed module images. `metal` adds
drivers, firmware and microcode.

### CPU baseline x86-64-v2

This is what Proxmox gives a VM by default (`x86-64-v2-AES`). Building for v3
would make the default Proxmox CPU type fail to boot.
