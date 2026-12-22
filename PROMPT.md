# Build Gneis

Build me a minimal, hardened, read-only Linux server OS called "Gneis", built
from source with Yocto. Work autonomously. If something is unclear, choose the
more secure option, then the smaller one, and record it in DECISIONS.md.

## Settings

- Name: Gneis. Use `gneis` for the OS ID, command, layer (`meta-gneis`), image
  names and default hostname.
- Repository: https://github.com/Lukas0923xcv/linux.git (empty, default branch
  `main`)
- Yocto: the current LTS release, only maintained layers, all revisions pinned
- Targets: x86_64 UEFI only, as Proxmox VMs (OVMF, q35, virtio, vTPM 2.0) and as
  physical servers
- systemd and glibc
- Time zone Europe/Zurich, locale C.UTF-8, console keymap Swiss German
- Admin access: SSH key only, one admin
- Build machine: my Linux PC with KVM. Run the build in a container (kas) so it
  doesn't depend on my distro.

## Goals, in this order when they conflict

1. As secure as possible
2. As lightweight as possible: every package needs a reason to exist

Reuse existing recipes. Don't write your own crypto, init system or update
protocol. Check that every option exists in the versions you actually use.

## Repository rules

- Clone the repo and work in it. Save this prompt as `PROMPT.md` in the first
  commit.
- Commit in small, specific steps. After each stage passes its tests, push to
  `main` and tag it (`stage-1`, `stage-2` and so on). Never force-push.
- Never commit private keys, credentials, build output, downloads, sstate cache
  or images. Set up `.gitignore` and a secret scan before the first push.
- GitHub Actions only runs linting, recipe parsing and the secret scan. Full
  builds, signing and VM tests run on my PC, so no signing key is ever stored in
  GitHub.
- Keep `STATUS.md` current: finished stages, test results, next step, known
  problems. If you start in a new session, read it first and continue there.

## Base image

- Boots, gets network, accepts SSH, installs modules, updates itself. Nothing
  else.
- Two hardware profiles with the same userland:
  - `vm`: virtio drivers only, no firmware blobs
  - `metal`: common server and desktop NICs, SATA, NVMe, USB keyboard, Intel and
    AMD microcode, only the firmware these drivers need
- Targets: `vm` under 150 MB on disk and 100 MB RAM idle. If you miss a target,
  report the real number and the cause.
- No compiler, Python, Perl, package manager, sudo or mail server. Document every
  exception forced by a hard dependency.
- `PACKAGES.md` lists every package with one line on why it is there

## Modules

- Optional software ships as signed, dm-verity protected systemd-sysext images.
  The base refuses unsigned or modified ones.
- Build these: podman (with Quadlet), docker, k3s, nginx, postgresql, wireguard,
  unbound
- A small command, `gneis module add|remove|list`, downloads, verifies and
  activates them. Nothing is preinstalled.
- Each module carries its own sandboxed systemd units, firewall rules, sysctls
  and kernel modules. If it needs weaker settings than the base, apply them only
  while it is installed, show them before activation, and list them in
  SECURITY.md.
- Modules are versioned with the base. An update must fetch matching versions
  before it switches over.
- Document how I add a new module, with a template

## Boot and storage

- systemd-boot, signed unified kernel images, Secure Boot with my own keys
- Read-only root protected by dm-verity, root hash inside the signed image
- A/B root partitions
- Separate `/var`, created on first boot, LUKS2 encrypted, unlocked by the TPM,
  with a recovery key shown once. Without a TPM, require a passphrase at boot.
  Never fall back to unencrypted.
- Mount `/var` nodev and nosuid, and noexec where the installed modules allow it
- Kernel lockdown and enforced module signatures
- No emergency shell or editable kernel command line without authentication

## Hardening

- Hardened kernel config and compiler flags, checked with
  kernel-hardening-checker
- Zero setuid and setgid binaries in the base
- SSH: ed25519 or ed25519-sk keys only, no passwords, no forwarding. Root login
  by key only, restricted to a management subnet. This is deliberate: no sudo or
  polkit in the image.
- nftables for IPv4 and IPv6: default drop inbound, forwarded and outbound, with
  explicit exceptions for DNS, NTP, updates and what a module declares. Container
  and Kubernetes networking must not open ports silently.
- AppArmor enforcing, hardened sysctls, core dumps off, unprivileged user
  namespaces and unprivileged BPF disabled
- Every service sandboxed, checked with `systemd-analyze security`
- Persistent journal with a size limit, optional forwarding to a log server

## Installation and configuration

- Proxmox: qcow2 image. Hostname, static IP, SSH key and management subnet come
  from systemd credentials passed in by Proxmox.
- Physical: a bootable USB installer that reads the same settings from a file on
  the stick. It shows disk model, size and serial number, and only erases a disk
  after I type its serial number.
- System configuration changes persist across updates in one documented place
- No default passwords, and no keys or secrets in the image or repo
- If the SSH key is missing, stay locked and print a clear console message

## Updates

- systemd-sysupdate pulls signed base images and modules from an HTTPS server I
  host. The URL is a setting.
- Unsigned, tampered or older versions are rejected
- Boot counting plus a health check, automatic rollback after a failed boot
- One command moves to the latest LTS point release, runs Yocto's CVE check,
  builds, tests and creates the release. Fail on known critical CVEs unless there
  is a written exception.
- Each release includes an SBOM and the CVE report. Builds are reproducible.

## Keys

- A script generates all signing keys outside the repo with strict permissions
- Use throwaway keys for tests. Never print private keys.

## Tests, automated in QEMU with OVMF and swtpm

- Boots with Secure Boot on, a modified kernel image is refused
- A modified root partition or module fails verification
- Password login fails, key login works, a port scan finds only SSH
- No setuid or setgid files, no writable system paths
- Every module installs, starts a sample workload, survives a reboot and removes
  without leftovers. k3s reaches Ready and runs a pod.
- A good update works, a tampered one is rejected, a broken one rolls back
- `/var` survives updates and unlocks through the TPM
- The installer works on an empty virtual disk and refuses a wrong serial number
- Size and idle RAM are measured

## Safety

- Work only in the project directory and local test VMs. Never write to physical
  disks, my bootloader or my firmware, and don't touch my Proxmox host.
- Don't change GitHub settings or any other repository
- Never weaken a security setting just to make a test pass

## Deliver

- The repo with the Yocto layer, kas config, scripts, tests and a Makefile
  (`keys`, `build`, `test`, `release`)
- Locally: qcow2 image, USB installer image and the signed modules
- `README.md`: build, exact `qm` commands, physical install, first boot, modules,
  updating, recovery, key rotation
- `SECURITY.md`: threat model and known limits, including that whoever controls
  the Proxmox host can reach a VM's vTPM and memory, and that `metal` hardware is
  untested until I run it

## Stages

1. `vm` image that boots and accepts SSH
2. Secure Boot, verity, encrypted `/var`
3. Hardening
4. Module system with podman as the first module
5. Updates and rollback
6. Remaining modules, k3s last
7. `metal` profile and installer
8. Full test run and docs

Run the tests before moving to the next stage. At the end, report which tests
passed or failed, the measured sizes, and anything unfinished. Don't claim
something works unless you ran it.
