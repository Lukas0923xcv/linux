# Status

Last change: 22.12.2026

| Stage | State |
|---|---|
| 1 `vm` image, network, SSH on request | in progress |
| 2 Secure Boot, verity, encrypted `/var` | open |
| 3 Hardening | open |
| 4 Module system, podman | open |
| 5 Updates and rollback | open |
| 6 Remaining modules | open |
| 7 `metal` profile and installer | open |
| 8 Full test run and docs | open |

## Test results

| Test | Result | Date |
|---|---|---|
| `make lint` | pass | 22.12.2026 |
| `make test-host`: the secret scan finds planted keys, the hook refuses a force push, 146 cases for the settings parser | pass | 22.12.2026 |
| `make parse`: 2959 recipes parse, the image needs 167 of them | pass | 22.12.2026 |
| `make test` with a stand-in image: 37 checks pass, 1 skipped (the test machine had no IPv6) | pass | 22.12.2026 |

The stand-in image consists of the files in this repository, the kernel compiled
with the configuration in this repository, and systemd, BusyBox and OpenSSH
compiled by hand. It was used to develop the tests before the first Yocto build.
It proves nothing about the Yocto image.

## Next step

Run the first Yocto build of the `vm` image, then `make test` on it.

## Known problems

- The Yocto image has not been built yet.
