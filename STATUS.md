# Status

Last change: 24.12.2026

| Stage | State | Commit |
|---|---|---|
| 1 `vm` image, network, SSH on request | finished | `fba90e2` |
| 2 Secure Boot, verity, encrypted `/var` | finished | `0613d56` |
| 3 Hardening | finished | `9a77ddc` |
| 4 Module system, podman | finished | `693f4ed` |
| 5 Updates and rollback | finished | `684b4fc` |
| 6 Remaining modules | finished | `990f277` |
| 7 `metal` profile and installer | finished | `a5b1982` |
| 8 Full test run and docs | finished | `ae1f6c2` |

The tags `stage-1` and so on are missing on GitHub, because the environment of
these builds may push branches only. They belong on the commits in the table.

Two corrections came after stage 8: a downloaded file with a line break in its name could
pass the check against the signed list (`deed056`), and the order of the files on the boot
partition depended on the machine that made the image (`1928537`). The results below are
from the tree with both.

## Test results

One run of `make release`, with the newest pins, built the images and ran all tests on them.
Only `make parse` ran after it:

| Test | Result | Date |
|---|---|---|
| Every package, program, service and kernel option of the images and modules passes `check-image` | pass | 24.12.2026 |
| Yocto's CVE check of all images and modules with the databases of 23.12.2026: the only open hole with a score of 9.0 or more is in `cve-exceptions` | pass | 24.12.2026 |
| `make test`: all 25 scenarios, 317 checks pass, 1 skipped | pass | 24.12.2026 |
| `make lint` | pass | 24.12.2026 |
| `make test-host`: secret scan, force push, 254 cases for the settings parser, 28 for updates, CVE report | pass | 24.12.2026 |
| `make parse`: no recipe of the layers fails | pass | 24.12.2026 |

The skipped check is the TCP port scan over IPv6, because the test machine has no
IPv6. The same machine has no KVM either, so QEMU emulated the processor.

Tried by hand, because it takes more than one build:

| Test | Result | Date |
|---|---|---|
| New signing keys, the way `README.md` describes it: a VM takes both releases, and one that was forgotten stays on the version before | pass | 23.12.2026 |
| A new module, made with the guide in `README.md` | pass | 23.12.2026 |
| A module file with one changed byte, tried for each of its blocks: the system refuses every one | pass | 23.12.2026 |
| Everything compiled a second time in another directory: the image of the VM, the image of the USB stick and all 14 files for the update server are the same, bit for bit | pass | 24.12.2026 |
| Two releases, one after the other: a VM with two modules goes from 0.1.0 to 0.1.1, gets the modules that fit, and goes back | pass | 24.12.2026 |
| Podman without root in the place of Docker: `make keys` and the scenario `console` | pass | 23.12.2026 |

## Measured sizes of the `vm` image

| | Stage 1 | Stage 2 | Stage 3 | Stage 4 | Stages 5 to 7 | Stage 8 | Target |
|---|---|---|---|---|---|---|---|
| Disk image, raw | 89.0 MB | 90.0 MB | 90.0 MB | 90.0 MB | 90.0 MB | 90.0 MB | under 150 MB |
| Disk image, qcow2 | 21.3 MB | 21.4 MB | 21.6 MB | 22.6 MB | 22.6 MB | 22.6 MB | |
| Root file system, compressed | 13.9 MB | 14.8 MB | 15.0 MB | 16.0 MB | 16.1 MB | 16.1 MB | |
| Boot image (kernel) | 6.1 MB | 6.1 MB | 6.1 MB | 6.1 MB | 6.1 MB | 6.1 MB | |
| RAM in use when idle | 53 MB | 51 MB | 53 MB | 54 MB | 54 MB | 54 MB | under 100 MB |

One MB is 1024 × 1024 bytes. At the first start the system adds a second pair of root
partitions (49 MB) for updates, and `/var` takes the rest of the disk.

The RAM is that of a VM with 512 MB. With 1 GB it is 59 MB. Before stage 8 it was 119 MB
there, because the kernel kept memory free for huge pages of 2 MB, which are off now.

| Module | Size of the file | More RAM in use, measured in two runs |
|---|---|---|
| `docker` | 52.7 MB | 58 and 64 MB without a container |
| `k3s` | 91.4 MB | 374 and 418 MB with its own pods |
| `nginx` | 1.7 MB | 7 MB |
| `podman` | 24.4 MB | 16 and 5 MB without a container |
| `postgresql` | 8.3 MB | 45 and 41 MB |
| `unbound` | 1.6 MB | 5 and 6 MB |
| `wireguard` | 1.4 MB | 2 and 6 MB |
| `example`, only for the tests | 1.1 MB | |

## Measured sizes for physical machines

| | |
|---|---|
| Image of the USB stick, raw | 96.5 MB |
| Root file system, compressed | 19.1 MB |
| Boot image (kernel and microcode) | 19.9 MB |
| RAM in use when idle, with 1 GB | 63 MB |

## Open vulnerabilities

The CVE report of this release has 122 open entries, from databases of 23.12.2026. One is
critical and has a line in `cve-exceptions`: it is in the applet `tftpd` of busybox, which is
not built. I read the other 65 that are not about Linux, and each one is about code that is
not built or a situation that Gneis does not have, such as setuid programs, GSSAPI, rare
character sets or the swarm mode of Docker.

56 entries are for Linux: 12 high, 10 medium and 34 that nobody has rated yet. The CVE List
names no fix in the series 6.18 for any of them. I compared them with the configuration of the
kernels: 20 are in parts that are not built, 5 need a situation that Gneis does not have, 3
are stopped by the firewall, and 15 need the right to load BPF programs, which only root has.
The other 13 need a program that already runs on the machine, the host of the VM, or a network
card with the driver `ice` or `mlx5`.

## Next step

The owner makes the keys and the first release on their own PC, with `make keys` and
`make release`. The images of this test run were signed with keys that nobody should trust.

## Known problems

- The images have not run on a Proxmox host or on a physical machine, only in plain QEMU
  with the same virtual hardware. The tests have never run with KVM, where their time limits
  are a quarter as long.
- All builds ran with Docker. With Podman (rootless, 4.9.3) only `make keys` and one test
  scenario were tried.
- The licence of the project is open. The own recipes say `CLOSED` until the owner
  chooses one.
