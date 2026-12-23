# Gneis

A minimal, read-only Linux for servers, built from source with Yocto 6.0. It runs
as a virtual machine on Proxmox VE and, later, on physical hardware. The base
system has a firewall, SSH that is off until you turn it on, and no package
manager.

Secure Boot with your own keys, a verified root file system and an encrypted disk
are part of every machine.

This is work in progress. `STATUS.md` says what is finished and tested,
`DECISIONS.md` why things are the way they are, `SECURITY.md` what it protects
against and what not, `PACKAGES.md` what is in the image, and `PROMPT.md` what was
asked for.

## Build

You need a Linux PC with x86-64, `git`, `make` and Docker or Podman. The compiler
and everything else runs in containers with fixed versions. The first build takes
a few hours and needs about 20 GB in `build/`.

```bash
make keys
```

```bash
make build
```

`make keys` creates the signing keys in `~/.local/share/gneis/keys`, outside of
this repository, and never replaces existing ones. Keep a copy in a second place:
a machine accepts updates only from the keys it was installed with. Whoever has
these files can sign software for your machines, so the directory belongs on an
encrypted disk. `GNEIS_KEYS` sets another place.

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
  --efidisk0 local-lvm:1,efitype=4m,pre-enrolled-keys=0 \
  --tpmstate0 local-lvm:1,version=v2.0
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

`pre-enrolled-keys=0` leaves the list of Secure Boot keys empty, because Gneis
brings its own. Give the machine its processors as cores in one socket.

The disk has 8 GB. To make it larger, now or later, resize it on the host and
restart the machine, and `/var` grows with it:

```bash
qm disk resize 120 scsi0 32G
```

Every option was checked against the source code of Proxmox (`qemu-server` from
17.12.2026). The commands have not run on a Proxmox host yet. The tests use plain
QEMU with the same virtual hardware.

### First start

The machine starts twice. At the first start, the firmware takes the Secure Boot
keys from the disk image and restarts. At the second, Gneis creates the encrypted
`/var`, whose key is in the TPM.

The first login, on the console or over SSH, shows the recovery key of the disk.
Write it down and type its last eight characters to confirm. It is not shown again.
You need it when the TPM state is lost, for example when the VM moves to another
host without its `tpmstate0` volume, or when the Secure Boot keys change.

Without `--tpmstate0`, the first start asks for a new passphrase on the console,
and every later start asks for it again.

### When the disk does not open

The console says why and asks for the recovery key or the passphrase. After that,
this command lets the new TPM open the disk again:

```bash
gneis disk enroll-tpm
```

## Use it

```
gneis status                    show the state of the system
gneis edit                      change the settings
gneis password                  set the password for the local console
gneis ssh enable --key 'ssh-ed25519 ...' --from 192.168.10.0/24
gneis ssh disable
gneis disk                      show how the encrypted disk is unlocked
```

The root file system cannot be changed, not even by root. All data is in `/var`,
all settings are in `/etc/gneis`, which is a part of it. No program starts from
`/var` or `/tmp`. Shell scripts run with `sh SCRIPT`.

### Send the journal to a log server

The journal stays on the machine, with at most 200 MB. A copy can go to a server
that runs `systemd-journal-remote` with HTTPS:

```
LOG_URL=https://log.example.net
```

The default port is 19532. If the certificate of the log server comes from an
authority of your own, put the certificate of that authority into a file that ends
in `.crt` in `/etc/gneis/certificates`. If the log server asks for a certificate,
put it into `/etc/gneis/log-client.crt` and its key into `/etc/gneis/log-client.key`.
After that, run `gneis apply`. `gneis status` shows whether the upload runs, and
messages from the time without a connection follow later.

## Work on it

```bash
make hooks
```

This installs a check that keeps keys and passwords out of commits. `make lint`,
`make test-host` and `make parse` are fast and run in GitHub Actions as well.
