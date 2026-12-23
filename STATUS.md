# Status

Last change: 23.12.2026

| Stage | State | Commit |
|---|---|---|
| 1 `vm` image, network, SSH on request | finished | `fba90e2` |
| 2 Secure Boot, verity, encrypted `/var` | finished | `0613d56` |
| 3 Hardening | finished | `9a77ddc` |
| 4 Module system, podman | finished | `693f4ed` |
| 5 Updates and rollback | in progress | |
| 6 Remaining modules | in progress | |
| 7 `metal` profile and installer | in progress | |
| 8 Full test run and docs | open | |

The tags `stage-1` and so on are missing on GitHub, because the environment of
these builds may push branches only. They belong on the commits in the table.

## Test results

| Test | Result | Date |
|---|---|---|
| `make build`: every package, program, service and kernel option of the image and of both modules passes `check-image` | pass | 23.12.2026 |
| `make test` with this image: 128 checks pass, 1 skipped | pass | 23.12.2026 |
| The same input assembled twice gives the same image, bit for bit | pass | 23.12.2026 |
| `make lint` | pass | 23.12.2026 |
| `make test-host`: the secret scan finds planted keys, the hook refuses a force push, 235 cases for the settings parser | pass | 23.12.2026 |
| `make parse`: no recipe of the layers fails | pass | 23.12.2026 |

The skipped check is the TCP port scan over IPv6, because the test machine has no
IPv6. The same machine has no KVM either, so QEMU emulated the processor.

## Measured sizes of the `vm` image

| | Stage 1 | Stage 2 | Stage 3 | Stage 4 | Target |
|---|---|---|---|---|---|
| Disk image, raw | 89.0 MB | 90.0 MB | 90.0 MB | 90.0 MB | under 150 MB |
| Disk image, qcow2 | 21.3 MB | 21.4 MB | 21.6 MB | 22.6 MB | |
| Root file system, compressed | 13.9 MB | 14.8 MB | 15.0 MB | 16.0 MB | |
| Boot image (kernel) | 6.1 MB | 6.1 MB | 6.1 MB | 6.1 MB | |
| RAM in use when idle | 53 MB | 51 MB | 53 MB | 54 MB | under 100 MB |

One MB is 1024 × 1024 bytes. At the first start the system adds a second pair of root
partitions (49 MB) for updates, and `/var` takes the rest of the disk.

| Module | Size of the file | RAM in use |
|---|---|---|
| `podman` | 24.3 MB | 130 MB for the whole system without a container |
| `example`, only for the tests | 1.1 MB | |

## Next step

Stage 5: the updates are written, and their tests passed on images that already had
parts of the later stages in them. They are repeated before the stage gets into this
branch.

## Known problems

- The image has not run on a Proxmox host, only in plain QEMU with the same
  virtual hardware.
- The licence of the project is open. The own recipes say `CLOSED` until the owner
  chooses one.
