"""Modules: what the system refuses, and that a module leaves nothing behind."""
import base64
import json
import os
import re
import shutil
import struct
import tempfile
import time

from base import HEADLESS, HERE, check_confinement, over_ssh, page, reachable, serve, wait_for_port
from bench import scenario
from logs import certificate
from vm import SLOW, sh

# No update at night, because two changes at once are refused.
MODULES = HEADLESS + 'UPDATE_URL=https://updates.gneis.test\nUPDATE=manual\n'
# What the state of a system is made of, as commands that print one thing per line.
STATE = {
    'files': r"find / \( -path /proc -o -path /sys -o -path /dev/pts \) -prune -o -print",
    'mounts': "cut -d ' ' -f 1-4 /proc/mounts | sed 's/,size=[0-9]*k,nr_inodes=[0-9]*//'",
    'firewall': 'nft --stateless list ruleset',
    'kernel settings': 'cd /proc/sys; find fs kernel net user vm -type f | while read -r i; do echo "$i $(cat $i 2>/dev/null)"; done',
    'kernel modules': "cut -d ' ' -f 1 /proc/modules",
    'AppArmor profiles': 'cat /sys/kernel/security/apparmor/profiles',
    'units': "systemctl list-units --all --plain --no-legend | awk '{ print $1, $2, $3, $4 }'",
    'interfaces': 'ip -o link | cut -d @ -f 1; ip route show table all',
    'control groups': 'find /sys/fs/cgroup -type d',
    'processes': 'for i in /proc/[0-9]*; do [ ! -e $i/exe ] || tr "\\0" " " <$i/cmdline; echo; done',
}
# What changes by itself on a running system or with every start.
VOLATILE = re.compile(
    r'/run/(log/|systemd/(journal|transient|units|ask-password|netif|timesync|propagate|inaccessible|tpm-rng)|udev/|cryptsetup)'
    r'|/var/(log/|lib/(systemd/|gneis/ssh|gneis/update-checked$|private$|gneis-fetch$|gneis/modules$)|tmp/)|/tmp/|/run/gneis/fetch'
    r'|^fs/\S*(-nr|-state)|^fs/(epoll|binfmt)|^kernel/(random|ns_last_pid|pty|tainted|hostname)|^net/netfilter/nf_conntrack_(count|max|buckets)'
    # A random number, and limits that the kernel takes from the free RAM at the start.
    r'|^net/ipv4/(tcp_fastopen_key|tcp_[rw]?mem|udp_mem|inet_peer_threshold) |^vm/(user_reserve|min_free)_kbytes '
    r'|^kernel/threads-max |^user/max_(?!user_)[a-z]+_namespaces |^(fs/inotify|user)/max_(user|inotify)_watches '
    r'|session-|sshd|run-|systemd-(tmpfiles-clean|journal)|gneis(-|\\x2d)(fetch|update|verify)|/dev/|\.device |-sh|^\S*(cat|tr|find|ps|sh) ')
# What a module leaves until the next restart, all of it without any effect: empty
# directories, units that ran once, the slices that systemd made for its units, and
# the message that it was not activated.
UNTIL_RESTART = re.compile(
    r'^files: \+ /run/(containerd|extensions|gneis/(lock|modules|problems)|netns|systemd/(dissect-root|dynamic-uid|nspawn(/locks)?|sysext))$'
    r'|^units: . (gneis-modules(-start)?|systemd-sysext|systemd-networkd-wait-online)\.service |^units: . network-online\.target '
    r'|^units: \+ system-\S+\.slice '
    r'|^control groups: \+ /sys/fs/cgroup/system\.slice/system-[^/]+\.slice$')


def snapshot(run):
    return {name: set(filter(None, map(str.strip, run(command, 120, check=False).splitlines())))
            for name, command in STATE.items()}


def differences(before, after):
    lines = []
    for name in STATE:
        lines += [f'{name}: + {line}' for line in sorted(after[name] - before[name]) if not VOLATILE.search(line)]
        lines += [f'{name}: - {line}' for line in sorted(before[name] - after[name]) if not VOLATILE.search(line)]
    return lines


def check_removed(t, run, before):
    """Compares a system without modules to a snapshot from the time before the first one."""
    with t.check('"gneis module remove" leaves nothing behind'):
        time.sleep(2 * SLOW)
        left = [line for line in differences(before, snapshot(run)) if not UNTIL_RESTART.search(line)]
        assert not left, '\n'.join(left)
    run('systemctl reboot', check=False)
    t.vm.restart()
    with t.check('after a restart the system is exactly as it was before'):
        wait_for_port(t.vm, 22, 90)
        run('systemctl is-system-running --wait || :', 60)
        left = differences(before, snapshot(run))
        assert not left, '\n'.join(left)


def partitions(image):
    """Offset and size of each partition in the content of a disk image."""
    result = []
    for number in range(128):
        entry = image[1024 + number * 128:1024 + (number + 1) * 128]
        if entry[:16] != bytes(16):
            first, last = struct.unpack('<QQ', entry[32:48])
            result.append((first * 512, (last - first + 1) * 512))
    return result


def with_foreign_signature(image, directory):
    """The same image, signed with a key that this system does not know."""
    offset, size = partitions(image)[2]
    signature = json.loads(image[offset:offset + size].rstrip(b'\0'))
    certificate(directory, 'foreign')
    with open(os.path.join(directory, 'hash'), 'w', encoding='ascii') as f:
        f.write(signature['rootHash'])
    sh('openssl', 'smime', '-sign', '-binary', '-noattr', '-nocerts', '-md', 'sha256', '-in', 'hash', '-inkey', 'foreign.key',
       '-signer', 'foreign.crt', '-outform', 'DER', '-out', 'signature', cwd=directory)
    with open(os.path.join(directory, 'signature'), 'rb') as f:
        signature['signature'] = base64.b64encode(f.read()).decode()
    return image[:offset] + json.dumps(signature).encode().ljust(size, b'\0') + image[offset + size:]


def flipped(image, offset):
    return image[:offset] + bytes([image[offset] ^ 0xff]) + image[offset + 1:]


def start_server(t, name, directory):
    """An HTTPS server whose certificate comes from this authority, see certificates()."""
    files = [os.path.join(t.vm.dir, file) for file in (f'{name}-server.crt', f'{name}-server.key')]
    server = t.vm.helper(os.path.join(HERE, '..', 'lib', 'file-server'), t.vm.host, '443', *files, directory)
    time.sleep(1)
    return server


def offer(t, name=''):
    """Lets the update server offer the files in this directory of the images, as links, because
    they are large. Returns its directory."""
    target = tempfile.mkdtemp(dir=t.vm.dir, prefix='published-')
    shutil.copytree(os.path.join(os.path.dirname(t.run.image), name, 'server'), target,
                    copy_function=os.symlink, dirs_exist_ok=True)
    link = os.path.join(t.vm.dir, 'published')
    os.symlink(target, link + '.new')
    os.replace(link + '.new', link)
    return link


def replace(path, content):
    """Puts a file in the place of a link, so that the original stays."""
    with open(path + '.new', 'wb') as f:
        f.write(content)
    os.replace(path + '.new', path)


def certificates(t):
    for name in ('authority', 'stranger'):
        certificate(t.vm.dir, name, '-addext', 'basicConstraints=critical,CA:TRUE')
        certificate(t.vm.dir, f'{name}-server', '-CA', f'{name}.crt', '-CAkey', f'{name}.key',
                    '-addext', 'subjectAltName=DNS:updates.gneis.test,DNS:registry.gneis.test')


def upload(t, content, target):
    file = os.path.join(t.vm.dir, 'upload')
    with open(file, 'wb') as f:
        f.write(content)
    with open(file, 'rb') as f:
        code, text = t.vm.ssh(t.run.key(), f'cat >{target}', stdin=f, timeout=60, options=['LogLevel=ERROR'])
    assert code == 0, text


def write(run, path, text):
    run(f"cat >{path} <<'END'\n{text}END")


def server_certificate(t, name, *hosts):
    """A certificate from the authority of the test for a service in the VM, NAME.crt and NAME.key."""
    certificate(t.vm.dir, name, '-CA', 'authority.crt', '-CAkey', 'authority.key',
                '-addext', 'subjectAltName=' + ','.join(f'DNS:{host}' for host in hosts))


def start_with_server(t, published):
    """Starts the VM with an update server that it trusts. Returns the function that runs its commands."""
    run = over_ssh(t)
    certificates(t)
    serve(t.vm)
    start_server(t, 'authority', published)
    t.vm.start()
    with t.check('SSH opens', needed=True):
        wait_for_port(t.vm, 22, 90)
    run('mkdir -p /etc/gneis/certificates')
    with open(os.path.join(t.vm.dir, 'authority.crt'), encoding='ascii') as f:
        write(run, '/etc/gneis/certificates/test.crt', f.read())
    run('gneis apply', 60)
    run('systemctl is-system-running --wait || :', 60)
    return run


def used_memory(run):
    total, available = map(int, run("awk '/MemTotal|MemAvailable/ { print $2 }' /proc/meminfo").split())
    return round((total - available) / 1024)


def check_services(run):
    """Nothing failed, and systemd did not have to start anything a second time."""
    text = run('gneis status')
    assert 'Failed units  none' in text, text
    services = run("systemctl show --property=Id,NRestarts '*.service'").strip().split('\n\n')
    again = [text.split() for text in services if 'NRestarts=0' not in text and 'gneis-log.service' not in text]
    assert services and not again, again


def try_module(t, name, prepare, works, refused=None):
    """Installs a module, sets it up, uses it, restarts the system, uses it again and removes it.
    With what AppArmor has to refuse in between, see check_confinement()."""
    run = start_with_server(t, os.path.join(os.path.dirname(t.run.image), 'server'))
    before, memory = snapshot(run), used_memory(run)
    with t.check(f'"gneis module add {name}" installs it', needed=True):
        text = run(f'gneis module add --yes {name}', 180)
        assert 'does not work' not in text and re.search(rf'^{name} +active ', run('gneis module list'), re.M), text
    prepare(run)
    works(run)
    with t.check('all its services run'):
        check_services(run)
    t.measure(f'more RAM in use with {name}', used_memory(run) - memory, 'MB')
    with t.check('AppArmor confines every service and refused nothing else'):
        check_confinement(run, refused=refused)
    run('systemctl reboot', check=False)
    t.vm.restart()
    with t.check('it is still active after a restart', needed=True):
        wait_for_port(t.vm, 22, 90)
        assert re.search(rf'^{name} +active ', run('gneis module list'), re.M)
        text = run('systemctl is-system-running --wait || systemctl --failed --plain --no-legend', 60).strip()
        assert text == 'running', text
    works(run)
    with t.check('all its services run, and AppArmor refused nothing else'):
        check_services(run)
        check_confinement(run, refused=refused)
    # What the test let through the firewall is a setting and has nothing to do with the module.
    for rule in run('gneis port').splitlines():
        run(f'gneis port close {rule}')
    run(f'gneis ssh enable --from {t.vm.subnet}', 60)
    run(f'gneis module remove --yes {name}', 120)
    check_removed(t, run, before)


@scenario(start=False, settings=MODULES)
def modules(t):
    """The example module: refused, downloaded, installed, used, restarted and removed."""
    vm, run = t.vm, over_ssh(t)
    images = os.path.join(os.path.dirname(t.run.image), 'server')
    other_version = os.path.join(os.path.dirname(t.run.image), 'test', 'server')
    name = next(file for file in os.listdir(images) if file.startswith('example_'))
    with open(os.path.join(images, name), 'rb') as f:
        image = f.read()
    with open(os.path.join(other_version, 'example_99.0.0.raw'), 'rb') as f:
        newer = f.read()
    published = offer(t)
    certificates(t)
    serve(vm)
    vm.start()

    def refused(command, reason):
        text = run(f'{command} && echo it was installed', 120, check=False)
        assert 'it was installed' not in text and re.search(reason, text), text
        assert run('gneis module list | grep -c active || :').strip() == '0', 'a module is active'
        assert not run('ls /run/extensions /var/lib/gneis/modules /var/lib/gneis-fetch 2>/dev/null | grep raw || :'), 'files stay'

    with t.check('SSH opens', needed=True):
        wait_for_port(vm, 22, 90)
    with t.check('nothing is installed'):
        assert re.search(r'^podman +- ', run('gneis module list'), re.M)
        assert 'Modules       none' in run('gneis status')
        assert not run('ls /usr/lib/gneis/modules 2>/dev/null || :')
    run('mkdir -p /etc/gneis/certificates')
    with open(os.path.join(vm.dir, 'authority.crt'), encoding='ascii') as f:
        run(f"cat >/etc/gneis/certificates/updates.crt <<'END'\n{f.read()}END")
    run('gneis apply', 60)
    run('systemctl is-system-running --wait || :', 60)
    before = snapshot(run)
    data, tree, signature = partitions(image)
    without = os.path.join(vm.dir, 'unsigned.raw')
    shutil.copyfile(os.path.join(images, name), without)
    sh('sfdisk', '--quiet', '--delete', without, '3')
    with open(without, 'rb') as f:
        unsigned = f.read()
    bad = r'damaged or not signed with the key of this system'
    for title, content, reason in (
            ('without a signature', unsigned, bad),
            ('signed with another key', with_foreign_signature(image, vm.dir), bad),
            ('with one changed byte in its hash tree', flipped(image, tree[0] + 4096 + 16), bad),
            ('with one changed byte in its signature', flipped(image, signature[0] + 200), bad),
            ('that was cut off', image[:len(image) // 2], bad),
            ('for another version of the system', newer, r'it was made for version 99\.0\.0, this is ')):
        with t.check(f'a module {title} is refused'):
            upload(t, content, '/var/tmp/module.raw')
            refused('gneis module add --yes /var/tmp/module.raw', reason)
    with t.check('a module with one changed byte is refused, in whichever block of its files it is'):
        for offset in range(data[0] + 1040, data[0] + data[1], 4096):
            upload(t, flipped(image, offset), '/var/tmp/module.raw')
            refused('gneis module add --yes /var/tmp/module.raw', 'it is damaged')
    run('rm /var/tmp/module.raw')
    with t.check('a folder cannot be added as an extension'):
        for path in ('/var/lib/extensions', '/etc/extensions'):
            assert 'Read-only file system' in run(f'mkdir -p {path}/evil', check=False), path

    with t.check('nothing is downloaded from a server with a certificate of somebody else'):
        server = start_server(t, 'stranger', published)
        refused('gneis module add --yes example', r'certificate|SSL|the download failed')
        server.terminate()
        server.wait()
    start_server(t, 'authority', published)
    with t.check('a changed module on the update server is refused'):
        replace(os.path.join(published, name), flipped(image, data[0] + data[1] // 2))
        refused('gneis module add --yes example', r'the download failed')
    with t.check('a list of files that is not signed with the update key is refused'):
        with open(os.path.join(published, 'SHA256SUMS'), encoding='ascii') as f:
            text = f.read()
        text = re.sub(r'\S+(?=  ' + re.escape(name) + ')', sh('sha256sum', os.path.join(published, name)).split()[0], text)
        replace(os.path.join(published, 'SHA256SUMS'), text.encode())
        refused('gneis module add --yes example', r'the download failed')
    offer(t)

    with t.check('"gneis module add" shows what changes and installs it', needed=True):
        text = run('gneis module add example </dev/null', 120, check=False)
        assert 'nothing was changed' in text, text
        assert 'net.ipv4.conf.all.arp_ignore = 2 (without the module: 1)' in text and 'tcp dport 8080 accept' in text, text
        text = run('gneis module add --yes example', 120)
        assert 'example is installed.' in text, text
        assert re.search(r'^example +active ', run('gneis module list'), re.M)
    with t.check('its port is closed until the admin opens it, and only for that subnet'):
        assert not reachable(vm, 8080)
        run(f'gneis port open 8080/tcp --from {vm.subnet}')
        assert reachable(vm, 8080) and not reachable(vm, 8080, vm.foreign)
        assert run('gneis port').strip() == f'8080/tcp --from {vm.subnet}'
    check_example(t, run, 'the example module works')
    with t.check('AppArmor confines every service and refused nothing'):
        check_confinement(run)
    run('systemctl reboot', check=False)
    vm.restart()
    with t.check('it is still active after a restart', needed=True):
        wait_for_port(vm, 22, 90)
        assert re.search(r'^example +active ', run('gneis module list'), re.M)
        assert reachable(vm, 8080) and not reachable(vm, 8080, vm.foreign)
        text = run('systemctl is-system-running --wait || systemctl --failed --plain --no-legend', 60).strip()
        assert text == 'running', text
    check_example(t, run, 'and works')
    with t.check('AppArmor refused nothing at the start'):
        check_confinement(run)
    with t.check('"gneis port close" closes the port'):
        run(f'gneis port close 8080/tcp --from {vm.subnet}')
        assert not reachable(vm, 8080)
    with t.check('a module that was changed on the disk is not activated at the start', needed=True):
        run('echo Greetings from >/var/lib/example/greeting')
        upload(t, flipped(image, tree[0] + 4096 + 16), f'/var/lib/gneis/modules/{name}')
        run('systemctl reboot', check=False)
        vm.restart()
        vm.console.expect(r'The module example was not activated: it is damaged or not signed', 90 * SLOW)
        wait_for_port(vm, 22, 90)
        assert re.search(r'^example +NOT ACTIVE', run('gneis module list'), re.M)
    with t.check('after removing and adding it again it still has its data', needed=True):
        assert 'its data stays' in run('gneis module remove --yes example', 60)
        assert not re.search(r'^example', run('gneis module list'), re.M)
        run('gneis module add --yes example', 120)
        assert run('cat /var/lib/example/greeting').strip() == 'Greetings from'
    with t.check('"gneis module show" says what it changes'):
        text = run('gneis module show example')
        assert 'a web server that greets' in text and 'arp_ignore = 2 (without the module: 1)' in text, text
    with t.check('"gneis module remove --keep-data" keeps its data', needed=True):
        text = run('gneis module remove --yes --keep-data example', 60)
        assert 'deletes' not in text and run('cat /var/lib/example/greeting').strip() == 'Greetings from', text
        run('gneis module add --yes example', 120)
        assert run('cat /var/lib/example/greeting').strip() == 'Greetings from'
    run('gneis module remove --yes example', 60)
    check_removed(t, run, before)


def check_example(t, run, title):
    with t.check(title):
        greeting = page(t.vm, 8080)
        assert greeting == 'Hello from web1\n', greeting
        assert run('cat /proc/sys/net/ipv4/conf/all/arp_ignore').strip() == '2', 'the kernel setting is missing'
        assert re.search(r'^veth ', run('cat /proc/modules'), re.M), 'the kernel module is missing'
        text = run('cat /sys/kernel/security/apparmor/profiles')
        assert 'example (enforce)' in text, text
