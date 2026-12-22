#!/bin/sh
# The encrypted partition of /var: shared by "unlock" and the command "gneis".

SECURE_BOOT=/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c
PCR=/sys/class/tpm/tpm0/pcr-sha256

# The TPM gives the key only while all of this is true: Secure Boot accepts the
# same keys as today (7), nobody added kernel options (12), and no disk has been
# unlocked since power on (15). Because of 15, neither a program that takes over
# the running system nor a planted /var can ask the TPM for the key.
ZERO=0000000000000000000000000000000000000000000000000000000000000000
# shellcheck disable=SC2034 # for the scripts that read this file
TPM_POLICY=7:sha256+12:sha256=$ZERO+15:sha256=$ZERO

has_tpm() { # version 2.0 with SHA-256, everything else counts as no TPM
	[ -c /dev/tpmrm0 ] && [ -r $PCR/7 ]
}

pcr_is_zero() {
	[ "$(cat "$PCR/$1")" = $ZERO ]
}

secure_boot_is_on() {
	# Four bytes of attributes, then the value.
	[ -r $SECURE_BOOT ] && [ "$(tail -c 1 $SECURE_BOOT | tr '\001' 1)" = 1 ]
}

root_disk() { # prints the disk of the verified root file system, for example "sda"
	local part
	for part in "/sys/dev/block/$(mountpoint -d /)"/slaves/*; do
		part=$(readlink -f "$part")
		part=${part%/*}
		echo "${part##*/}"
		return 0 # the second one is the hash partition, on the same disk
	done
}

var_partition() { # DISK: prints for example "/dev/sda6", nothing if it is not there yet
	local file
	# The boot partition and two pairs for the system come before it. There is no
	# search by name, because the kernel knows no names of new partitions.
	for file in "/sys/class/block/$1/$1"*/partition; do
		if [ "$(cat "$file")" = 6 ]; then
			file=${file%/partition}
			echo "/dev/${file##*/}"
		fi
	done
}

has_slot() { # PARTITION KIND, where KIND is tpm2, recovery or password
	systemd-cryptenroll "$1" | awk -v kind="$2" '$2 == kind { found = 1 } END { exit !found }'
}
