# Security

What Gneis protects against, what it does not, and every place where it is weaker
than the usual recommendation.

## Threat model

| Who | What stops them | What is left |
|---|---|---|
| Someone on the network | No port is open until the admin opens one. SSH takes ed25519 keys only, from one subnet | Bugs in the network code of the kernel and in programs that listen. NTP and DNS answers can be forged |
| Someone who controls a service | Its sandbox and its AppArmor profile. It reaches only the addresses and ports it needs, and starts no program from a writable place | A bug in the kernel leads to root |
| Someone who controls the update server | The list of files is signed with the update key, the boot image with a Secure Boot key and each module with the module key. Older versions are refused. The download runs without rights | They can hold back new versions |
| Someone who is root for a while | The operating system is read-only, every block is checked, and the kernel loads only signed modules. After a restart all programs are the original ones | Everything on `/var`: settings, SSH keys, data. They can add their own SSH key to the settings |
| Someone who steals the disk | `/var` is encrypted. The key is in the TPM of the machine | How much data there is |
| Someone who steals the whole machine | It starts signed software only and shows a login prompt | The TPM gives the key to this software, so a hole in a signed version opens the data |
| Someone who controls the Proxmox host | Nothing | Everything |

The recovery key and the signing keys are outside of this table. Whoever has the
recovery key can read the disk. Whoever has the signing keys can make a Gneis that
your machines accept.

## Known limits

### The Proxmox host

Root on the Proxmox host can read the memory of a VM, copy the state of its vTPM
and start a copy of the machine. This opens the encrypted disk. The host also
passes in the settings, and new ones replace the old ones at the next start. Its
admin can therefore give themselves SSH access as root. Gneis protects a VM
against theft of its disk or its backups, as long as the vTPM state is not in the
same backup. With `vzdump` it is: the volume `tpmstate0` is part of a backup, so
encrypt the backups as well.

The option `-smbios` of a running VM is visible to every user on the host who can
see its processes. The settings contain the password hash of the console, no
other secret.

### Physical hardware

The image for physical machines and the installer have only run in QEMU. Nobody has
tried them on real hardware yet, and the following can only show there:

- Secure Boot takes the keys of Gneis alone, and they are RSA-4096. A few firmwares only
  support RSA-2048. The keys of Microsoft are missing, so a graphics or network card
  with firmware signed by Microsoft may show nothing before the kernel starts.
- The kernel stops all devices from writing to the memory while it takes over from the
  firmware, and the IOMMU limits them after that. Some hardware does not start like
  this. The options are part of the signed boot image, so turning one off takes a new
  build.

What the design leaves open:

- `gneis.conf` with the hash of the console password is not protected on the stick, nor
  on the disk between the installation and the first start. After that it is encrypted,
  and the copy on the boot partition is overwritten. An SSD can keep the old content of
  a block that was overwritten.
- Whoever stands in front of the machine can change its firmware settings, unless they
  have a password. Without Secure Boot the TPM does not give out the key of the disk,
  but the machine starts any other system.
- systemd encrypts what it exchanges with the TPM. That stops someone who only listens
  on the wires of a separate TPM chip. A device that takes the place of the chip was not
  looked at.
- The machine ID comes from the firmware. Cheap boards can have the same one as others of
  their kind. The machines then look the same to a DHCPv6 server.

### Older versions of Gneis

An old signed boot image unlocks the disk as well as the current one. Someone who
can write to the boot partition can go back to a version with a known hole. This
takes the disk or the machine itself, not only the network.

The version before the current one stays on the disk for the way back. Someone at the
console can press a key at the start, choose it in the menu and make it the one that
always starts. `gneis status` shows which version runs. To shut out old versions,
replace the signing keys as described in `README.md`.

### Updates

The signed list of the update server has no date after which it is invalid. Someone who
controls the server, or the connection together with a certificate that the machine
trusts, can show an old list and keep a hole open. `gneis status` says when the machine
last looked. It does not say what the newest version is.

There is one boot loader for both versions on the disk. If the power fails in the moment
when its new file gets its name, the machine may not start, and the disk has to be
repaired from outside. The new file is complete and on the disk before that.

A kernel that hangs before systemd runs is not noticed by anything. After a reset by
hand, the machine goes back to the old version by itself.

Going back to the old version brings back the programs and the modules, not the data. A
new version of a module that has converted its data may leave the old one unable to read
them.

### The CVE check

`make release` runs the CVE check of Yocto. It compares the version of each recipe with
two public databases. It does not look at what a program brings along inside, for
example the Go libraries in `podman`, or the Rust ones in `netavark`. Vulnerabilities
that nobody has rated yet are in the report, but do not stop a release.

### Changes to the encrypted disk

The encryption hides the data and does not prove that nobody changed it. Someone
with access to the disk can put back an older copy of `/var` or damage single
blocks, without knowing what is in them. The root file system does not have this
problem, dm-verity finds every change.

### Time and names

NTP and DNS are neither encrypted nor signed. Someone between the machine and
its servers can set the clock or answer with wrong addresses. The connections to
the log server and the update server use HTTPS and do not trust an address alone. A
wrong clock can still make an expired certificate look valid.

### Root

There is one admin, and the admin is root. The login programs, the listening part
of `sshd` and the shell have no sandbox and no AppArmor profile. Scripts for the
shell can be run from `/var`, because `noexec` only holds back programs.

### Denial of service

The kernel restarts after an internal error, and after 100 warnings. Someone who
can trigger one on purpose can keep the system restarting. This is preferred over
running on with damaged memory.

## Exceptions from recommendations

`make build` compares the kernel with `kernel-hardening-checker` and the services
with `systemd-analyze security`. It stops when something is worse than this list.

### Kernel

| Recommended | In Gneis | Reason |
|---|---|---|
| `CFI_CLANG` | off | Only exists for Clang, and Yocto builds the kernel with GCC |
| `MODULES` off, `modules_disabled` | on, signed | Containers and hardware need modules. The kernel refuses every module that the owner did not sign |
| `MODULE_SIG_ALL` | off | Modules are signed after the build, because the build never sees the key. `MODULE_SIG_FORCE` is on |
| `FB`, `VT` off | on | The console on a screen, for the login without a network |
| `USER_NS` off | on | Containers need it. `user.max_user_namespaces` is 0 as long as no module changes that |
| `BPF_SYSCALL` off | on | systemd limits the devices of a service with it. Only root may use it, and JIT hardening is on |
| `nosmt` | `mitigations=auto,nosmt` | Turns hyper-threading off only where the processor leaks data between threads |
| `LSM_MMAP_MIN_ADDR` | not there | Only exists with SELinux. `DEFAULT_MMAP_MIN_ADDR` has the recommended value |

### Services

The limit is 4.5 on a scale where 10 is open. `getty@`, `serial-getty@` and
`sshd@` are not rated, because they start the shell of the admin. `docker.service` and
`k3s.service` have a limit of 6.0, see the modules docker and k3s below.

### Programs

Every program is built with protection of its control flow (Intel CET), except
those in Go and Rust, whose compilers cannot do it: `podman`, `quadlet`, `netavark`
and `aardvark-dns`, `docker`, `dockerd`, `containerd`, `containerd-shim-runc-v2`, `runc`,
`k3s` and its network plugins `cni`. Both languages check the borders of memory
themselves.

### systemd

Two patches change its behaviour, both towards more security: the boot stub
ignores kernel options that a host passes in, and no program starts from `/run`
or `/dev/shm`.

## Modules

A module can only bring files that are signed with the module key. What it changes
about the base ends when it is removed, and `gneis module add` shows it before that.

The modules nginx, postgresql, unbound and wireguard change no setting of the base.
nginx opens ports 80 and 443 and wireguard UDP port 51820 for everyone. postgresql and
unbound are closed until you open them. Whoever has the password of a database can do
in it what its role allows, so give an application a role of its own.

### podman

| Setting | Reason | What is left |
|---|---|---|
| `net.ipv4.ip_forward=1`, `net.ipv6.conf.all.forwarding=1` | Packets have to pass between the network and the containers | The firewall drops everything between them that no rule allows |
| `user.max_user_namespaces=1024` | Each container gets user IDs of its own | Only root can use it in practice: the AppArmor profile of the containers and the sandbox of every service forbid new user namespaces |

A few more things are different from the base:

- `podman` itself runs as root and is not confined. It is started by the admin or by
  systemd, never by a request from the network. The programs in a container are
  confined by AppArmor, a filter for system calls and their user namespace.
- Programs from container images start, although no program starts from anywhere
  else on `/var`. Who may bring an image is decided by `podman image trust`. Programs
  in volumes do not start.
- Root can start a container with any rights, for example with `--privileged`. The
  defaults only protect those who use them.
- Containers in the same network of podman reach each other. The firewall is only
  between them and everything else.

### docker

The settings are the same as for podman, for the same reasons. Other than podman,
docker has a service that always runs:

- `dockerd` runs as root and takes commands over `/run/docker.sock`. Whoever can
  write to this socket is as good as root. Only root can, so do not pass it into a
  container.
- `docker.service` has a wider sandbox than all other services, with an exposure of up
  to 6.0. Containers inherit what it may not do, and they need a fresh `/proc`,
  namespaces and programs that change the user. It cannot load kernel modules, change
  the clock, open a disk or the TPM, ask systemd for anything, or see the settings and
  data of the rest of the system. That also holds for a container with `--privileged`.
- AppArmor does not confine `dockerd`, `containerd` and `runc`: a confined daemon could
  not start containers with `no-new-privileges` under a profile of their own. The
  containers have the profile `docker-default`, with the same rules as those of podman.
- All containers have the same range of 65536 user IDs. A program that gets out of one
  container is nobody on the system, and could still read the files of the others.
- Docker starts every image that somebody names. There is no list as for podman.

### k3s

| Setting | Reason | What is left |
|---|---|---|
| `net.ipv4.ip_forward=1`, `net.ipv6.conf.all.forwarding=1` | Packets have to pass between the network and the pods | The firewall drops everything between them that no rule allows |
| `user.max_user_namespaces=1024` | A pod with `hostUsers: false` gets user IDs of its own | As for podman |
| `vm.overcommit_memory=1` | The kubelet does not start with another value | The kernel gives out more memory than there is, also for a request that makes no sense. Pods should have limits, and a process that goes over its limit is killed |

- `k3s` runs as root and answers on port 6443. Only pods reach this port until you open
  it, and it wants a certificate or a token. Whoever has `/etc/rancher/k3s/k3s.yaml`, or
  may start a pod in `kube-system` or in a namespace with the label `privileged`, has the
  rights of the service.
- `k3s.service` has a wider sandbox than other services, like docker, with an exposure of
  up to 6.0. Pods inherit what it may not do. It cannot load kernel modules, change the
  clock, open a disk or the TPM, ask systemd for anything, or see the settings and data
  of the rest of the system.
- AppArmor does not confine `k3s` and `runc`, for the same reason as with docker. The pods
  have a profile with the same rules as podman, and a filter for system calls. Programs
  start from their image and from volumes in memory, not from other volumes.
- The rules `restricted` hold in every namespace except `kube-system`. They forbid root in
  a container. User IDs of their own are a wish of each pod: without `hostUsers: false`,
  user 1000 in a container is user 1000 of the system, who owns nothing here.
- Kubernetes starts every image that somebody with access names. The images that k3s
  itself starts are fixed by their checksums.
- Until a NetworkPolicy says something else, all pods reach each other and the API.
- Secrets are encrypted in the database. The key lies next to it, so this only protects
  a copy of the database alone.
