# Status

Last change: 22.12.2026

| Stage | State | Commit |
|---|---|---|
| 1 `vm` image, network, SSH on request | finished | `fba90e2` |
| 2 Secure Boot, verity, encrypted `/var` | finished | `0613d56` |
| 3 Hardening | in progress | |
| 4 Module system, podman | open | |
| 5 Updates and rollback | open | |
| 6 Remaining modules | open | |
| 7 `metal` profile and installer | open | |
| 8 Full test run and docs | open | |

The tags `stage-1` and so on are missing on GitHub, because the environment of
these builds may push branches only. They belong on the commits in the table.

## Test results

| Test | Result | Date |
|---|---|---|
| `make build`, all packages compiled from source | pass | 22.12.2026 |
| `make test` with this image: 65 checks pass, 1 skipped | pass | 22.12.2026 |
| The same input assembled twice gives the same image, bit for bit | pass | 22.12.2026 |
| `make lint` | pass | 22.12.2026 |
| `make test-host`: the secret scan finds planted keys, the hook refuses a force push, 146 cases for the settings parser | pass | 22.12.2026 |
| `make parse`: no recipe of the layers fails | pass | 22.12.2026 |

The skipped check is the TCP port scan over IPv6, because the test machine has no
IPv6. The same machine has no KVM either, so QEMU emulated the processor.

## Measured sizes of the `vm` image

| | Stage 1 | Stage 2 | Target |
|---|---|---|---|
| Disk image, raw | 89.0 MB | 90.0 MB | under 150 MB |
| Disk image, qcow2 | 21.3 MB | 21.4 MB | |
| Root file system, compressed | 13.9 MB | 14.8 MB | |
| Boot image (kernel) | 6.1 MB | 6.1 MB | |
| RAM in use when idle | 53 MB | 51 MB | under 100 MB |

At the first start the system adds a second pair of root partitions (49 MB) for
updates, and `/var` takes the rest of the disk.

## Next step

Stage 3 is written and was tested with a stand-in image: the files of this
repository with programs compiled by hand. It needs a Yocto build and the full
test suite.

## Known problems

- The image has not run on a Proxmox host, only in plain QEMU with the same
  virtual hardware.
- The licence of the project is open. The own recipes say `CLOSED` until the owner
  chooses one.
