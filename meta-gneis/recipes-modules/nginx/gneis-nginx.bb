SUMMARY = "Module nginx: configuration, unit, account and AppArmor profile"

inherit gneis-module

GNEIS_MODULE_USERS = "nginx:200"

RDEPENDS:${PN} = "nginx"
