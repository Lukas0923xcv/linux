SUMMARY = "The images of all modules, and of the example that the tests use"
LICENSE = "CLOSED"

inherit nopackages
deltask do_fetch
deltask do_unpack
deltask do_patch
deltask do_configure
deltask do_compile
deltask do_install
do_build[depends] = "${@' '.join(f'gneis-module-{name}:do_build' for name in ['example', *d.getVar('GNEIS_MODULES').split()])}"
