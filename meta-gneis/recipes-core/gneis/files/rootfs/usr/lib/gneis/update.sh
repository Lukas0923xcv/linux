#!/bin/sh
# Updates: a new version of the whole system, together with the modules that fit it.
# gneis-fetch.service and gneis-verify.service get the files and check them, both
# without rights. systemd-sysupdate writes them into the half of the disk that is
# not in use. The boot loader starts the new version at most three times, until
# gneis-health.service has seen that everything works.

SYSTEM=$ID-$VARIANT_ID # what the files of the system itself start with
# shellcheck disable=SC2153 # /usr/bin/gneis sets STATE
STAGE=$STATE/update # the files of a new version, after the check
WAITING=$STATE/update-waiting # the version that should start next
FAILED=$STATE/update-failed # a version that did not work
UNFINISHED=$STATE/update-unfinished # is there while a version is written to the disk

is_version() {
	case $1 in '' | *[!0-9.]* | .* | *. | *..*) return 1 ;; esac
}

newer() { # A B: A comes after B
	[ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | tail -n 1)" = "$1" ]
}

waiting() { # prints the version that is installed but was not started yet
	[ ! -f "$WAITING" ] || grep -vxF -e "$VERSION_ID" "$WAITING" || :
}

boot_images() { # prints VERSION FILE for what is on the boot partition, oldest first
	find "$ESP/EFI/Linux" -name 'gneis_*.efi' | sed 's/.*gneis_\([0-9.]*\)\(+[0-9-]*\)\{0,1\}\.efi$/\1 &/' | sort -V
}

only_this_version() { # makes room by giving up every version but the running one
	/usr/lib/systemd/systemd-sysupdate --definitions=/usr/lib/sysupdate.d --instances-max=1 vacuum
}

update_take() { # copies a new version of the system to $STAGE and prints its number
	local file version
	file=$(find "$DOWNLOADS" -name "${SYSTEM}_*.efi")
	[ -n "$file" ] || return 0
	version=${file##*_}
	version=${version%.efi}
	install -d -m 700 "$STAGE"
	rm -f "${STAGE:?}"/*
	# From here on only root can change them.
	for file in "$DOWNLOADS/$SYSTEM"_*; do cat "$file" >"$STAGE/${file##*/}"; done
	# The name comes from the list, which is signed with another key than the boot
	# image. Whoever has only that key could pass off an old version as a new one.
	if ! is_version "$version" ||
		! tr '\0' '\n' <"$STAGE/${SYSTEM}_$version.efi" | grep -xF -e "VERSION_ID=$version" >/dev/null; then
		die "the update server has a boot image under a wrong name"
	fi
	echo "$version"
}

update_modules() { # VERSION: gets the images of all installed modules for it
	local names name dir reason
	names=$(modules_installed)
	[ -n "$names" ] || return 0
	# shellcheck disable=SC2046 # no name has a space
	download "$1" $(for name in $names; do echo "${name}_@v.raw"; done) ||
		die "nothing was changed, because the server does not have all modules for version $1"
	dir=$(mktemp -d)
	for name in $names; do
		cat "$DOWNLOADS/${name}_$1.raw" >"$IMAGES/new"
		reason=$(module_check "$IMAGES/new" "$dir/$name" "$name" "$1") ||
			die "nothing was changed, the module $name was refused: $reason"
		mv "$IMAGES/new" "$IMAGES/${name}_$1.raw"
	done
	echo "The modules for it are here: $(echo "$names" | tr '\n' ' ')"
}

update_install() { # puts the newest version on the disk, if there is one
	local newest version name
	# The power went out in the middle of an update. What is on the disk of that version
	# may have a name and no content.
	[ ! -f "$UNFINISHED" ] || only_this_version
	newest=$(boot_images | tail -n 1 | cut -d ' ' -f 1)
	download "+$newest" "${SYSTEM}_@v_@u.root.raw" "${SYSTEM}_@v_@u.verity.raw" "${SYSTEM}_@v.efi" ||
		die "the download failed"
	date '+%d.%m.%Y %H:%M' >"$STATE/update-checked"
	version=$(update_take)
	if [ -z "$version" ]; then
		echo "There is no newer version than $newest."
		return
	fi
	newer "$version" "$newest" || die "version $version is not newer than $newest"
	echo "Installing version $version ..."
	update_modules "$version"
	# What does not work before the update is no reason to go back after it.
	failed_units >"$STATE/update-ignore"
	: >"$UNFINISHED" # systemd-sysupdate calls sync before it writes
	/usr/lib/systemd/systemd-sysupdate --definitions=/usr/lib/sysupdate.d --verify=no update "$version" ||
		die "version $version could not be written to the disk"
	rm -r "$STAGE"
	echo "$version" >"$WAITING"
	rm -f "$FAILED" "$UNFINISHED"
	# Modules of versions that are no longer on the disk.
	for name in "$IMAGES"/*_*.raw; do
		version=${name##*_}
		[ ! -f "$name" ] || boot_images | grep -q "^${version%.raw} " || rm "$name"
	done
	echo "Version $(waiting) is installed and starts with the next restart."
}

update_back() { # makes the boot loader prefer the older version from now on
	local older newer file
	older=$(boot_images | head -n 1 | cut -d ' ' -f 1)
	newer=$(boot_images | tail -n 1 | cut -d ' ' -f 1)
	file=$(boot_images | sed -n "s/^$newer //p")
	case $file in *+0*) older=$newer ;; esac
	[ "$older" != "$newer" ] || die "there is no older version on this disk that could start"
	# No tries left, like a version that did not work.
	mv "$file" "$ESP/EFI/Linux/gneis_$newer+0-1.efi"
	if [ "$older" = "$VERSION_ID" ]; then
		# The newer one has not started yet, or somebody chose this one in the boot menu.
		rm -f "$WAITING"
		echo "Version $older stays."
	else
		echo "$older" >"$WAITING"
		echo "Version $older starts with the next restart."
	fi
}

update_run() { # auto|now|retry|back, run by gneis-update@.service
	if [ "$1" = auto ] && { [ -z "$(get UPDATE_URL)" ] || [ "$(get UPDATE)" = manual ]; }; then
		return
	fi
	lock
	mount_boot
	# The version before this one makes room for the new one, so it has to be certain
	# that it is not needed any more.
	if [ "$1" != back ] && ! boot_images | grep "^$VERSION_ID [^+]*\$" >/dev/null; then
		[ "$1" != auto ] || return 0 # tomorrow is soon enough
		die "it is not sure yet that version $VERSION_ID works, try again in ten minutes"
	fi
	case $1 in
		back) update_back ;;
		retry)
			newer "$(boot_images | tail -n 1 | cut -d ' ' -f 1)" "$VERSION_ID" ||
				die "there is no version to try again"
			only_this_version
			update_install
			;;
		*) update_install ;;
	esac
	umount "$ESP"
	[ "$1" = auto ] || return 0
	# At night a system restarts by itself, unless somebody has to type a passphrase.
	case $(date +%H) in 0[2-5]) ;; *) return 0 ;; esac
	if [ -n "$(waiting)" ] && has_slot "$(var_partition "$(root_disk)")" tpm2; then
		echo "Restarting for version $(waiting)."
		systemctl reboot
	fi
}

# For systemd, a service that it starts again and again has not failed. Here it has, until
# it has run for a minute. These services come first, because systemd can give up on one of
# them at any moment, and then the second list has it.
failed_units() {
	{
		systemctl show --property=Id,NRestarts,ActiveState,ActiveEnterTimestampMonotonic '*.service' |
			awk -v RS= -v now="$(cut -d . -f 1 /proc/uptime)" '
				{
					for (i = 1; i <= NF; i++) {
						split($i, part, "=")
						value[part[1]] = part[2]
					}
					seconds = now - value["ActiveEnterTimestampMonotonic"] / 1000000
				}
				value["NRestarts"] + 0 > 0 && (value["ActiveState"] ~ /ing$/ ||
					value["ActiveState"] == "active" && seconds < 60) { print value["Id"] }'
		systemctl --failed --plain --no-legend | cut -d ' ' -f 1
	} | sort -u
}

health_problems() { # prints what does not work, one line for each
	local name
	systemctl --quiet is-active multi-user.target || echo "the start has not finished"
	systemctl --quiet is-active gneis-firewall.service || echo "the firewall is not loaded"
	grep -qx 'OPER_STATE=routable' /run/systemd/netif/state || echo "there is no network"
	[ "$(get SSH)" != on ] || systemctl --quiet is-active sshd.socket || echo "SSH does not listen"
	for name in $(modules_installed); do
		[ -f "$ACTIVE/$name" ] || echo "the module $name is not active"
	done
	# The state of the network says more than the unit that waited for it at the start.
	# A refused update and a log server that is away say nothing about this version.
	failed_units |
		grep -v '^systemd-networkd-wait-online\.service$\|^gneis-update@\|^gneis-log\.service$' |
		awk -v file="$STATE/update-ignore" '
			BEGIN { while ((getline line <file) > 0) ignore[line] = 1 }
			!ignore[$0] { print $0 " does not work" }'
}

boot_file() { # SOURCE TARGET: replaces a file on the boot partition, if it is another one
	if ! cmp -s "/usr/lib/gneis/boot/$1" "$ESP/$2"; then
		cat "/usr/lib/gneis/boot/$1" >"$ESP/$2.new"
		sync
		mv "$ESP/$2.new" "$ESP/$2"
	fi
}

update_health() { # run by gneis-health.service while the boot loader counts the starts
	local left=120 good=0 problems name
	# A service can also fail a moment after its start. So nothing may be wrong for half a
	# minute, six times in a row.
	while
		problems=$(health_problems)
		if [ -n "$problems" ]; then good=0; else good=$((good + 1)); fi
		# This fails while somebody else has it mounted to look at it.
		[ $good -lt 6 ] || problems=$(mount_boot 2>&1)
		[ $good -lt 6 ] || [ -n "$problems" ]
	do
		if [ -n "$problems" ]; then
			# What does not work two minutes after the start will not work later either.
			[ $left -le 24 ] || ! systemctl --quiet is-active multi-user.target || left=24
			left=$((left - 1))
			if [ $left -eq 0 ]; then
				echo "$problems" | tee "$STATE/update-problems"
				die "version $VERSION_ID does not work, restarting"
			fi
		fi
		sleep 5
	done
	/usr/lib/systemd/systemd-bless-boot --path="$ESP" good
	# The boot loader belongs to the system. It is replaced last, because there is
	# only one.
	boot_file systemd-bootx64.efi EFI/BOOT/BOOTX64.EFI
	boot_file systemd-bootx64.efi EFI/systemd/systemd-bootx64.efi
	boot_file loader.conf loader/loader.conf
	# For the next time that somebody resets the Secure Boot keys of the firmware.
	for name in PK KEK db; do boot_file $name.auth loader/keys/auto/$name.auth; done
	umount "$ESP"
	rm -f "$FAILED" "$WAITING" "$UNFINISHED" "$STATE/update-problems"
	echo "Version $VERSION_ID works and stays."
}

update_boot() { # run by "gneis boot": did the start bring the version that was installed?
	local version
	version=$(waiting)
	if [ -n "$version" ]; then
		mv "$WAITING" "$FAILED"
	fi
	[ -f "$FAILED" ] || return 0
	problem "Version $(cat "$FAILED") did not work, so this is $VERSION_ID again."
	[ ! -f "$STATE/update-problems" ] || problem "$(sed 's/^/  /' "$STATE/update-problems")"
}

update_status() {
	local version
	if [ -z "$(get UPDATE_URL)" ]; then
		echo "no server is set, see UPDATE_URL with: gneis edit"
		return
	fi
	if [ -f "$STATE/update-checked" ]; then
		echo "last look at the server $(cat "$STATE/update-checked")"
	else
		echo "the server was not asked yet"
	fi
	version=$(waiting)
	[ -z "$version" ] || echo "version $version starts with the next restart"
	[ ! -f "$FAILED" ] || echo "version $(cat "$FAILED") did not work, to try it again: gneis update retry"
}

update() { # now|retry|back
	local unit="gneis-update@$1.service" result=0
	[ "$1" = back ] || [ -n "$(get UPDATE_URL)" ] || die "there is no update server, see UPDATE_URL with: gneis edit"
	[ "$1" = back ] || echo "Asking $(get UPDATE_URL) ..."
	systemctl start "$unit" 2>/dev/null || result=1
	journalctl --sync
	journalctl --unit="$unit" --invocation=0 --identifier=gneis --output=cat --no-pager
	[ $result = 0 ] || die "the update failed, see: journalctl --boot --unit='gneis-*'"
}
