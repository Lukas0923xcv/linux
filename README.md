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
a few hours and needs about 30 GB in `build/`.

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
gneis port                      list the ports that you opened
gneis module                    list the optional software
gneis update                    install a newer version now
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

### Open a port

The firewall drops everything that no rule allows, in both directions. These
commands add rules that stay after a restart:

```
gneis port                                      list what you opened
gneis port open 443/tcp --from any              let others connect to this port
gneis port open 443/tcp --to any                let programs of this system connect out
gneis port open 443/tcp --to any --containers   let containers connect out
gneis port close 443/tcp --from any             the same words close it again
```

In place of `any` you can name a subnet such as `192.168.10.0/24`. Port 22 has its
own command, `gneis ssh`.

## Modules

A module adds software to the read-only system. It is one signed file, and the
system lays its content over `/usr` without unpacking it. The kernel checks every
block when it is read, like in the base.

| Module | What it is |
|---|---|
| `podman` | Containers, started by hand or by systemd (Quadlet) |

```
gneis module                    list them
gneis module add podman         download, check and install
gneis module show podman        what it is and what it changes
gneis module remove podman      remove it and its data
```

`add` shows the kernel settings, kernel modules and firewall rules that the module
brings, and asks before it installs. Everything a module changes goes back when it
is removed. `remove --keep-data` leaves its data and its configuration for later.

The modules come from the update server, see below. Without one, copy the file of the
module from `build/images/server` to the machine and run
`gneis module add ./podman_0.1.0.raw`. A module only fits the version of Gneis that
it was built with.

### podman

There is no service that waits for commands, and no container is there at first. The
module trusts no image either, so say which ones you want. This allows and downloads
one, and starts it by hand:

```bash
gneis port open 443/tcp --to any
```

```bash
podman image trust set --type accept docker.io/library/nginx
```

```bash
podman run -d --name web -p 8080:80 docker.io/library/nginx:stable
```

A published port is still closed until you open it with `gneis port open 8080/tcp
--from SUBNET`. A container that has to connect to others needs a rule with
`--containers`. Between containers in the same network of podman nothing is
filtered, so put those that should not meet into different networks.

What should start with the system goes into a file in `/etc/containers/systemd`, for
example `web.container`:

```
[Container]
Image=docker.io/library/nginx:stable
AutoUpdate=registry
PublishPort=8080:80
Volume=pages.volume:/usr/share/nginx/html:ro,idmap

[Install]
WantedBy=multi-user.target
```

An empty file `pages.volume` next to it creates the volume. Start it the first time
with `systemctl daemon-reload && systemctl start web`. Once a day the system looks
for new images of the containers with `AutoUpdate=registry`.

Each container has user IDs of its own, and they can change at every start. That is
why volumes need the option `idmap`: the files keep the IDs from inside the
container. No program can start from a volume, and a container cannot create user
namespaces, mount file systems or load programs into the kernel (eBPF).

### Make your own module

`meta-gneis/recipes-modules/example` is a small module to copy. It has a web server
that greets, and every file that a module can have. The tests install it on each
run, so it works.

1. Copy the directory to `meta-gneis/recipes-modules/NAME`, and put `NAME` in the
   place of `example` in the names of its files and in their content.
2. List the packages with your software in `RDEPENDS` in `gneis-NAME.bb`. Software
   that no layer has needs a recipe of its own.
3. Change the files in `files/rootfs/usr/lib/gneis/modules/NAME`:

   | File | Content |
   |---|---|
   | `about` | What the module is, for `gneis module show`. The first line is for the list and has at most 60 characters |
   | `firewall.nft` | Firewall rules for `nft` |
   | `sysctl.conf` | Kernel settings that have to differ from the base |
   | `kernel-modules` | Kernel modules, one per line. `recipes-kernel/linux/files/gneis-modules.cfg` has to build them |
   | `tmpfiles.conf` | Directories in `/var`. A `$` after the type marks what `remove` deletes. Every line below such a directory needs one too |

   Only `about` has to be there.
4. Put the units into `files/rootfs/usr/lib/systemd/system`, each with a sandbox, and
   the AppArmor profiles into `files/apparmor`. `WantedBy=` works as usual.
5. Add `NAME` to `GNEIS_MODULES` in `meta-gneis/conf/distro/gneis.conf`, and a table
   with its packages to `PACKAGES.md`.
6. Run `make build`. It stops when a service has a weak sandbox, when a file of the
   base would be hidden, or when `SECURITY.md` does not name a changed kernel setting.

The configuration of a module belongs into `/etc/gneis/NAME`, because `/etc` itself
cannot be changed.

## Updates

`make build` puts the system and all modules into `build/images/server`, next to a
signed list of their checksums, and `make release` does the same for a tested version
in `build/release/server`. Copy this directory to any HTTPS server and give the
machines its address:

```
UPDATE_URL=https://updates.example.net/gneis
```

If the certificate of the server comes from an authority of your own, put the
certificate of that authority into `/etc/gneis/certificates`, in a file that ends in
`.crt`, and run `gneis apply`.

Every night between 02:00 and 05:00, Swiss time, each machine asks for a newer
version. It writes it into the half of the disk that is not in use, gets the modules
that fit it, and restarts. If a module is missing on the server, nothing changes. A
machine whose disk is unlocked with a passphrase installs the update and waits with
the restart for you.

After the restart the new version has to show that it works: the start is finished, the
firewall is loaded, the network has an address, SSH listens if it is on, every module is
active, and no service fails or keeps restarting that had worked before. All of this has to
be true for half a minute. If it does not come to that within ten minutes, or if the new
version does not even start, the machine goes back to the old one, after three tries.
`gneis status` then says so and why. It does not try the same version again by itself.

```
gneis update                    look for a newer version and install it now
gneis update back               go back to the version before this one
gneis update retry              try the version again that did not work
```

After `gneis update` and `gneis update back`, the change comes with the next restart,
`systemctl reboot`. Until then, `gneis update back` also takes back an update that
waits. With `UPDATE=manual` in the settings nothing happens at night.

`/var` stays as it is in both directions. Going back does not bring back older data,
so a database that a newer module has converted stays converted.

### Make a release

```bash
make release
```

This moves Yocto, the kernel, systemd and AppArmor to the newest point releases of
their long-term branches and curl to its newest release, raises the version, builds, runs
Yocto's CVE check and all tests, and puts the result into `build/release`. `VERSION=0.2.0`
sets the version.

The databases for the CVE check take another 10 GB in `build/`. Each release downloads
them again, 0.9 GB in two files whose names start with `gitshallow_` and have `cvelistV5`
and `nvd-json-data-feeds` in them. The old ones stay in `build/downloads` until you delete
them.

It stops when a critical vulnerability is open. If the fix does not exist yet and the
release is fine without it, write the reason into `cve-exceptions`, commit it and start
again. It also stops when a patch no longer fits a newer version, and then the recipe
in `meta-gneis` needs a look.

| In `build/release` | |
|---|---|
| `VERSION/gneis-vm-VERSION.qcow2` | For new machines |
| `VERSION/*.spdx.json.gz` | The parts of the image and of each module (SBOM) |
| `VERSION/cves.txt`, `cves.json` | The vulnerabilities that are open |
| `VERSION/test-results.json` | What was tested |
| `server/` | For the update server, with the files of earlier releases |

The last step is a commit and a tag. Look at them before you push, and copy `server/`
to the update server:

```bash
rsync -rt build/release/server/ www.example.net:/srv/gneis/
```

Builds are reproducible: the same commit with the same keys gives the same images. To
see it, build a second time with `GNEIS_WORK` set to an empty directory and compare
`images/server/SHA256SUMS`.

### Replace the signing keys

Do this when somebody else may have seen the keys, or from time to time. It takes two
releases, and you need the console and the recovery key of each machine once.

1. `scripts/keys --next` makes a second set of keys. The next release is signed by both
   sets and accepts both.
2. Run `make release` and let all machines update to it.
3. On each machine, put the new keys into the firmware. A VM gets them by itself when
   its firmware starts with an empty list of keys. On the Proxmox host, with your own
   VM number and storage:

   ```bash
   qm shutdown 120 && qm set 120 --delete efidisk0 && qm set 120 --efidisk0 local-lvm:1,efitype=4m,pre-enrolled-keys=0
   ```

   ```bash
   qm start 120 && qm terminal 120
   ```

   Proxmox keeps the old EFI disk as an unused disk of the VM. You can remove it when the
   machine runs again.

   The TPM gives the key of the disk only to a machine with the firmware keys from
   before, so the console asks for the recovery key. After that:

   ```bash
   gneis disk enroll-tpm
   ```

4. `scripts/keys --switch` puts the second set in the place of the first. The next
   release is signed by the new keys only. A machine that you forgot cannot start it
   and stays on the version before.

The old set is then in a directory with the date. Keep it until every machine runs the
new version.

## Work on it

```bash
make hooks
```

This installs a check that keeps keys and passwords out of commits. `make lint`,
`make test-host` and `make parse` are fast and run in GitHub Actions as well.
