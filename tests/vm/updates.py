"""Updates: what the system refuses, a good one, the way back, and versions that do not work."""
import os
import re
import tempfile
import time

from base import HEADLESS, HERE, check_confinement, over_ssh, reachable, serve, wait_for_port
from bench import scenario
from disk import boot_image
from modules import certificates, check_example, flipped, offer, replace, start_server
from vm import SLOW, TestError, sh

SETTINGS = HEADLESS + 'UPDATE_URL=https://updates.gneis.test\n'
# scripts/build makes these two. The directory "test" has the first one, "broken" the
# other one, in which gneis-power.service fails. Both also have the version of the VM.
GOOD, BROKEN = '99.0.0', '99.0.1'
ROOT, BOOT_IMAGE = r'gneis-vm_99.*\.root\.raw', r'gneis-vm_99.*\.efi'
NIGHT, DAY = 2.5, 12  # o'clock in UTC, which is one or two hours less than in Zurich


def change(directory, pattern, edit):
    """Changes the one file whose name fits."""
    name, = (file for file in os.listdir(directory) if re.fullmatch(pattern, file))
    path = os.path.join(directory, name)
    with open(path, 'rb') as f:
        replace(path, edit(f.read()))
    return path


class System:
    """A VM with an update server."""

    def __init__(self, t):
        self.t, self.vm, self.run = t, t.vm, over_ssh(t)
        certificates(t)
        serve(self.vm)
        start_server(t, 'authority', offer(t))
        self.vm.start()
        with t.check('SSH opens', needed=True):
            wait_for_port(self.vm, 22, 90)
        self.run('mkdir -p /etc/gneis/certificates')
        with open(os.path.join(self.vm.dir, 'authority.crt'), encoding='ascii') as f:
            self.run(f"cat >/etc/gneis/certificates/updates.crt <<'END'\n{f.read()}END")
        self.run('gneis apply', 60)
        self.run('echo kept >/var/lib/marker')
        self.first = self.version()

    def version(self):
        return re.search(r'^VERSION_ID=(\S+)', self.run('cat /usr/lib/os-release'), re.M).group(1)

    def boot_images(self):
        return self.run('mount -t vfat -o ro $(ls /dev/[sv]da1) /efi && ls /efi/EFI/Linux; umount /efi').split()

    def update(self, version):
        text = self.run('gneis update', 600)
        assert f'Version {version} is installed and starts with the next restart.' in text, text
        assert any(re.fullmatch(rf'gneis_{re.escape(version)}\+3(-0)?\.efi', name) for name in self.boot_images())

    def wait_for_start(self, version):
        wait_for_port(self.vm, 22, 90)
        assert self.version() == version, self.version()
        assert self.run('cat /var/lib/marker').strip() == 'kept'

    def restart(self, version):
        self.run('systemctl reboot', check=False)
        self.vm.restart()
        self.wait_for_start(version)

    def wait_until_kept(self, version):
        """The boot loader stops counting when gneis-health.service is content."""
        for _ in range(60 * SLOW):
            if self.run('systemctl show --property=ActiveState --value gneis-health.service').strip() == 'inactive':
                break
            time.sleep(1)
        assert f'gneis_{version}.efi' in self.boot_images(), \
            self.run('journalctl --boot --unit=gneis-health.service --output=cat --no-pager')


@scenario(start=False, settings=SETTINGS + 'UPDATE=manual\n')
def updates(t):
    """A new version is refused if anything was changed, installed, started and left again."""
    system = System(t)
    vm, run = t.vm, system.run
    offer(t, 'test')
    with t.check('a module comes in the version of the system, although the server has a newer one', needed=True):
        run('gneis module add --yes example', 120)
        assert run('ls /var/lib/gneis/modules').strip() == f'example_{system.first}.raw'
    offer(t)
    run(f'gneis port open 8080/tcp --from {vm.subnet}')

    with t.check('the same version is not installed again'):
        text = run('gneis update', 300)
        assert f'There is no newer version than {system.first}.' in text, text
    with t.check('a downloaded file that is not on the signed list is refused, whatever its name is'):
        # The first command keeps systemd from counting the starts.
        verify = 'systemctl reset-failed gneis-verify.service; systemctl start gneis-verify.service'
        run(verify, 60)
        for make in ('name=example_99.raw; echo >$name', 'name=link; ln -s SHA256SUMS $name',
                     r'''name=$(printf 'x\n%s' "$(head -n 1 SHA256SUMS)"); echo >"$name"'''):
            text = run(f'cd /var/lib/gneis-fetch; {make}; chown -h gneis-fetch "$name"; '
                       f'{verify} && echo accepted; rm "$name"', 60, check=False)
            assert 'accepted' not in text, make
        run(verify, 60)

    def refused(title, prepare, reason='the download failed'):
        with t.check(f'{title} is refused'):
            prepare(offer(t, 'test'))
            text = run('gneis update && echo it was installed', 300, check=False)
            assert 'it was installed' not in text and reason in text, text
            assert system.boot_images() == [f'gneis_{system.first}.efi']

    def middle(content):
        return flipped(content, len(content) // 2)

    def list_with_new_digest(directory):
        path = change(directory, ROOT, middle)
        change(directory, 'SHA256SUMS', lambda text: re.sub(
            rb'\S+(?=  ' + re.escape(os.path.basename(path)).encode() + rb'\n)', sh('sha256sum', path).split()[0].encode(), text))

    def list_from_a_stranger(directory):
        list_with_new_digest(directory)
        home = tempfile.mkdtemp(dir=vm.dir)
        signature = os.path.join(home, 'signature')
        gpg = ('gpg', '--homedir', home, '--batch', '--quiet', '--yes', '--pinentry-mode', 'loopback', '--passphrase', '')
        sh(*gpg, '--quick-generate-key', 'stranger', 'ed25519', 'sign')
        sh(*gpg, '--output', signature, '--detach-sign', os.path.join(directory, 'SHA256SUMS'))
        os.replace(signature, os.path.join(directory, 'SHA256SUMS.gpg'))

    def without(pattern):
        def prepare(directory):
            name, = (file for file in os.listdir(directory) if re.fullmatch(pattern, file))
            os.rename(os.path.join(directory, name), os.path.join(vm.dir, name))
        return prepare

    refused('a version with a changed root file system', lambda directory: change(directory, ROOT, middle))
    refused('a version with a changed boot image', lambda directory: change(directory, BOOT_IMAGE, middle))
    refused('a changed list of files', list_with_new_digest)
    refused('a list of files with the signature of somebody else', list_from_a_stranger)
    refused('a list of files without a signature', without(r'SHA256SUMS\.gpg'))
    refused('a version for which an installed module is missing', without(r'example_99.*'), 'the server does not have all modules')

    offer(t, 'test')
    with t.check('"gneis update" installs a new version', needed=True):
        started = time.monotonic()
        system.update(GOOD)
        t.measure('time for "gneis update" from a server in the same network', round(time.monotonic() - started), 's')
    with t.check('until the restart no module can be added'):
        assert 'starts with the next restart' in run('gneis module add --yes podman', 60, check=False)
        assert f'version {GOOD} starts with the next restart' in run('gneis status')
    with t.check('the new version starts and the TPM opens the disk', needed=True):
        system.restart(GOOD)
    check_example(t, run, 'the module works in the new version')
    with t.check('the port that was opened is still open'):
        assert reachable(vm, 8080) and not reachable(vm, 8080, vm.foreign)
    with t.check('the new version is kept after its health check', needed=True):
        system.wait_until_kept(GOOD)
        assert run('systemctl is-system-running --wait || systemctl --failed --plain --no-legend', 60).strip() == 'running'
    with t.check('AppArmor refused nothing'):
        check_confinement(run)
    offer(t)
    with t.check('an older version is not installed'):
        text = run('gneis update', 300)
        assert f'There is no newer version than {GOOD}.' in text, text

    offer(t, 'test')
    run('echo NEW_SETTING=1 >>/etc/gneis/gneis.conf')
    with t.check('"gneis update back" returns to the version before', needed=True):
        run('gneis update back', 60)
        system.restart(system.first)
    with t.check('a setting that the version does not know is left out'):
        assert 'does not know NEW_SETTING' in run('cat /run/gneis/problems')
        assert '\n#NEW_SETTING=1\n' in run('cat /etc/gneis/gneis.conf')
    check_example(t, run, 'the module works there too')
    with t.check('the other version does not come back by itself'):
        text = run('gneis update', 300)
        assert f'There is no newer version than {GOOD}.' in text, text
    with t.check('"gneis update retry" brings it back', needed=True):
        text = run('gneis update retry', 600)
        assert f'Version {GOOD} is installed' in text, text
        system.restart(GOOD)
        system.wait_until_kept(GOOD)

    with t.check('the older version can be chosen in the menu at the start', needed=True):
        run('systemctl reboot', check=False)
        vm.restart()
        # Like somebody who holds the space bar, because the boot loader looks for a key for
        # only 0.1 s.
        while True:
            vm.console.send(' ')
            try:
                vm.console.expect(rf'Gneis {re.escape(system.first)}', 0.03)
                break
            except TestError:
                assert vm.process.poll() is None and 'login:' not in vm.console.text[-300:], vm.console.text[-1500:]
        time.sleep(1 * SLOW)
        vm.console.send('\x1b[B')
        time.sleep(1 * SLOW)
        vm.console.send('\r')
        system.wait_for_start(system.first)
        assert not run('cat /run/gneis/problems 2>/dev/null || :')
    with t.check('"gneis update back" keeps it', needed=True):
        assert f'Version {system.first} stays.' in run('gneis update back', 60)
        system.restart(system.first)

    offer(t, 'broken')
    with t.check('"gneis update back" also stops a version that waits for its first start'):
        system.update(BROKEN)
        assert f'Version {system.first} stays.' in run('gneis update back', 60)
        assert 'next restart' not in run('gneis status')
        assert sorted(system.boot_images()) == [f'gneis_{system.first}.efi', f'gneis_{BROKEN}+0-1.efi']
    with t.check('a version that does not work is left after three starts', needed=True):
        text = run('gneis update retry', 600)
        assert f'Version {BROKEN} is installed' in text, text
        run('systemctl reboot', check=False)
        started = time.monotonic()
        for _ in range(3):
            vm.restart(300)
        vm.wait_stopped(300)
        vm.start()
        vm.console.expect(rf'Version {re.escape(BROKEN)} did not work, so this is {re.escape(system.first)} again', 90 * SLOW)
        system.wait_for_start(system.first)
        t.measure('time until a version that does not work is replaced', round(time.monotonic() - started), 's')
    check_example(t, run, 'the module works again')
    with t.check('the system says what did not work'):
        text = run('gneis status')
        assert f'version {BROKEN} did not work' in text, text
        assert 'gneis-power.service does not work' in run('cat /run/gneis/problems')
    with t.check('it is not installed again'):
        text = run('gneis update', 300)
        assert f'There is no newer version than {BROKEN}.' in text, text


@scenario(start=False, settings=SETTINGS + 'UPDATE=manual\n')
def damaged_updates(t):
    """An update that is interrupted, or damaged on the disk, does not stop the system."""
    system = System(t)
    vm, run = t.vm, system.run
    offer(t, 'test')
    root, = (offset for label, offset, size in vm.partitions() if label == '_empty' and size > 2 ** 24)
    unused = vm.read_disk(root, 4096)
    empty = os.path.join(vm.dir, 'empty')
    open(empty, 'wb').close()

    def cut_power_when(reached):
        """Starts an update and stops the VM as soon as its disk shows that the update got so far."""
        run('systemctl start --no-block gneis-update@now.service')
        end = time.monotonic() + 120 * SLOW
        while True:
            # The update must not go on while the test looks at the disk. In between it gets
            # as much time as that took.
            started = time.monotonic()
            vm.qmp('stop')
            if reached():
                break
            vm.qmp('cont')
            assert time.monotonic() < end, run('journalctl --boot --unit=gneis-update@now.service --output=cat --no-pager')
            time.sleep(time.monotonic() - started)
        vm.process.kill()
        vm.process.wait()

    def has_boot_image(version=GOOD + '+'):
        """All folders of the boot partition are in its first 2 MB, so the rest is not read."""
        file = os.path.join(vm.dir, 'boot-partition')
        with open(file, 'wb') as f:
            f.write(vm.read_disk(boot, 2 ** 21))
            f.truncate(boot_size)
        return f'/gneis_{version}' in sh('mdir', '-b', '-i', file, '::/EFI/Linux', check=False)

    boot, boot_size = vm.partitions()[0][1:]
    assert has_boot_image(system.first)

    with t.check('after a power cut while the new version is written the old one starts', needed=True):
        cut_power_when(lambda: vm.read_disk(root, 4096) != unused)
        vm.restart()
        system.wait_for_start(system.first)
    with t.check('after a power cut at the end of the update too', needed=True):
        cut_power_when(has_boot_image)
        # The worst moment: the boot image has its name and nothing in it.
        vm.change_esp(lambda file: sh('mcopy', '-D', 'o', '-i', file, empty, boot_image(file, GOOD)))
        vm.restart()
        system.wait_for_start(system.first)
    with t.check('and the update can be repeated', needed=True):
        system.update(GOOD)

    def give_up(title, damage):
        run('systemctl poweroff', check=False)
        vm.wait_stopped()
        damage()
        with t.check(title, needed=True):
            for _ in range(3):
                vm.start()
                vm.wait_stopped(120)
            vm.start()
            vm.console.expect(rf'Version {re.escape(GOOD)} did not work, so this is {re.escape(system.first)} again', 90 * SLOW)
            system.wait_for_start(system.first)

    def damage_root():
        offset, = (offset for label, offset, size in vm.partitions() if label == f'gneis_{GOOD}' and size > 2 ** 24)
        vm.flip_byte(offset)

    def damage_boot_image(file):
        efi = os.path.join(vm.dir, 'boot.efi')
        name = boot_image(file, GOOD)
        sh('mcopy', '-n', '-o', '-i', file, name, efi)
        with open(efi, 'rb') as f:
            content = f.read()
        with open(efi, 'wb') as f:
            f.write(flipped(content, len(content) // 2))
        sh('mcopy', '-D', 'o', '-i', file, efi, name)

    give_up('a new version with a damaged root file system is left after three starts', damage_root)
    text = run('gneis update retry', 600)
    assert f'Version {GOOD} is installed' in text, text
    give_up('a new version with a damaged boot image is left after three starts', lambda: vm.change_esp(damage_boot_image))
    with t.check('installed once more, it works'):
        run('gneis update retry', 600)
        system.restart(GOOD)
        system.wait_until_kept(GOOD)


@scenario(start=False, settings=SETTINGS)
def automatic_updates(t):
    """New versions are installed every night, and the system restarts for them by itself."""
    vm = t.vm
    clock = []

    def set_clock(hour):
        """Moves the time server to this time of the next day, and the VM's own clock for its next start."""
        offset = hour * 3600 - time.time() % 86400 + 86400
        for helper in clock:
            helper.terminate()
            helper.wait()
        clock[:] = [vm.helper(os.path.join(HERE, '..', 'lib', 'ntp-server'), vm.host, str(offset))]
        vm.clock = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(time.time() + offset))

    set_clock(DAY)
    system = System(t)
    run = system.run

    def wait_for_hour(hour):
        for _ in range(30 * SLOW):
            if int(run('date -u +%H')) == int(hour):
                return
            time.sleep(1)
        raise AssertionError(run('date; systemctl status systemd-timesyncd'))

    with t.check('the time for the next look at the server is at night'):
        wait_for_hour(DAY)
        text = run('systemctl show gneis-update.timer --property=NextElapseUSecRealtime').strip()
        assert re.search(r' 0[2-4]:\d\d:\d\d ', text), text
    offer(t, 'test')
    with t.check('during the day it installs a new version and does not restart', needed=True):
        run('systemctl start gneis-update@auto.service', 600)
        assert f'version {GOOD} starts with the next restart' in run('gneis status')
    set_clock(NIGHT)
    run('systemctl restart systemd-timesyncd.service')
    wait_for_hour(NIGHT)
    with t.check('at night it restarts', needed=True):
        run('systemctl start gneis-update@auto.service', 600, check=False)
        vm.restart()
        system.wait_for_start(GOOD)
        system.wait_until_kept(GOOD)
