# Compiles AppArmor profiles during the build, so that no image needs a compiler.
# systemd and "gneis module" only load the result. It fits a kernel with exactly
# the features in this list, which "make apparmor-features" updates.

FILESEXTRAPATHS:prepend := "${GNEIS_FILES}:"
SRC_URI += "file://apparmor-common"
DEPENDS += "apparmor-native"

GNEIS_APPARMOR_PARSER = "apparmor_parser --config-file /dev/null \
    --features-file ${UNPACKDIR}/apparmor-common/features \
    --Include ${UNPACKDIR}/apparmor-common/include --skip-kernel-load"
