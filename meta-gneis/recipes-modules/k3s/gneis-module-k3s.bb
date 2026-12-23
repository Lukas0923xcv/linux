SUMMARY = "Image of the module k3s"

require recipes-core/images/gneis-module.inc

# The images for tests/vm/k3s.py. They are not part of the module.
do_build[depends] += "k3s:do_deploy"
