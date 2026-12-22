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
| `make test-host`: the secret scan finds planted keys, the hook refuses a force push | pass | 22.12.2026 |
| `make parse`: 2955 recipes parse | pass | 22.12.2026 |

## Next step

Finish the stage 1 image recipe, build it and run its VM tests.

## Known problems

None yet.
