# Gneis

A minimal, read-only Linux for servers, built from source with Yocto 6.0. It runs
as a virtual machine on Proxmox VE and, later, on physical hardware. The base
system has a firewall, SSH that is off until you turn it on, and no package
manager.

This is work in progress. `STATUS.md` says what is finished and tested,
`DECISIONS.md` why things are the way they are, `PACKAGES.md` what is in the image,
and `PROMPT.md` what was asked for.

## Build

You need a Linux PC with x86-64, `git`, `make` and Docker or Podman. The compiler
and everything else runs in containers with fixed versions. The first build takes
a few hours and needs about 20 GB in `build/`.

```bash
make build
```

The result is `build/images/gneis-vm-0.1.0.qcow2`, and the same as a raw image.
`GNEIS_WORK` sets another place than `build/`.

`make test` boots the image in QEMU and tests it from the outside. With access to
`/dev/kvm` that takes a few minutes.

## Run it on Proxmox VE

Write the settings of the machine to a file. The hash is for the local console
only, and `mkpasswd` is part of the Debian package `whois`.

```bash
mkpasswd -m yescrypt
```

```
# gneis.conf
HOSTNAME=web1
ADDRESS=192.168.10.20/24
GATEWAY=192.168.10.1
DNS=192.168.10.1
SSH=on
SSH_KEY=ssh-ed25519 AAAA... admin
SSH_FROM=192.168.10.0/24
ROOT_PASSWORD=$y$j9T$...
```

Without `ADDRESS` the machine uses DHCP. Without `SSH=on` it has no open port, and
`gneis ssh enable` on the console opens SSH. All settings are explained in
`meta-gneis/recipes-core/gneis/files/rootfs/usr/lib/gneis/gneis.conf.example`.

Copy this file and the qcow2 image to the Proxmox host and run there as root, with
your own VM number, storage and bridge:

```bash
qm create 120 --name web1 --ostype l26 --machine q35 --bios ovmf \
  --cpu x86-64-v2-AES --cores 2 --memory 512 --scsihw virtio-scsi-single \
  --net0 virtio,bridge=vmbr0 --serial0 socket --rng0 source=/dev/urandom \
  --efidisk0 local-lvm:1,efitype=4m,pre-enrolled-keys=0
```

```bash
qm set 120 --scsi0 local-lvm:0,import-from=/root/gneis-vm-0.1.0.qcow2,discard=on --boot order=scsi0
```

```bash
qm set 120 --args "-smbios type=11,value=io.systemd.credential.binary:gneis.conf=$(base64 -w0 gneis.conf)"
```

```bash
qm start 120 && qm terminal 120
```

Every option was checked against the source code of Proxmox (`qemu-server` from
17.12.2026). The commands have not run on a Proxmox host yet. The tests use plain
QEMU with the same virtual hardware.

## Use it

```
gneis status                    show the state of the system
gneis edit                      change the settings
gneis password                  set the password for the local console
gneis ssh enable --key 'ssh-ed25519 ...' --from 192.168.10.0/24
gneis ssh disable
```

The root file system cannot be changed, not even by root. Until stage 2 adds the
encrypted `/var`, everything on `/var` is lost when the machine restarts, and only
the settings passed by the host come back.

## Work on it

```bash
make hooks
```

This installs a check that keeps keys and passwords out of commits. `make lint`,
`make test-host` and `make parse` are fast and run in GitHub Actions as well.
