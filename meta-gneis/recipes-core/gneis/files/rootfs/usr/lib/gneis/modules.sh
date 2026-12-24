#!/bin/sh
# Modules: optional software in signed images. systemd-sysext lays the files of
# each image over /usr, nothing is unpacked. An image says what it needs in
# /usr/lib/gneis/modules/NAME. README.md lists the files there.

IMAGES=/var/lib/gneis/modules # NAME_VERSION.raw
DOWNLOADS=/var/lib/gneis-fetch
LINKS=/run/extensions # to the images that passed the check
ACTIVE=/run/gneis/modules # an empty file for each module that is set up
INFO=/usr/lib/gneis/modules
APPARMOR=/sys/kernel/security/apparmor

is_module_name() {
	case $1 in '' | *[!a-z0-9-]* | -*) return 1 ;; esac
	[ ${#1} -le 32 ]
}

modules_installed() { # prints the names, also of modules that are missing in this version
	local name
	for name in "$IMAGES"/*_*.raw; do
		name=${name##*/}
		! is_module_name "${name%%_*}" || echo "${name%%_*}"
	done | sort -u
}

module_image() { echo "$IMAGES/$1_$VERSION_ID.raw"; }

lock() { # until the end of the script. Two changes at once would mix their files.
	exec 9>"$RUN/lock"
	flock -n 9 || die "something else is changing the software of this system at the moment"
}

# Copies what a module says about itself to DIR/NAME, or prints what is wrong with
# the image. The kernel checks the signature, and each block when it is read.
module_check() { # IMAGE DIR NAME VERSION, where NAME may be empty
	local found version
	if ! systemd-dissect --image-policy=root=signed --copy-from "$1" $INFO "$2"; then
		echo "it is damaged or not signed with the key of this system"
		return 1
	fi
	found=$(ls "$2")
	if ! is_module_name "$found" || [ ! -f "$2/$found/version" ]; then
		echo "it is not a module of Gneis"
		return 1
	fi
	version=$(cat "$2/$found/version")
	if [ "$found" != "${3:-$found}" ]; then
		echo "it is the module $found"
	elif [ "$version" != "$4" ]; then
		echo "it was made for version $version, this is $4"
	else
		return 0
	fi
	return 1
}

modules_boot() { # run by gneis-modules.service, before systemd-sysext.service
	local name image dir reason
	dir=$(mktemp -d)
	rm -f "$LINKS"/*.raw
	for name in $(modules_installed); do
		image=$(module_image "$name")
		if [ ! -f "$image" ]; then
			problem "The module $name is missing for version $VERSION_ID. To get it: gneis module add $name"
		elif reason=$(module_check "$image" "$dir/$name" "$name" "$VERSION_ID"); then
			ln -s "$image" "$LINKS/$name.raw"
		else
			problem "The module $name was not activated: $reason."
		fi
	done
}

kernel_modules() { sed 's/#.*//' "$INFO/$1/kernel-modules"; }

# Gives the kernel settings that a module changes the value that the base and the
# active modules want now.
module_settings() { # NAME
	local name
	[ -f "$INFO/$1/sysctl.conf" ] || return 0
	set -- "$INFO/$1/sysctl.conf" /usr/lib/sysctl.d/60-gneis.conf
	for name in "$ACTIVE"/*; do
		name=$INFO/${name##*/}/sysctl.conf
		[ ! -f "$name" ] || set -- "$@" "$name"
	done
	awk '
		/^[ \t]*[#;]/ || !/=/ { next }
		{ key = $0; sub(/^-/, "", key); sub(/[ \t]*=.*/, "", key) }
		FNR == NR { changed[key] = 1; next }
		# The kernel turns this one on when forwarding is switched off.
		changed["net.ipv4.ip_forward"] && key == "net.ipv4.conf.all.accept_redirects" { print; next }
		changed[key]' "$@" | /usr/lib/systemd/systemd-sysctl -
}

module_start() { # run by gneis-module@.service, before the units of the module
	local dir=$INFO/$1
	if [ -f "$dir/apparmor" ]; then
		# The kernel takes a policy only as a whole, in one write.
		dd if="$dir/apparmor" of=$APPARMOR/.replace bs=8M 2>/dev/null
	fi
	if [ -f "$dir/kernel-modules" ]; then
		# shellcheck disable=SC2046
		modprobe -a $(kernel_modules "$1")
	fi
	install -d -m 755 "$ACTIVE"
	touch "$ACTIVE/$1"
	module_settings "$1"
	if [ -f "$dir/tmpfiles.conf" ]; then
		systemd-tmpfiles --create "$dir/tmpfiles.conf"
	fi
}

module_stop() { # the opposite, after the units of the module have stopped
	local dir=$INFO/$1 name process
	rm -f "$ACTIVE/$1"
	module_settings "$1"
	if [ -f "$dir/apparmor-profiles" ]; then
		while read -r name; do
			# Nothing should run in it any more. What still does would lose its
			# confinement together with the profile.
			for process in /proc/[0-9]*; do
				if [ "$(cat "$process/attr/current" 2>/dev/null)" = "$name (enforce)" ]; then
					kill -9 "${process#/proc/}" 2>/dev/null || :
				fi
			done
			printf %s "$name" >$APPARMOR/.remove || :
		done <"$dir/apparmor-profiles"
	fi
	if [ -f "$dir/kernel-modules" ]; then
		# In the opposite order, with the modules that they needed themselves.
		for name in $(kernel_modules "$1"); do modprobe -q --show-depends "$name" || :; done |
			sed -n 's|^insmod .*/\([^/]*\)\.ko.*|\1|p' | sed '1!G;h;$!d' |
			while read -r name; do modprobe -q -r "$name" 2>/dev/null || :; done
		# What was not in use at this moment may belong to another module as well.
		for name in "$ACTIVE"/*; do
			name=${name##*/}
			# shellcheck disable=SC2046
			[ ! -f "$INFO/$name/kernel-modules" ] || modprobe -a $(kernel_modules "$name")
		done
	fi
}

module_data() { # DIR: the directories that "remove" deletes, marked with "$" in tmpfiles.conf
	[ ! -f "$1/tmpfiles.conf" ] || awk '
		$1 !~ /\$/ || $2 !~ /^\/var\// { next }
		{ sub("^/var/lib/gneis/config/", "/etc/gneis/", $2) }
		{ for (dir in shown) if (index($2, dir "/") == 1) next }
		{ shown[$2] = 1; print $2 }' "$1/tmpfiles.conf"
}

module_show() { # DIR: what a module is, and what it changes while it is installed
	local data
	cat "$1/about"
	if [ -f "$1/sysctl.conf" ]; then
		printf '\nKernel settings:\n'
		awk '
			/^[ \t]*[#;]/ || !/=/ { next }
			{ key = $0; sub(/^-/, "", key); sub(/[ \t]*=.*/, "", key); value = $0; sub(/^[^=]*=[ \t]*/, "", value) }
			FNR == NR { base[key] = value; next }
			{ printf "  %s = %s (without the module: %s)\n", key, value, base[key] }
		' /usr/lib/sysctl.d/60-gneis.conf "$1/sysctl.conf"
	fi
	if [ -f "$1/kernel-modules" ]; then
		printf '\nKernel modules:\n'
		# shellcheck disable=SC2046
		echo ' ' $(sed 's/#.*//' "$1/kernel-modules")
	fi
	if [ -f "$1/firewall.nft" ]; then
		printf '\nFirewall rules:\n'
		sed '/^$/d; s/^/  /' "$1/firewall.nft"
	fi
	data=$(module_data "$1")
	[ -z "$data" ] || printf '\nIts data is in:\n%s\n' "$data" | sed '1,2!s/^/  /'
	echo
}

confirm() { # QUESTION ANSWER, where the answer comes from --yes
	local answer=$2
	if [ -z "$answer" ]; then
		printf '%s [y/N] ' "$1"
		read -r answer || :
	fi
	case $answer in [yY]*) ;; *) die "nothing was changed" ;; esac
}

download() { # VERSION|+VERSION PATTERN...: files from the server that its signed list has
	local version=$1 minimum='' url pattern number=0
	# With "+" it is the newest version that comes after this one.
	case $version in +*) minimum=${version#+}.0 version= ;; esac
	shift
	url=$(get UPDATE_URL)
	install -d -m 755 "$RUN/fetch"
	rm -f "$RUN"/fetch/*
	for pattern; do
		number=$((number + 1))
		cat <<-END | put "$RUN/fetch/$number.transfer" 644
			[Transfer]
			${minimum:+MinVersion=$minimum}

			[Source]
			Type=url-file
			Path=${url%/}
			MatchPattern=$pattern

			[Target]
			Type=regular-file
			Path=$DOWNLOADS
			MatchPattern=$pattern
		END
	done
	printf 'URL=%s\nVERSION=%s\n' "${url%/}" "$version" | put "$RUN/fetch/environment" 644
	systemctl start gneis-fetch.service && systemctl start gneis-verify.service
}

reload_modules() { # after a change to $LINKS
	systemctl reload-or-restart systemd-sysext.service && systemctl reload-or-restart gneis-firewall.service
}

module_drop() { # NAME: takes the image away
	rm -f "$LINKS/$1.raw" "$IMAGES/$1"_*.raw
	reload_modules
	# systemd remembers failed units, also when their files are gone.
	# shellcheck disable=SC2046 # one word for each unit
	set -- $(systemctl list-units --failed --plain --no-legend | awk '$2 == "not-found" { print $1 }')
	[ $# -eq 0 ] || systemctl reset-failed "$@"
}

module_add() {
	local yes='' source='' name dir image reason version failed
	while [ $# -gt 0 ]; do
		case $1 in
			--yes) yes=y ;;
			-*) die "unknown option $1" ;;
			*) [ -z "$source" ] || die "add one module at a time" && source=$1 ;;
		esac
		shift
	done
	lock
	version=$(waiting)
	[ -z "$version" ] || die "version $version starts with the next restart. Add modules after that."
	install -d -m 700 "$IMAGES"
	image=$IMAGES/new
	case $source in
		'') die "say which module, \"gneis module list\" shows them" ;;
		*/* | *.raw)
			[ -f "$source" ] || die "there is no file $source"
			name=
			;;
		*)
			name=$source
			is_module_name "$name" || die "\"$name\" is not the name of a module"
			[ ! -f "$(module_image "$name")" ] || die "$name is installed already"
			[ -n "$(get UPDATE_URL)" ] || die "there is no server for modules, see UPDATE_URL with: gneis edit"
			echo "Downloading from $(get UPDATE_URL) ..."
			if ! download "$VERSION_ID" "${name}_@v.raw" 2>/dev/null; then
				show_log gneis-fetch.service gneis-verify.service
				die "the download failed"
			fi
			source=$DOWNLOADS/${name}_$VERSION_ID.raw
			;;
	esac
	# From here on only root can change it.
	cat "$source" >"$image"
	[ -z "$name" ] || rm "$source"

	dir=$(mktemp -d)
	# shellcheck disable=SC2064 # the variables are gone when it runs
	trap "rm -r '$dir'; rm -f '$image'" EXIT
	reason=$(module_check "$image" "$dir" "$name" "$VERSION_ID") || die "$source was refused: $reason"
	name=$(ls "$dir")
	[ ! -f "$(module_image "$name")" ] || die "$name is installed already"
	# This reads every file. When the kernel refuses to hand one out, that is only a warning.
	if ! reason=$(SYSTEMD_LOG_LEVEL=warning systemd-dissect --image-policy=root=signed --mtree "$image" 2>&1 >/dev/null) ||
		[ -n "$reason" ]; then
		die "$source was refused: it is damaged"
	fi

	module_show "$dir/$name"
	confirm "Install $name?" "$yes"
	sync # a power cut must not leave the name of a module without its content
	mv "$image" "$(module_image "$name")"
	install -d -m 755 "$LINKS"
	ln -sf "$(module_image "$name")" "$LINKS/$name.raw"
	if ! { reload_modules && [ -d "$INFO/$name" ] && systemctl start "gneis-module@$name.service"; }; then
		show_log "gneis-module@$name.service"
		systemctl stop "gneis-module@$name.service" || :
		module_drop "$name"
		die "$name did not start and was removed again"
	fi
	# Also starts what the owner had configured for this module before.
	echo "$name is installed. Starting its services ..."
	systemctl start multi-user.target
	failed=$(failed_units | tr '\n' ' ')
	[ -z "$failed" ] || echo "This does not work, see \"journalctl --unit=NAME\": $failed"
}

module_remove() {
	local yes='' keep='' name='' data
	while [ $# -gt 0 ]; do
		case $1 in
			--yes) yes=y ;;
			--keep-data) keep=1 ;;
			-*) die "unknown option $1" ;;
			*) [ -z "$name" ] || die "remove one module at a time" && name=$1 ;;
		esac
		shift
	done
	modules_installed | grep -qxF -e "$name" || die "there is no module \"$name\" here, see: gneis module list"
	data=
	if [ -d "$INFO/$name" ] && [ -z "$keep" ]; then
		data=$(module_data "$INFO/$name")
	elif [ -z "$keep" ]; then
		echo "$name is not active, so its data stays."
	fi
	[ -z "$data" ] || printf 'This deletes all data of %s in:\n%s\n' "$name" "$data"
	confirm "Remove $name?" "$yes"
	lock

	if [ -d "$INFO/$name" ]; then
		systemctl stop "gneis-module@$name.service"
		if [ -f "$INFO/$name/tmpfiles.conf" ]; then
			systemd-tmpfiles --purge ${keep:+--exclude-prefix=/var} "$INFO/$name/tmpfiles.conf"
		fi
	fi
	module_drop "$name"
	echo "$name is removed."
}

module_list() {
	local name state text
	{
		modules_installed
		cut -d ' ' -f 1 /usr/lib/gneis/module-list
	} | sort -u | while read -r name; do
		text=$(sed -n "s/^$name //p" /usr/lib/gneis/module-list)
		if [ -f "$ACTIVE/$name" ]; then
			state=active
			text=$(head -n 1 "$INFO/$name/about")
		elif modules_installed | grep -qxF -e "$name"; then
			state='NOT ACTIVE'
		else
			state=-
		fi
		printf '%-14s %-12s %s\n' "$name" "$state" "$text"
	done
}

module() {
	local command=${1:-list}
	[ $# -eq 0 ] || shift
	case $command in
		list) module_list ;;
		add) module_add "$@" ;;
		remove) module_remove "$@" ;;
		show)
			if ! is_module_name "${1:-}" || [ ! -d "$INFO/$1" ]; then
				die "\"gneis module show\" needs the name of an active module"
			fi
			module_show "$INFO/$1"
			;;
		# The rest is for the units.
		boot) modules_boot ;;
		start) module_start "$1" ;;
		stop) module_stop "$1" ;;
		*) usage >&2 && exit 1 ;;
	esac
}
