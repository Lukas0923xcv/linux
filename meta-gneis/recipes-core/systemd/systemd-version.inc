# The newest point release. Yocto still has 259.5, where services could write to
# /sys despite ProtectKernelTunables=yes and to /run despite ProtectSystem=strict.
PV = "259.12"
SRCREV = "4f6e1b954a4c378571f8de3cacea85530828aa05"

# Yocto took these two from later point releases.
SRC_URI:remove = "file://0001-Revert-resolve-refuse-traffic-from-the-local-host-only.patch \
                  file://0004-tpm2-util-fix-PCR-bank-guessing-without-EFI.patch"
