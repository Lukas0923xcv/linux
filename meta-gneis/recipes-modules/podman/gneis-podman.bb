SUMMARY = "Module podman: configuration, units and AppArmor profiles"

inherit gneis-module

RDEPENDS:${PN} = "aardvark-dns catatonit conmon crun gneis-apparmor-parser netavark podman"
