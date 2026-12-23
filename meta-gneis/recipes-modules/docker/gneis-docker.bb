SUMMARY = "Module docker: units, firewall and AppArmor profile"

inherit gneis-module

RDEPENDS:${PN} = "catatonit docker-moby gneis-apparmor-parser"
