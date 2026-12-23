SUMMARY = "Module unbound: configuration, unit, account and AppArmor profile"

inherit gneis-module

GNEIS_MODULE_USERS = "unbound:201"

RDEPENDS:${PN} = "unbound"
