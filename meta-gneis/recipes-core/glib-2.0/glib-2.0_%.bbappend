# Only conmon needs GLib, and of it only the basic library. The rest is in a
# package that nothing uses. It would also bring Python, QEMU and a database of
# file types into the build.
PACKAGECONFIG:class-target = ""
CODEGEN_PYTHON_RDEPENDS:class-target = ""
SHAREDMIMEDEP:class-target = ""
PACKAGE_WRITE_DEPS:remove:class-target = "qemuwrapper-cross"
GIO_MODULE_PACKAGES:class-target = ""

PACKAGES =+ "${PN}-gio"
FILES:${PN}-gio = "${libdir}/libg[imot]*${SOLIBS} ${libdir}/gio ${libexecdir} \
                   ${datadir}/glib-2.0/dtds ${datadir}/glib-2.0/schemas"
