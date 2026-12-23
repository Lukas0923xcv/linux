#!/bin/sh
# Reads and checks gneis.conf. The file comes from outside the machine, so it is
# only ever parsed as data: known keys, each value in a fixed format.

SETTINGS_MAX=16384
CR=$(printf '\r')

is_uint() { # no sign, no leading zero, short enough for shell arithmetic
	case $1 in '' | *[!0-9]* | 0[0-9]*) return 1 ;; esac
	[ ${#1} -le 9 ]
}

is_ip4() {
	local octet count=0 IFS=.
	case $1 in *[!0-9.]* | .* | *. | *..*) return 1 ;; esac
	for octet in $1; do
		is_uint "$octet" && [ "$octet" -le 255 ] || return 1
		count=$((count + 1))
	done
	[ $count -eq 4 ]
}

is_ip6() {
	local group count=0 IFS=:
	case $1 in
		*[!0-9a-fA-F:]* | *:::* | *::*::*) return 1 ;;
		:[!:]* | *[!:]:) return 1 ;;
		*:*) ;;
		*) return 1 ;;
	esac
	for group in $1; do
		[ ${#group} -le 4 ] || return 1
		[ -z "$group" ] || count=$((count + 1))
	done
	case $1 in *::*) [ $count -le 7 ] ;; *) [ $count -eq 8 ] ;; esac
}

is_address4() { # 192.0.2.10/24
	case $1 in */*) ;; *) return 1 ;; esac
	is_ip4 "${1%/*}" && is_uint "${1##*/}" && [ "${1##*/}" -ge 1 ] && [ "${1##*/}" -le 32 ]
}

is_address6() {
	case $1 in */*) ;; *) return 1 ;; esac
	is_ip6 "${1%/*}" && is_uint "${1##*/}" && [ "${1##*/}" -ge 1 ] && [ "${1##*/}" -le 128 ]
}

# sshd rejects a subnet with host bits at login time, too late to tell anyone.
is_subnet4() {
	local net len IFS=.
	is_address4 "$1" || return 1
	len=${1##*/}
	# shellcheck disable=SC2086
	set -- ${1%/*}
	net=$((($1 << 24) | ($2 << 16) | ($3 << 8) | $4))
	[ $((net & ((1 << (32 - len)) - 1))) -eq 0 ]
}

ip6_groups() { # prints the eight groups as numbers
	local head=$1 tail='' group count=0 out='' rest='' IFS=:
	case $1 in *::*) head=${1%%::*} tail=${1#*::} ;; esac
	for group in $head; do out="$out $((0x$group))" count=$((count + 1)); done
	for group in $tail; do rest="$rest $((0x$group))" count=$((count + 1)); done
	while [ $count -lt 8 ]; do out="$out 0" count=$((count + 1)); done
	echo "$out$rest"
}

is_subnet6() {
	local group len
	is_address6 "$1" || return 1
	len=${1##*/}
	for group in $(ip6_groups "${1%/*}"); do
		if [ "$len" -le 0 ]; then
			[ "$group" -eq 0 ] || return 1
		elif [ "$len" -lt 16 ]; then
			[ $((group & ((1 << (16 - len)) - 1))) -eq 0 ] || return 1
		fi
		len=$((len - 16))
	done
}

is_hostname() {
	local label IFS=.
	case $1 in '' | *[!a-zA-Z0-9.-]* | .* | *. | *..*) return 1 ;; esac
	[ ${#1} -le 64 ] || return 1
	for label in $1; do
		case $label in -* | *-) return 1 ;; esac
		[ ${#label} -le 63 ] || return 1
	done
}

is_interface() {
	case $1 in '' | . | .. | *[!a-zA-Z0-9_.-]* | -*) return 1 ;; esac
	[ ${#1} -le 15 ]
}

is_mac() { # 52:54:00:12:34:56
	local group count=0 IFS=:
	case $1 in *[!0-9a-fA-F:]* | :* | *: | *::*) return 1 ;; esac
	for group in $1; do
		[ ${#group} -eq 2 ] || return 1
		count=$((count + 1))
	done
	[ $count -eq 6 ]
}

is_https_url() {
	local rest host port
	case $1 in https://*) rest=${1#https://} ;; *) return 1 ;; esac
	case $rest in *[!a-zA-Z0-9._~:/-]*) return 1 ;; esac
	case $rest/ in */../* | */./*) return 1 ;; esac
	host=${rest%%/*}
	case $host in
		*:*)
			port=${host##*:} host=${host%:*}
			is_uint "$port" && [ "$port" -ge 1 ] && [ "$port" -le 65535 ] || return 1
			;;
	esac
	is_hostname "$host"
}

is_password_hash() { # yescrypt or SHA-512; an empty field would mean "no password"
	case $1 in *[!a-zA-Z0-9./\$=,]*) return 1 ;; esac
	case $1 in
		\$y\$*\$*\$*) [ ${#1} -ge 60 ] ;;
		\$6\$*\$*) [ ${#1} -ge 90 ] ;;
		*) return 1 ;;
	esac
}

is_ssh_key() {
	local type=${1%% *} blob
	case $1 in *' '*) blob=${1#* } blob=${blob%% *} ;; *) return 1 ;; esac
	case $blob in '' | *[!a-zA-Z0-9+/=]*) return 1 ;; esac
	# The type is encoded in the key data as well, so both have to match.
	case $type:$blob in
		ssh-ed25519:AAAAC3NzaC1lZDI1NTE5AAAAI*) [ ${#blob} -eq 68 ] ;;
		sk-ssh-ed25519@openssh.com:AAAAGnNrLXNzaC1lZDI1NTE5QG9wZW5zc2guY29tAAAAI*) [ ${#blob} -ge 88 ] ;;
		*) return 1 ;;
	esac
}

each() ( # CHECK "LIST": true when every entry of a non-empty list passes
	set -f
	check=$1
	# shellcheck disable=SC2086
	set -- $2
	[ $# -gt 0 ] || exit 1
	for item; do "$check" "$item" || exit 1; done
)

is_port_number() { is_uint "$1" && [ "$1" -ge 1 ] && [ "$1" -le 65535 ]; }

is_ports() { # 8080/tcp or 5000-5010/udp
	local first=${1%%/*} last
	case ${1#*/} in tcp | udp) ;; *) return 1 ;; esac
	last=${first#*-} first=${first%%-*}
	is_port_number "$first" && is_port_number "$last" && [ "$first" -le "$last" ]
}

is_port_rule() { # 8080/tcp@192.0.2.0/24 or 443/tcp@any
	case $1 in *@*) ;; *) return 1 ;; esac
	is_ports "${1%%@*}" && { [ "${1#*@}" = any ] || is_subnet "${1#*@}"; }
}

is_port_in() { # SSH has rules of its own, so that it never opens by accident
	local ports=${1%%/*}
	is_port_rule "$1" || return 1
	case $1 in */tcp@*) [ "${ports%%-*}" -gt 22 ] || [ "${ports#*-}" -lt 22 ] ;; esac
}

is_ip() { is_ip4 "$1" || is_ip6 "$1"; }
is_subnet() { is_subnet4 "$1" || is_subnet6 "$1"; }
is_time_server() { is_ip "$1" || is_hostname "$1"; }

settings_value() { # KEY VALUE: prints what is wrong with the value
	case $1 in
		HOSTNAME) is_hostname "$2" || echo "is not a valid host name" ;;
		INTERFACE) is_interface "$2" || is_mac "$2" || echo "must be the name or the MAC address of an interface" ;;
		ADDRESS) is_address4 "$2" || echo "must look like 192.0.2.10/24" ;;
		ADDRESS6) is_address6 "$2" || echo "must look like 2001:db8::10/64" ;;
		GATEWAY) is_ip4 "$2" || echo "must look like 192.0.2.1" ;;
		GATEWAY6) is_ip6 "$2" || echo "must look like 2001:db8::1" ;;
		DNS) each is_ip "$2" || echo "must be a list of IP addresses" ;;
		NTP) each is_time_server "$2" || echo "must be a list of host names or IP addresses" ;;
		SSH) case $2 in on | off) ;; *) echo "must be on or off" ;; esac ;;
		UPDATE) case $2 in auto | manual) ;; *) echo "must be auto or manual" ;; esac ;;
		SSH_KEY) is_ssh_key "$2" || echo "must be one ssh-ed25519 or sk-ssh-ed25519@openssh.com public key" ;;
		SSH_FROM) each is_subnet "$2" || echo "must be a list of subnets like 192.0.2.0/24, without host bits" ;;
		PORT_IN)
			each is_port_in "$2" ||
				echo "must be a list like 8080/tcp@192.0.2.0/24 443/tcp@any, without port 22"
			;;
		PORT_OUT | PORT_OUT_CONTAINERS)
			each is_port_rule "$2" || echo "must be a list like 443/tcp@any 25/tcp@192.0.2.0/24"
			;;
		ROOT_PASSWORD) is_password_hash "$2" || echo "must be a yescrypt (\$y\$) or SHA-512 (\$6\$) hash" ;;
		UPDATE_URL | LOG_URL) is_https_url "$2" || echo "must be an https:// address without user, query or fragment" ;;
		*) echo "is not a known setting" ;;
	esac
}

refuse() { # one more entry in the list of problems of settings_check
	echo "$*"
	bad=1
}

needs() { # A B: refuse a file that sets A without B
	case $seen in *" $1 "*) ;; *) return 0 ;; esac
	case $seen in *" $2 "*) ;; *) refuse "$1 also needs $2" ;; esac
}

settings_check() { # FILE: prints every problem and fails if there is one
	local file=$1 text key value problem line=0 bad=0 seen=' '
	if [ "$(wc -c <"$file")" -gt $SETTINGS_MAX ]; then
		echo "the file is larger than $SETTINGS_MAX bytes"
		return 1
	fi
	if [ "$(tr -d '\n\r\040-\176' <"$file" | wc -c)" -ne 0 ]; then
		echo "the file contains characters other than printable ASCII"
		return 1
	fi
	while IFS= read -r text || [ -n "$text" ]; do
		line=$((line + 1))
		text=${text%"$CR"}
		case $text in
			'' | '#'*) continue ;;
			*=*) key=${text%%=*} value=${text#*=} ;;
			*)
				refuse "line $line: expected KEY=VALUE"
				continue
				;;
		esac
		# An empty value means "not set", so a template can stay half filled in.
		[ -n "$value" ] || continue
		problem=$(settings_value "$key" "$value")
		if [ -n "$problem" ]; then
			# Neither the value nor an odd key is repeated on the console.
			case $key in '' | *[!A-Z0-9_]*) key=name ;; esac
			refuse "line $line: $key $problem"
			continue
		fi
		if [ "$key" != SSH_KEY ]; then
			case $seen in *" $key "*) refuse "line $line: $key is set twice" ;; esac
		fi
		seen="$seen$key "
	done <"$file"
	needs GATEWAY ADDRESS
	needs GATEWAY6 ADDRESS6
	if [ "$(settings_get SSH "$file")" = on ]; then
		needs SSH SSH_KEY
		needs SSH SSH_FROM
	fi
	return $bad
}

settings_unknown() { # FILE: the names of settings that only another version knows
	sed -n 's/^\([A-Z0-9_]\{1,\}\)=..*/\1/p' "$1" | sort -u | while read -r key; do
		case $(settings_value "$key" '') in *'not a known setting') echo "$key" ;; esac
	done
}

settings_get() { # KEY FILE
	[ -f "$2" ] || return 0
	sed -n "s/$CR\$//; s/^$1=\(..*\)\$/\1/p" "$2"
}
