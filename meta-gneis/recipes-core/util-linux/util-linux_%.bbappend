# The only account that logs in is root, so mount and umount stay plain programs.
EXTRA_OECONF:append:class-target = " --disable-makeinstall-setuid"
