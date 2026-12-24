"""Secure Boot, the verified root file system and the encrypted /var."""
import os
import re
import time

from base import HEADLESS, STATIC, wait_for_port
from bench import scenario
from vm import SLOW, TestError, sh

LOGIN = STATIC + 'ROOT_PASSWORD={password}\n'


def boot_image(file, version=''):
    """The path of the kernel image in a copy of the EFI system partition."""
    pattern = rf'gneis_{re.escape(version)}\S*\.efi'
    return '::/EFI/Linux/' + re.search(pattern, sh('mdir', '-b', '-i', file, '::/EFI/Linux')).group()


def answer(vm, prompt, text, timeout=30):
    """Types a passphrase. The prompt appears a moment before the console stops echoing."""
    vm.console.expect(prompt, timeout * SLOW)
    time.sleep(0.2 * SLOW)
    vm.console.send(text + '\n')


def expect_no_start(vm, pattern, timeout=60):
    """Waits for the message with which a start is refused and makes sure that nothing starts after it."""
    vm.console.expect(pattern, timeout * SLOW)
    time.sleep(5 * SLOW)
    assert not re.search(r'login:|Gneis could not start', vm.console.text), vm.console.text


def expect_emergency(vm, reason):
    """The system says why it does not start, gives no shell and restarts."""
    shown = vm.console.expect(r'Gneis could not start[\s\S]*Restarting in 60 seconds', 120 * SLOW).group()
    assert reason in shown, shown
    vm.console.send('\n\nid\n\n')
    time.sleep(3 * SLOW)
    assert 'uid=0' not in vm.console.text and not re.search(r'[#$] $', vm.console.text), vm.console.text


@scenario(start=False)
def changed_boot_image(t):
    """Secure Boot refuses a kernel image or a boot loader that was changed."""
    vm, efi = t.vm, os.path.join(t.vm.dir, 'boot.efi')
    refused = r'(?i)access denied|security violation'

    def attempt(title, path, change):
        original = {}

        def replace(file):
            name = path or boot_image(file)
            sh('mcopy', '-n', '-o', '-i', file, name, efi)
            with open(efi, 'rb') as f:
                original.update(name=name, data=f.read())
            change()
            sh('mcopy', '-D', 'o', '-i', file, efi, name)

        def put_back(file):
            with open(efi, 'wb') as f:
                f.write(original['data'])
            sh('mcopy', '-D', 'o', '-i', file, efi, original['name'])

        vm.change_esp(replace)
        with t.check(title):
            vm.start()
            expect_no_start(vm, refused)
        vm.kill()
        vm.change_esp(put_back)

    def flip():
        with open(efi, 'r+b') as f:
            f.seek(os.path.getsize(efi) // 2)
            byte = f.read(1)
            f.seek(-1, os.SEEK_CUR)
            f.write(bytes([byte[0] ^ 1]))

    def sign_with_other_key():
        key, cert = os.path.join(vm.dir, 'other.key'), os.path.join(vm.dir, 'other.crt')
        sh('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-noenc', '-subj', '/CN=Somebody else', '-days', '30',
           '-keyout', key, '-out', cert)
        sh('sbattach', '--remove', efi)
        sh('sbsign', '--key', key, '--cert', cert, '--output', efi, efi)

    attempt('one changed bit in the kernel image', None, flip)
    attempt('a kernel image without a signature', None, lambda: sh('sbattach', '--remove', efi))
    attempt('a kernel image signed with another key', None, sign_with_other_key)
    attempt('one changed bit in the boot loader', '::/EFI/BOOT/BOOTX64.EFI', flip)
    with t.check('the original starts again'):
        vm.start()
        vm.console.expect(r'login: $', 90 * SLOW)


@scenario(start=False)
def changed_root(t):
    """dm-verity stops the system at a changed block of the root file system."""
    vm = t.vm
    (_, data, _), (_, tree, _) = vm.partitions()[1:3]
    # The file system does not use its first kilobyte, so nothing but dm-verity can notice.
    for title, offset, message in (('one changed byte in the root partition', data, r'data block 0 is corrupted'),
                                   ('one changed byte in the hash tree', tree + 4096, r'metadata block \d+ is corrupted')):
        vm.flip_byte(offset)
        with t.check(title):
            vm.start()
            expect_no_start(vm, message, 90)
        vm.kill()
        vm.flip_byte(offset)
    with t.check('without the changes it starts'):
        vm.start()
        vm.console.expect(r'login: $', 90 * SLOW)


@scenario(settings=HEADLESS + 'ROOT_PASSWORD={password}\n',
          smbios=['io.systemd.stub.kernel-cmdline-extra=init=/bin/sh gneis.test'])
def encrypted_disk(t):
    """The TPM unlocks /var, its content survives a restart, and the recovery key works."""
    vm, marker = t.vm, 'marker-of-the-test-' + 'x' * 40
    with t.check('the first login shows the recovery key', needed=True):
        vm.login(t.run.password, 90)
        assert vm.recovery_key, 'no recovery key was shown'
    with t.check('the host cannot add kernel options'):
        assert 'gneis.test' not in vm.run('cat /proc/cmdline')
    with t.check('Secure Boot is on'):
        assert vm.run("tail -c 1 /sys/firmware/efi/efivars/SecureBoot-* | tr '\\001' 1").strip() == '1'
    with t.check('/var is encrypted, without programs, devices and setuid files'):
        line = vm.run("grep ' /var ' /proc/mounts")
        assert re.match(r'/dev/(gneis/var|mapper/var|dm-1) /var ext4 ', line), line
        assert {'nosuid', 'nodev', 'noexec'} <= set(line.split()[3].split(',')), line
        assert 'CRYPT-LUKS2-' in vm.run('cat /sys/block/dm-1/dm/uuid')
    with t.check('only the TPM and the recovery key open it'):
        slots = vm.run('systemd-cryptenroll $(ls /dev/[sv]da6)').split()
        assert sorted(slots[3::2]) == ['recovery', 'tpm2'], str(slots)
        assert 'was confirmed on' in vm.run('gneis disk')
        assert vm.run('ls /var/lib/gneis/recovery-key', check=False).find('No such file') > 0
    with t.check('the TPM refuses the key while the system runs'):
        text = vm.run('NEWPASSWORD=attacker systemd-cryptenroll --unlock-tpm2-device=auto --password $(ls /dev/[sv]da6)'
                      ' && echo it worked', 60, check=False)
        assert 'it worked' not in text, text
    vm.run(f'echo {marker} >/var/lib/marker; sync')
    with t.check('it uses the whole disk'):
        size = int(vm.run("df -k /var | awk 'NR == 2 { print $2 }'"))
        assert size > 6 * 1024 * 1024, f'{size} kB'

    vm.console.send('systemctl reboot\n')
    vm.restart()
    with t.check('the TPM unlocks it after a restart and the data is there', needed=True):
        wait_for_port(vm, 22, 90)
        code, text = vm.ssh(t.run.key(), 'cat /var/lib/marker; journalctl --quiet --list-boots | wc -l')
        assert (code, text.split('\n')[-3:-1]) == (0, [marker, '2']), text

    vm.ssh(t.run.key(), 'systemctl poweroff')
    vm.wait_stopped()
    with t.check('the disk does not contain the text in the clear'):
        raw = os.path.join(vm.dir, 'disk.raw')
        sh('qemu-img', 'convert', '-O', 'raw', vm.disk, raw)
        assert sh('grep', '-c', '-a', 'LUKS', raw, check=False).strip() != '0', 'the check itself is broken'
        assert sh('grep', '-c', '-a', marker, raw, check=False).strip() == '0', 'found'
    with t.check('cryptsetup opens it on another Linux with the recovery key'):
        offset, size_of_var = vm.partitions()[5][1:]
        partition = os.path.join(vm.dir, 'partition')
        with open(partition, 'wb') as f:
            f.write(vm.read_disk(offset, 2 ** 25))
            f.truncate(size_of_var)
        sh('cryptsetup', 'open', '--test-passphrase', partition, input=vm.recovery_key)

    vm.new_tpm()
    sh('qemu-img', 'resize', '-q', vm.disk, '+2G')
    vm.start()
    with t.check('with another TPM the console asks for the recovery key', needed=True):
        prompt = r'recovery key for disk[^\n]*no echo\) $'
        answer(vm, prompt, 'wrong-key', 90)
        answer(vm, prompt, vm.recovery_key, 60)
        vm.login(t.run.password, 90)
        assert vm.run('cat /var/lib/marker').strip() == marker
    with t.check('it grows with the disk'):
        grown = int(vm.run("df -k /var | awk 'NR == 2 { print $2 }'"))
        assert grown > size + 1900 * 1024, f'{size} kB, then {grown} kB'
    with t.check('"gneis disk enroll-tpm" binds the disk to the new TPM', needed=True):
        vm.console.send('gneis disk enroll-tpm; echo "result $?"\n')
        answer(vm, r'current passphrase[^\n]*no echo\) $', vm.recovery_key)
        assert vm.console.expect(r'result (\d+)', 60 * SLOW).group(1) == '0'
        vm.console.send('systemctl reboot\n')
        vm.restart()
        wait_for_port(vm, 22, 90)
    with t.check('"gneis disk recovery-key --new" replaces the recovery key'):
        old = vm.recovery_key
        code, text = vm.ssh(t.run.key(), 'gneis disk recovery-key --new && systemctl reboot')
        vm.restart()
        vm.login(t.run.password, 90)
        assert vm.recovery_key != old, 'the old key was shown again'
        slots = vm.run('systemd-cryptenroll $(ls /dev/[sv]da6)').split()
        assert sorted(slots[3::2]) == ['recovery', 'tpm2'], str(slots)


@scenario(tpm=False, settings=LOGIN)
def without_tpm(t):
    """Without a TPM a passphrase is needed at every start. There is no unencrypted fallback."""
    vm, passphrase = t.vm, 'four words and a number 7'
    first, again = r'New passphrase for the disk: $', r'The same passphrase again: $'
    with t.check('the first start asks for a passphrase and refuses a short one', needed=True):
        answer(vm, first, 'short', 90)
        answer(vm, again, 'short')
        vm.console.expect('shorter than 16 characters', 20 * SLOW)
    with t.check('it notices a typing error', needed=True):
        answer(vm, first, passphrase)
        answer(vm, again, passphrase + 'x')
        vm.console.expect('differ', 20 * SLOW)
    with t.check('the system starts with it', needed=True):
        answer(vm, first, passphrase)
        answer(vm, again, passphrase)
        vm.login(t.run.password, 120)
        assert 'Unlocked by a passphrase' in vm.run('gneis disk')
        vm.run('echo here >/var/lib/marker; sync')
    vm.console.send('systemctl reboot\n')
    vm.restart()
    with t.check('the next start asks for it, and only the right one works', needed=True):
        for word in ('', 'four words and a number 8', passphrase):
            answer(vm, r'passphrase for disk[^\n]*: $', word, 90)
        vm.login(t.run.password, 90)
        assert vm.run('cat /var/lib/marker').strip() == 'here'
    with t.check('"gneis disk passphrase" replaces it', needed=True):
        old, passphrase = passphrase, 'five more words and a 9'
        vm.console.send('gneis disk passphrase; echo "result $?"\n')
        answer(vm, r'New passphrase of the disk: $', passphrase)
        answer(vm, r'Again: $', passphrase)
        answer(vm, r'current passphrase[^\n]*no echo\) $', old)
        assert vm.console.expect(r'result (\d+)', 60 * SLOW).group(1) == '0'
        vm.console.send('systemctl reboot\n')
        vm.restart()
        for word in (old, passphrase):
            answer(vm, r'passphrase for disk[^\n]*: $', word, 90)
        vm.login(t.run.password, 90)
        assert vm.run('cat /var/lib/marker').strip() == 'here'
    vm.console.send('systemctl poweroff\n')
    vm.wait_stopped()

    _, offset, size = vm.partitions()[-1]
    with t.check('an unencrypted file system in its place is refused'):
        plain = os.path.join(vm.dir, 'plain.img')
        with open(plain, 'wb') as f:
            f.truncate(64 * 1024 * 1024)
        sh('mkfs.ext4', '-q', plain)
        with open(plain, 'rb') as f:
            vm.write_disk(offset, f.read())
        vm.start()
        expect_emergency(vm, 'could not be unlocked')
    with t.check('the system restarts by itself'):
        vm.wait_stopped(90)
    assert size > 1024 ** 3


@scenario(start=False, firmware='/usr/share/OVMF/OVMF_VARS_4M.fd')
def without_secure_boot(t):
    """Without Secure Boot the system does not start and stores nothing."""
    vm = t.vm
    vm.change_esp(lambda file: sh('mdeltree', '-i', file, '::/loader/keys'))
    vm.start()
    with t.check('the console says that Secure Boot is off', needed=True):
        expect_emergency(vm, 'Secure Boot is off')
    vm.kill()
    with t.check('no partition was created'):
        assert len(vm.partitions()) == 3, str(vm.partitions())
