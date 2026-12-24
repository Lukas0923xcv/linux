# Gneis

A minimal, read-only Linux for servers, built from source with Yocto 6.0. It runs
as a virtual machine on Proxmox VE or on a physical machine. The base system has
a firewall, SSH that is off until you turn it on, and no package manager.

Secure Boot with your own keys, a verified root file system and an encrypted disk
are part of every machine.

`STATUS.md` says what was tested and what was not, `DECISIONS.md` why things are the
way they are, `SECURITY.md` what it protects against and what not, `PACKAGES.md` what is
in the images, and `PROMPT.md` what was asked for.

## Build

You need a Linux PC with x86-64, `git`, `make` and Docker or Podman. The compiler
and everything else runs in containers with fixed versions. The first build takes about
12 hours of processor time, which all cores share, and about 35 GB in `build/`.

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

The result is in `build/images`: `gneis-vm-0.1.0.qcow2` for a virtual machine, the same
as a raw image, and `gneis-installer-0.1.0.raw` for the USB stick that installs Gneis on
a physical machine. `GNEIS_WORK` sets another place than `build/`.

`make test` boots the images in QEMU and tests them from the outside. Without access to
`/dev/kvm`, QEMU emulates the processor, and that takes about an hour and a half on 4 cores.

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

## Install it on a physical machine

The image for physical machines has the same programs and modules as the one for VMs.
Its kernel has the drivers for common hardware, the microcode for processors of Intel
and AMD, and the firmware that the network cards below need. The tests install it in
QEMU, on SATA and NVMe disks. No real machine has run it yet.

The machine needs:

- an Intel or AMD processor with x86-64-v2
- UEFI firmware where you can delete the Secure Boot keys
- a SATA or NVMe disk with at least 2 GB. RAID and SAS controllers have no driver
- a network card from the list below
- a screen and a USB keyboard, or a serial console on the first port with 115200 baud
- a TPM 2.0. Without one, somebody types a passphrase at every start

Write the stick on your PC. Everything on it is lost. The first command shows its name,
which goes into the second one in the place of `sdX`:

```bash
lsblk --nodeps -o NAME,MODEL,SIZE,TRAN
```

```bash
sudo dd if=build/images/gneis-installer-0.1.0.raw of=/dev/sdX bs=4M conv=fsync status=progress
```

1. Take the stick out and put it in again. A small partition named `GNEIS` appears, on
   Windows as well. Fill in the file `gneis.conf` on it, with the same settings as for
   a VM. If the machine has more than one network card, `INTERFACE` can be the MAC
   address of the one to use.
2. In the firmware of the machine, turn on the TPM, set the SATA controller to AHCI, turn
   off the compatibility mode (CSM) and delete all Secure Boot keys. Many call the state
   after that the setup mode.
3. Start from the stick. In the menu, choose `Enroll Secure Boot keys: auto`. After
   another 15 seconds the machine stores the keys of Gneis and restarts.
4. Start from the stick again. The installer shows the model, the size and the serial
   number of each disk. Type the serial number of the one to erase. Before that it
   changes nothing.
5. Restart, and take the stick out. The rest is the same as the [first start of a
   VM](#first-start).
6. Delete `gneis.conf` from the stick. It has the hash of your password in it.

From step 3 on, the firmware starts nothing but Gneis. A graphics or network card with
firmware of its own, which Microsoft signed, may stay dark until the kernel runs. If the
machine then has no picture at all, or to use it for something else, restore the
factory keys in its firmware.

### Network cards

| Cards | Driver |
|---|---|
| Intel 82571 to 82574, 82583, and those on boards with a chipset of Intel (up to I219) | `e1000e` |
| Intel 82575, 82576, 82580, I210, I211, I350, I354 | `igb` |
| Intel I220, I221, I225, I226 | `igc` |
| Intel 82598, 82599, X540, X550, E610 | `ixgbe` |
| Intel X710, XL710, XXV710, X722 | `i40e` |
| Intel E810, E822, E823, E825, E830, E835 | `ice` |
| Realtek RTL8101 to RTL8106, RTL8110, RTL8111, RTL8117, RTL8125 to RTL8127, RTL8168, RTL8169, RTL8411 | `r8169` |
| Broadcom BCM57xx with 1 Gbit/s, but not the families BCM5785 and BCM57780 | `tg3` |
| Broadcom BCM57710 to BCM57712, BCM57800, BCM57810, BCM57811, BCM57840 | `bnx2x` |
| Broadcom BCM573xx, BCM574xx, BCM575xx, BCM576xx | `bnxt_en` |
| Mellanox and NVIDIA ConnectX-4 and later | `mlx5_core` |
| Aquantia and Marvell AQC100 to AQC116 | `atlantic` |

There is no driver for wireless cards and for cards at USB.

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
| `docker` | Containers for software that needs docker itself |
| `k3s` | Kubernetes on this one machine |
| `nginx` | Web server and reverse proxy |
| `podman` | Containers, started by hand or by systemd (Quadlet) |
| `postgresql` | Database server |
| `unbound` | DNS server for your network |
| `wireguard` | Encrypted tunnels to other machines |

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

### docker

For software that needs the docker command or its socket. Otherwise take podman: it
has no service that runs all the time with the rights of root, and it only starts
images that you allowed. Docker has no such list, so name the registry and the tag
exactly. This downloads an image and starts it, now and with the system:

```bash
gneis port open 443/tcp --to any
```

```bash
docker network create web
```

```bash
docker run -d --name web --network web --restart unless-stopped -p 8080:80 docker.io/library/nginx:stable
```

As with podman, a published port is closed until you open it with `gneis port open
8080/tcp --from SUBNET`, and a container that has to connect to others needs a rule
with `--containers`. Use networks of your own, like `web` above. Containers in them
find each other by name, and the system answers their questions about other names. On
the network `bridge`, which docker takes without `--network`, each container asks the
DNS server itself and needs `gneis port open 53/udp --to DNS-SERVER --containers`.
Containers in different networks do not reach each other, and broadcasts pass in none.

Data belongs into volumes (`-v pages:/usr/share/nginx/html`), and no program starts from
there. Of the system, docker only sees `/etc/gneis/docker`. Put files for containers there
and pass them on with `-v /etc/gneis/docker/nginx.conf:/etc/nginx/nginx.conf:ro`. Root in a
container is nobody outside of it, so such a file has to be readable for everyone
(`chmod 644`).

Settings go into `/etc/gneis/docker/daemon.json`. An option that `systemctl cat
docker` shows cannot be in that file as well. `docker compose` and `docker build` with
BuildKit are not there: build images on another machine.

`--userns=host` gives a container the user IDs of the system. It also asks for the right
to make device files, which the service itself does not have, so such a container needs
`--cap-drop all` and `--cap-add` for each right that it uses.

### k3s

Kubernetes in one program, on this one machine. It needs at least 2 GB of memory. At
first it downloads the images for DNS, storage and metrics from Docker Hub, so allow that
before you install the module:

```bash
gneis port open 443/tcp --to any
```

```bash
gneis module add k3s
```

```bash
kubectl get pods --all-namespaces
```

`kubectl` works for root on the machine. To use it on another computer, open the port
for that computer, copy `/etc/rancher/k3s/k3s.yaml` there and put the address of the
machine into it. Whoever has this file can do everything in the cluster.

```bash
gneis port open 6443/tcp --from 192.168.1.10/32
```

Pods have to follow the `restricted` rules of Kubernetes, so each one says that it needs
no root and no rights:

```
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  selector:
    matchLabels: {app: web}
  template:
    metadata:
      labels: {app: web}
    spec:
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: docker.io/nginxinc/nginx-unprivileged:stable
          ports: [{containerPort: 8080}]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: [ALL]}
```

Software that cannot do without gets a namespace of its own with a label. `baseline`
allows root inside of the container, `privileged` allows everything:

```bash
kubectl label namespace NAME pod-security.kubernetes.io/enforce=baseline
```

A service of the type `NodePort` and a `hostPort` are closed until you open them with
`gneis port open 30080/tcp --from SUBNET`. Pods reach each other and find services by
name. To connect to anything else they need a rule with `--containers`, and for names
outside of the cluster `gneis port open 53/udp --to DNS-SERVER --containers`.

A PersistentVolumeClaim becomes a directory in `/var/lib/rancher/k3s/storage`. No program
starts from a volume. If one container leaves a program there for another, as some Helm
charts do, the volume has to be an `emptyDir` with `medium: Memory`.

Load balancers, Ingress and Helm charts as objects are not part of the module. Settings go
into `/etc/rancher/k3s/config.yaml`, except for the options that `systemctl cat k3s` shows,
and `/etc/rancher/k3s/registries.yaml` is for registries with a password.

### nginx

nginx starts without a site. Put each one into a file `/etc/gneis/nginx/NAME.conf`,
here with its certificate next to it:

```
server {
    listen 80;
    return 301 https://$host$request_uri;
}
server {
    listen 443 ssl;
    server_name www.example.net;
    ssl_certificate /etc/gneis/nginx/www.crt;
    ssl_certificate_key /etc/gneis/nginx/www.key;
    root /var/lib/nginx/www;
}
```

Files that you make are only readable for root. The certificate and its key can stay
like that. The pages are read without rights, so they need this:

```bash
chmod -R a+rX /var/lib/nginx
```

```bash
systemctl reload nginx
```

`reload` keeps the old configuration if there is a mistake in the new one, and
`journalctl -u nginx` shows where. Ports 80 and 443 are open to everyone while the
module is installed. To pass requests on to another machine with `proxy_pass`, open
the way there with `gneis port open 8080/tcp --to 192.168.1.20/32`.

### PostgreSQL

root on this system is the administrator and needs no password:

```bash
psql -U postgres
```

There you make an account and a database for an application:

```
create role shop login;
\password shop
create database shop owner shop;
```

At first only programs on this system can connect. For another machine, put this into
`/etc/gneis/postgresql/network.conf`:

```
listen_addresses = '*'
ssl = on
```

and this into `/etc/gneis/postgresql/access`, which has the format of `pg_hba.conf`:

```
hostssl  shop  shop  192.168.1.0/24  scram-sha-256
```

The certificate and its key belong next to them as `server.crt` and `server.key`.

```bash
systemctl restart postgresql
```

```bash
gneis port open 5432/tcp --from 192.168.1.0/24
```

A copy of the files in `/var/lib/postgresql` is no backup while the server runs. Run
this on another machine:

```bash
ssh root@SERVER pg_dumpall -U postgres >backup.sql
```

A new major version of PostgreSQL cannot read the files of the one before. If an
update brings one, the server does not start, and the system goes back to the old
version by itself. Then move your data:

1. `pg_dumpall -U postgres >/var/lib/all.sql`
2. `systemctl stop postgresql` and `mv /var/lib/postgresql/17 /var/lib/postgresql-17`,
   with the number of the old version
3. `gneis update retry` and `systemctl reboot`
4. `psql -U postgres -f /var/lib/all.sql`. It says that the role `postgres` already
   exists, and that is harmless.

Delete `/var/lib/postgresql-17` and `/var/lib/all.sql` when everything is there.

### unbound

unbound asks the servers of the DNS root itself, checks the signatures (DNSSEC) and
keeps the answers for a while. For other machines, put this into
`/etc/gneis/unbound/lan.conf`, with your own addresses:

```
server:
  interface: 192.168.1.10
  access-control: 192.168.1.0/24 allow
```

```bash
systemctl restart unbound
```

```bash
gneis port open 53/udp --from 192.168.1.0/24
```

```bash
gneis port open 53/tcp --from 192.168.1.0/24
```

With `DNS=127.0.0.1` in `gneis.conf`, this system uses it as well.

### WireGuard

This makes a key for this system and shows its public part, for the other side:

```bash
wg genkey | tee /etc/gneis/wireguard/key | wg pubkey
```

Describe the tunnel in `/etc/gneis/wireguard/wg0.netdev`, with the content of the
file `key` and the public key of the other side:

```
[NetDev]
Name=wg0
Kind=wireguard

[WireGuard]
PrivateKey=[the content of the file key]
ListenPort=51820

[WireGuardPeer]
PublicKey=[the public key of the other side]
AllowedIPs=10.9.0.2/32
```

and its address in `/etc/gneis/wireguard/wg0.network`:

```
[Match]
Name=wg0

[Network]
Address=10.9.0.1/24
```

```bash
systemctl reload gneis-wireguard
```

UDP port 51820 is open to everyone while the module is installed, and WireGuard does
not answer to a key that it does not know. What comes through the tunnel meets the
same firewall as everything else. This opens SSH for it, next to the network from
before:

```bash
gneis ssh enable --from '192.168.1.0/24 10.9.0.0/24'
```

The tunnels end at this system. It does not pass packets on to other machines.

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

   Only `about` has to be there. Remove the others if your module does not need them.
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
in `build/release/server`. It is one directory for VMs and physical machines. Copy it to
any HTTPS server and give the machines its address:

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

This moves every pinned version to the newest release of its branch: Yocto, the kernel,
firmware and microcode, systemd, OpenSSL, AppArmor, curl, Go and the programs of the modules.
Then it raises the version, builds, runs Yocto's CVE check and all tests, and puts the result
into `build/release`. `VERSION=0.2.0` sets the version.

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
| `VERSION/gneis-vm-VERSION.qcow2` | For new virtual machines |
| `VERSION/gneis-installer-VERSION.raw` | The USB stick for new physical machines |
| `VERSION/*.spdx.json.gz` | The parts of the image and of each module (SBOM) |
| `VERSION/cves.txt`, `cves.json` | The vulnerabilities that are open |
| `VERSION/test-results.json` | What was tested |
| `server/` | For the update server, with the files of earlier releases |

The last step is a commit and a tag. Look at them before you push, and copy `server/`
to the update server:

```bash
rsync -rt build/release/server/ www.example.net:/srv/gneis/
```

Each version takes about 250 MB in `server/`. A machine adds modules only in the version that
it runs. When no machine runs an old version any more, you can delete its files in both places.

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

   On a physical machine, delete the Secure Boot keys in the firmware. Then hold the space
   bar while it starts, choose `Enroll Secure Boot keys: auto` in the menu, and press
   nothing for the next 15 seconds.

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

## When something goes wrong

If the start fails, the console shows what failed and the machine starts again after a
minute. There is no shell at this point, and no way around the encryption.

### The disk does not open

The console says why and asks for the recovery key or the passphrase. After that,
this command lets the TPM open the disk again:

```bash
gneis disk enroll-tpm
```

### Nobody can log in to the new version

Hold the space bar while the machine starts. In the menu that appears, choose the older
version, log in there and run `gneis update back`, so that it stays. For a VM, the menu
is on the screen in the web interface and in `qm terminal`.

### The address, the SSH key or the password is lost

With the password you log in on the console and run `gneis edit`. A VM also takes new
settings from the Proxmox host. Change `gneis.conf` there, and run `qm shutdown 120`, the
command with `--args` [from the installation](#run-it-on-proxmox-ve) and `qm start 120`.
The new file replaces all settings of the machine, so rules from `gneis port` have to be
in it as well.

On a physical machine there is no such way, because whoever stands in front of it could
use it too. What is left is to read the data and to install it again.

### The machine does not start any more

The partition with your data is ordinary LUKS2 with ext4, so any Linux can read it with
the recovery key or the passphrase. Connect the disk to another machine or VM, and take
its name there in the place of `sdX`:

```bash
sudo cryptsetup open /dev/sdX6 gneis
```

```bash
sudo mount -o ro /dev/mapper/gneis /mnt
```

`/mnt` is then what was `/var`, and the settings are in `/mnt/lib/gneis/config`. On an
NVMe disk the partition is `/dev/nvme0n1p6`.

## Work on it

```bash
make hooks
```

This installs a check that keeps keys and passwords out of commits. `make lint`,
`make test-host` and `make parse` are fast and run in GitHub Actions as well.
