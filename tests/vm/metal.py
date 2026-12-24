"""The installer on the USB stick, and the system that it puts on a physical machine."""
import os
import re
import shutil
import time

from base import HEADLESS, check_confinement, over_ssh, reachable, serve, wait_for_port
from bench import scenario
from disk import expect_emergency, expect_no_start
from modules import certificates, offer, start_server, used_memory, write
from updates import GOOD
from vm import OVMF_VARS, SLOW, NvmeMachine, PhysicalMachine, TestError, sh

PROMPT = r'Type the serial number of the disk to erase: $'
SETTINGS = HEADLESS + 'INTERFACE={mac}\nROOT_PASSWORD={password}\nUPDATE_URL=https://updates.gneis.test\nUPDATE=manual\n'


def used_disk(vm, name, serial):
    """A disk with a partition of somebody else. Returns its path and that of a copy."""
    raw, disk, copy = (os.path.join(vm.dir, f'{name}{end}') for end in ('.img', '.qcow2', '-copy.qcow2'))
    with open(raw, 'wb') as f:
        f.truncate(4 * 1024 ** 3)
        f.seek(2 ** 20)
        f.write(os.urandom(2 ** 20))
    sh('sfdisk', '--quiet', raw, input='label: gpt\nstart=2048, size=1G, name=data\n')
    for file in (disk, copy):
        sh('qemu-img', 'convert', '-f', 'raw', '-O', 'qcow2', raw, file)
    vm.add_disk(disk, 'OLD DISK WITH DATA', serial)
    return disk, copy


def unchanged(disk, copy):
    sh('qemu-img', 'compare', '-U', disk, copy)


def refused(vm, *serials):
    for serial in serials:
        vm.console.send(serial + '\n')
        shown = vm.console.expect(PROMPT, 30 * SLOW).string
        assert 'Nothing was changed: no disk has this serial number.' in shown, shown


def install_keys(vm, lines):
    """Chooses the last of so many lines in the menu of the boot loader, which stores the keys in the
    firmware. On a physical machine it warns before that and leaves 15 seconds to think."""
    for key in ['\x1b[B'] * (lines - 1) + ['\r']:
        time.sleep(1 * SLOW)
        vm.console.send(key)
    vm.console.expect(r'might soft-brick your machine!\s+Enrolling in 15s, press any key to abort\.', 10 * SLOW)
    vm.console.expect(r'Custom Secure Boot keys successfully enrolled', 60 * SLOW)
    vm.wait_stopped(30)


def check_system(t, run):
    """The new system runs, without anything that was refused or did not start."""
    with t.check('it is the system for physical machines and everything in it runs'):
        assert 'VARIANT_ID=metal' in run('cat /usr/lib/os-release')
        state = run('systemctl is-system-running --wait || systemctl --failed --plain --no-legend', 180).strip()
        assert state == 'running', state
        assert 'Unlocked by the TPM' in run('gneis disk')
    with t.check('AppArmor confines every service and refused nothing'):
        check_confinement(run)


@scenario(machine=PhysicalMachine, start=False, settings=SETTINGS.replace('\n', '\r\n'), memory=1024)
def installer(t):
    """The stick erases only the disk whose serial number was typed. The system on it starts with the
    settings from the stick, and has the drivers of a physical machine in its updates and modules."""
    vm, run = t.vm, over_ssh(t)
    vm.add_disk(vm.disk, 'GNEIS TEST SSD WITH A LONG NAME', 'S3Z8NB0K7')
    other = used_disk(vm, 'other', 'S3Z8NB0K8')
    empty = os.path.join(vm.dir, 'empty.qcow2')
    sh('qemu-img', 'create', '-q', '-f', 'qcow2', empty, '8G')
    vm.start()
    with t.check('it shows model, size and serial number of each disk, and not the stick', needed=True):
        shown = vm.console.expect(PROMPT, 180 * SLOW).string
        assert re.findall(r'^  (.*?)\r?\n  Serial number: (.*?)\r?$', shown, re.M) == [
            ('GNEIS TEST SSD WITH A LONG NAME, 8.6 GB, no partition', 'S3Z8NB0K7'),
            ('OLD DISK WITH DATA, 4.3 GB, 1 partition', 'S3Z8NB0K8')], shown
    with t.check('a wrong serial number changes nothing'):
        refused(vm, 'S3Z8NB0K9', 's3z8nb0k7', 'S3Z8NB0K', 'S3Z8NB0K7 S3Z8NB0K8', 'sda', '1', '*')
        vm.console.send('\n')
        assert 'Installing' not in vm.console.expect(PROMPT, 30 * SLOW).string
        unchanged(vm.disk, empty)
        unchanged(*other)
    with t.check('the right one installs the system', needed=True):
        vm.console.send('S3Z8NB0K7\n')
        shown = vm.console.expect(r'Gneis is on the disk\.[\s\S]*remove the stick: $', 300 * SLOW).string
        assert 'refused' not in shown, shown
    with t.check('AppArmor refused the installer nothing'):
        # There is no shell on the stick, but the kernel keeps its messages in memory.
        denied = vm.search_memory(rb'apparmor="DENIED" [ -~]+? comm="[^"]*"(?: requested_mask="[a-z]+")?')
        assert not denied, '\n'.join(sorted(denied))
    vm.console.send('\n')
    vm.wait_stopped(90)
    with t.check('the other disk is unchanged'):
        unchanged(*other)

    vm.stick_is_in = False
    certificates(t)
    serve(vm)
    start_server(t, 'authority', offer(t))
    started = time.monotonic()
    vm.start()
    with t.check('the system starts from the disk with the settings from the stick', needed=True):
        vm.login(t.run.password, 180)
        t.measure('time from power on to the login prompt on a physical machine, first start', round(time.monotonic() - started), 's')
        assert vm.recovery_key and vm.run('hostname').strip() == 'web1'
    with t.check('SSH opens through the network card with this MAC address, although another one has no cable', needed=True):
        wait_for_port(vm, 22, 90)
        assert not reachable(vm, 22, vm.foreign)
    check_system(t, run)
    with t.check('the settings are gone from the boot partition'):
        esp = vm.copy_esp()
        assert 'gneis.conf' not in sh('mdir', '-b', '-i', esp, '::/')
        assert sh('grep', '-c', '-a', 'ROOT_PASSWORD=', esp, check=False).strip() == '0', 'found on the partition'
    with t.check('settings that somebody puts there later are ignored'):
        run('mount -t vfat $(ls /dev/sda1) /efi && echo HOSTNAME=intruder >/efi/gneis.conf; umount /efi; sync; systemctl reboot', check=False)
        vm.restart(120)
        wait_for_port(vm, 22, 90)
        assert run('hostname').strip() == 'web1'
    run('systemctl is-system-running --wait', 180)
    time.sleep(5 * SLOW)
    t.measure('RAM in use when idle on a physical machine with 1 GB', used_memory(run), 'MB')

    run('mkdir -p /etc/gneis/certificates')
    with open(os.path.join(vm.dir, 'authority.crt'), encoding='ascii') as f:
        write(run, '/etc/gneis/certificates/updates.crt', f.read())
    run('gneis apply', 60)
    with t.check('a module brings the kernel module for this kernel'):
        run('gneis module add --yes wireguard', 180)
        assert run("grep -c '^wireguard ' /proc/modules").strip() == '1'
    offer(t, 'test')
    with t.check('an update installs the new version for physical machines', needed=True):
        text = run('gneis update', 600)
        assert f'Version {GOOD} is installed and starts with the next restart.' in text, text
        run('systemctl reboot', check=False)
        vm.restart(120)
        wait_for_port(vm, 22, 90)
        release = run('cat /usr/lib/os-release')
        assert f'VERSION_ID={GOOD}' in release and 'VARIANT_ID=metal' in release, release
        assert run("grep -c '^wireguard ' /proc/modules").strip() == '1'
    check_system(t, run)
    vm.console.send('\n')


@scenario(machine=NvmeMachine, start=False, settings=SETTINGS, memory=1024)
def installer_nvme(t):
    """An NVMe disk with sectors of 4096 bytes, and a serial number typed on a USB keyboard."""
    vm, run = t.vm, over_ssh(t)
    vm.add_disk(vm.disk, None, 'ZY-0042x')
    vm.start()
    with t.check('the installer shows the disk', needed=True):
        shown = vm.console.expect(PROMPT, 180 * SLOW).string
        assert re.search(r'^  QEMU NVMe Ctrl, 8\.6 GB, no partition\r?\n  Serial number: ZY-0042x\r?$', shown, re.M), shown
    with t.check('the Swiss USB keyboard works and installs the system', needed=True):
        time.sleep(5 * SLOW)
        vm.type('ZY-0042x\n')
        for _ in range(100):
            time.sleep(3 * SLOW)
            try:
                vm.qmp('screendump', filename=os.path.join(vm.logs, 'screen.png'), format='png')
                vm.type('\n')
            except (OSError, ValueError):
                break  # QEMU has ended, because the machine restarts
        vm.wait_stopped(60)
    vm.stick_is_in = False
    vm.start()
    with t.check('the system starts from the disk', needed=True):
        vm.login(t.run.password, 180)
        wait_for_port(vm, 22, 90)
    check_system(t, run)
    with t.check('/var uses the rest of the disk'):
        size = int(run("df -k /var | awk 'NR == 2 { print $2 }'"))
        assert size > 6 * 1024 * 1024, f'{size} kB'
    run('systemctl poweroff', check=False)
    vm.wait_stopped(120)

    # A firmware that has lost the keys, after a new battery for example. New keys take the same way.
    shutil.copyfile(OVMF_VARS, vm.vars)
    vm.start()
    with t.check('without keys in the firmware it opens no disk and says what to do', needed=True):
        expect_emergency(vm, 'choose "Enroll Secure Boot keys: auto"')
    vm.kill()
    vm.start()
    with t.check('with the space bar held down, the menu of the disk installs them', needed=True):
        while True:
            vm.console.send(' ')
            try:
                vm.console.expect(r'Enroll Secure Boot keys: auto', 0.05)
                break
            except TestError:
                assert not vm.console.closed and 'Gneis could not start' not in vm.console.text, vm.console.text[-1500:]
        install_keys(vm, 2)
    vm.start()
    with t.check('with the same keys as before, the TPM opens the disk again', needed=True):
        vm.login(t.run.password, 180)
        assert 'Unlocked by the TPM' in vm.run('gneis disk')


@scenario(machine=PhysicalMachine, start=False, settings=SETTINGS, memory=1024, firmware='/usr/share/OVMF/OVMF_VARS_4M.fd')
def installer_refusals(t):
    """What the installer does not do: work without Secure Boot, without settings or from a changed stick."""
    vm = t.vm
    vm.add_disk(vm.disk, 'GNEIS TEST SSD', 'S3Z8NB0K7')
    good = vm.settings_text

    def expect_problem(title, text):
        with t.check(title, needed=True):
            shown = vm.console.expect(r'This is missing:[\s\S]*Press Enter to restart: $', 180 * SLOW).group()
            assert text in shown and 'serial number' not in shown, shown
            vm.console.send('\n')

    vm.start()
    expect_problem('without Secure Boot it installs nothing and says what to do', 'Enroll Secure Boot keys: auto')
    vm.restart(90)
    with t.check('the menu of the stick installs the keys', needed=True):
        vm.console.expect(r'Enroll Secure Boot keys: auto', 60 * SLOW)
        install_keys(vm, 3)
    for title, text, reason in (
            ('without gneis.conf it installs nothing', None, 'gneis.conf is missing'),
            ('nor with a mistake in it', good.replace('SSH=on', 'SSH=yes'), 'SSH must be on or off'),
            ('nor if nobody could log in afterwards', 'HOSTNAME=web1\n', 'nobody could log')):
        vm.change_settings(text)
        vm.start()
        expect_problem(title, reason)
        vm.wait_stopped(90)
    vm.change_settings(good)
    vm.start()
    with t.check('with the keys and the settings it asks for the serial number', needed=True):
        vm.console.expect(PROMPT, 180 * SLOW)
    vm.kill()
    with t.check('nothing was written to the disk'):
        try:
            vm.partitions()
        except AssertionError:
            pass
        else:
            raise TestError('there is a partition table')
    with t.check('a changed byte on the stick stops it'):
        offset = vm.partitions(vm.stick, 512)[1][1]
        with open(vm.stick, 'r+b') as f:
            f.seek(offset)
            byte = f.read(1)
            f.seek(offset)
            f.write(bytes([byte[0] ^ 1]))
        vm.start()
        expect_no_start(vm, r'data block 0 is corrupted', 90)
