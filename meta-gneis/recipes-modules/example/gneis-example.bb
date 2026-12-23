SUMMARY = "Example of a module: a web server that greets"

inherit gneis-module

# The packages with the software of the module go here. This one needs none.
RDEPENDS:${PN} = "busybox"
