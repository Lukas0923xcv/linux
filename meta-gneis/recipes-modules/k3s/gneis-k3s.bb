SUMMARY = "Module k3s: unit, firewall, policies and AppArmor profile"

inherit gneis-module

RDEPENDS:${PN} = "gneis-apparmor-parser k3s"
