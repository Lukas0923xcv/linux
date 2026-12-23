SUMMARY = "Module postgresql: configuration, units, account and AppArmor profiles"

inherit gneis-module

GNEIS_MODULE_USERS = "postgres:202"

RDEPENDS:${PN} = "postgresql"
