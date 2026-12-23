# Status

Last change: 23.12.2026

| Stage | State | Commit |
|---|---|---|
| 1 `vm` image, network, SSH on request | finished | `fba90e2` |
| 2 Secure Boot, verity, encrypted `/var` | finished | `0613d56` |
| 3 Hardening | finished | `9a77ddc` |
| 4 Module system, podman | finished | `693f4ed` |
| 5 Updates and rollback | finished | `684b4fc` |
| 6 Remaining modules | finished | `990f277` |
| 7 `metal` profile and installer | finished | `a5b1982` |
| 8 Full test run and docs | open | |

The tags `stage-1` and so on are missing on GitHub, because the environment of
these builds may push branches only. They belong on the commits in the table.

## Test results

Stages 5 to 7 were built and tested together. The images of these tests had the updates,
all modules and the parts for physical machines in them.

| Test | Result | Date |
|---|---|---|
| `make build`: every package, program, service and kernel option of the images and modules passes `check-image` | pass | 23.12.2026 |
| `make test`: all 25 scenarios, 304 checks pass, 1 skipped | pass | 23.12.2026 |
| The same input assembled twice gives the same images and modules, bit for bit | pass | 23.12.2026 |
| The `vm` image, its kernel, boot loader and kernel modules, built again in another directory: no difference | pass | 23.12.2026 |
| Yocto's CVE check of all images and modules with the databases of 23.12.2026: the only open hole with a score of 9.0 or more is in `cve-exceptions` | pass | 23.12.2026 |
| `make lint` | pass | 23.12.2026 |
| `make test-host`: secret scan, force push, 254 cases for the settings parser, 28 for updates, CVE report | pass | 23.12.2026 |
| `make parse`: no recipe of the layers fails | pass | 23.12.2026 |

The scenarios ran in seven runs on four builds of the same day. Whatever changed between
these builds was tested again afterwards. Stage 8 repeats all of them on one build.

The skipped check is the TCP port scan over IPv6, because the test machine has no
IPv6. The same machine has no KVM either, so QEMU emulated the processor.

## Measured sizes of the `vm` image

| | Stage 1 | Stage 2 | Stage 3 | Stage 4 | Stages 5 to 7 | Target |
|---|---|---|---|---|---|---|
| Disk image, raw | 89.0 MB | 90.0 MB | 90.0 MB | 90.0 MB | 90.0 MB | under 150 MB |
| Disk image, qcow2 | 21.3 MB | 21.4 MB | 21.6 MB | 22.6 MB | 22.6 MB | |
| Root file system, compressed | 13.9 MB | 14.8 MB | 15.0 MB | 16.0 MB | 16.1 MB | |
| Boot image (kernel) | 6.1 MB | 6.1 MB | 6.1 MB | 6.1 MB | 6.1 MB | |
| RAM in use when idle | 53 MB | 51 MB | 53 MB | 54 MB | 54 MB | under 100 MB |

One MB is 1024 × 1024 bytes. At the first start the system adds a second pair of root
partitions (49 MB) for updates, and `/var` takes the rest of the disk.

The RAM is that of a VM with 512 MB. With 1 GB it was 119 MB. Above 512 MB the kernel keeps
33 MB free, so that it can make huge pages of 2 MB, and counts less of the file cache as
available. Stage 8 turns huge pages off.

| Module | Size of the file | More RAM in use |
|---|---|---|
| `docker` | 52.7 MB | 54 MB without a container |
| `k3s` | 91.4 MB | 415 MB with its own pods |
| `nginx` | 1.7 MB | 9 MB |
| `podman` | 24.4 MB | the whole system has 129 MB in use without a container |
| `postgresql` | 8.3 MB | 40 MB |
| `unbound` | 1.6 MB | 6 MB |
| `wireguard` | 1.4 MB | 5 MB |
| `example`, only for the tests | 1.1 MB | |

## Measured sizes for physical machines

| | |
|---|---|
| Image of the USB stick, raw | 96.6 MB |
| Root file system, compressed | 19.1 MB |
| Boot image (kernel and microcode) | 20.0 MB |
| RAM in use when idle | 122 MB of 1 GB, see above |

## Next step

Stage 8: one run of `make release` with the newest pins and all tests, the way to new signing
keys, and a second build in another place to compare the files.

## Known problems

- The images have not run on a Proxmox host or on a physical machine, only in plain QEMU
  with the same virtual hardware.
- `make release` has not run as a whole yet, only its steps one by one.
- The way to new signing keys has not been tried on a machine.
- The licence of the project is open. The own recipes say `CLOSED` until the owner
  chooses one.
