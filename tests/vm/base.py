"""Boot, network, console and SSH access of the vm image."""
import http.client
import os
import re
import socket
import struct
import time

from bench import scenario
from security_key import SecurityKey
from vm import SLOW, TestError, sh

HERE = os.path.dirname(os.path.abspath(__file__))


def reachable(vm, port, source=None, timeout=3):
    """True if a TCP connection from this address of the host side succeeds."""
    try:
        socket.create_connection((vm.address, port), timeout, (source or vm.host, 0)).close()
        return True
    except OSError:
        return False


def wait_for_port(vm, port, timeout=60):
    end = time.monotonic() + timeout * SLOW
    while time.monotonic() < end:
        if reachable(vm, port, timeout=1):
            return
        time.sleep(0.5)
    raise TestError(f'port {port} did not open')


def page(vm, port):
    """What a web server in the VM answers. While a container starts, podman itself holds
    its port for a moment, and a connection from that time never gets an answer."""
    for left in reversed(range(6)):
        try:
            connection = http.client.HTTPConnection(vm.address, port, timeout=5 * SLOW)
            connection.request('GET', '/')
            return connection.getresponse().read().decode()
        except OSError:
            if not left:
                raise
            time.sleep(1)


def serve(vm, *options):
    """DNS for gneis.test and, with a range, DHCP."""
    # With "local" it says that there is no IPv6 address. Without, it refuses the question.
    vm.helper('dnsmasq', '--keep-in-foreground', '--conf-file=/dev/null', f'--interface={vm.tap}', '--except-interface=lo', '--bind-interfaces',
              '--no-resolv', '--no-hosts', '--user=root', '--pid-file=', f'--address=/gneis.test/{vm.host}', '--local=/gneis.test/', *options)


def over_ssh(t):
    """Returns a function like vm.run that runs its command over SSH."""
    def run(command, timeout=30, check=True):
        code, text = t.vm.ssh(t.run.key(), command, timeout=timeout, options=['LogLevel=ERROR'])
        if check and code:
            raise TestError(f'"{command}" ended with {code}\n{text}')
        return text
    return run


def check_confinement(run, programs=None, refused=None):
    """AppArmor refused nothing that a service needs, and every service has its profile.
    A scenario can name programs without one, and what has to be refused. Both are patterns."""
    log = run("journalctl -b -k -o cat --no-pager | grep 'apparmor=\"DENIED\"' | grep -v 'change_profile.*name=\"systemd\"' || :")
    log = '\n'.join(line for line in log.splitlines() if not refused or not re.search(refused, line))
    assert not log.strip(), log
    # A program gets its label before its command line. Read the other way round, a service that
    # starts at this moment would seem to have no profile.
    unconfined = run("""for i in /proc/[0-9]*; do
        [ -e $i/exe ] && command=$(tr '\\0' ' ' <$i/cmdline) && read -r label <$i/attr/apparmor/current || continue
        echo "$label $command"
    done 2>/dev/null | grep '^unconfined'""")
    # The rest is PID 1, a service that it is about to start, with its name in brackets, sshd
    # until it starts the shell, and what an admin does.
    allowed = (r'unconfined (\(\S+\)|(/sbin/init|/usr/lib/systemd/systemd(-executor)?(?= )|'
               r'/usr/sbin/(getty|sshd)|sshd|login|-?sh|tr|grep)\b)')
    others = [line for line in unconfined.splitlines()
              if not re.match(allowed, line) and not (programs and re.match(f'unconfined {programs} ', line))]
    assert not others, '\n'.join(others)


def refused_login(vm, password):
    vm.console.send('\n')
    vm.console.expect(r'login: $', 20 * SLOW)
    vm.console.send('root\n')
    vm.console.expect(r'Password: $', 20 * SLOW)
    vm.console.send(password + '\n')
    # After the third wrong password the program ends, and its last line can get lost.
    vm.console.expect(r'Login incorrect|login: $', 20 * SLOW)


def ipv6_groups(vm):
    """Asks the VM like a switch which IPv6 multicast groups it listens to, and returns its
    answer, or nothing. In raw frames, so this machine needs no IPv6 itself."""
    sender, everybody = (socket.inet_pton(socket.AF_INET6, address) for address in ('fe80::1', 'ff02::1'))
    query = struct.pack('!BBHHH16sBBH', 130, 0, 0, 1000, 0, bytes(16), 2, 125, 0)
    total = sum(struct.unpack('!34H', sender + everybody + struct.pack('!II', len(query), 58) + query))
    query = query[:2] + struct.pack('!H', 0xffff - (total % 0xffff)) + query[4:]
    router_alert = bytes.fromhex('3a00050200000100')
    frame = (bytes.fromhex('33330000000102000000000186dd') + struct.pack('!IHBB', 6 << 28, 8 + len(query), 0, 1) +
             sender + everybody + router_alert + query)
    answer = bytes.fromhex('333300000016' + vm.mac.replace(':', ''))
    with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x86dd)) as wire:
        wire.bind((vm.tap, 0x86dd))

        def listen(seconds):
            end = time.monotonic() + seconds
            while (left := end - time.monotonic()) > 0:
                wire.settimeout(left)
                try:
                    got = wire.recv(2048)
                except TimeoutError:
                    break
                if got[:12] == answer:
                    return got
            return b''

        while listen(3):  # what it says by itself, after an address has changed
            pass
        wire.send(frame)
        return listen(5 * SLOW)


@scenario(start=False)
def nothing_supplied(t):
    """Without any settings the system gets an address, stays locked and has no open port."""
    vm = t.vm
    leases = os.path.join(vm.dir, 'leases')
    serve(vm, f'--dhcp-range={vm.address},{vm.address},255.255.255.0,1h', f'--dhcp-leasefile={leases}',
          f'--dhcp-option=3,{vm.host}', f'--dhcp-option=6,{vm.host}')
    vm.start()
    with t.check('the console says that the system is locked', needed=True):
        vm.console.expect(r'LOCKED: [^\n]*\n[^\n]*\n', 90 * SLOW)
        vm.console.expect(r'login: $', 10 * SLOW)
    with t.check('nobody can log in on the console'):
        for password in ('', 'root', 'gneis'):
            refused_login(vm, password)
    with t.check('it takes an address from DHCP'):
        for _ in range(60 * SLOW):
            if os.path.exists(leases) and vm.mac in open(leases, encoding='ascii').read():
                break
            time.sleep(0.5)
        else:
            raise TestError('no lease')
    with t.check('no TCP port is open, IPv4'):
        assert vm.scan() == [], 'open ports found'
    if os.path.exists('/proc/sys/net/ipv6'):
        with t.check('no TCP port is open, IPv6'):
            assert vm.scan(f'fe80::5054:ff:fe67:6e{vm.index:02x}%{vm.tap}') == [], 'open ports found'
    else:
        t.skip('no TCP port is open, IPv6', 'the test machine has no IPv6')
    with t.check('no UDP port answers'):
        assert vm.scan(udp=True) == [], 'open ports found'
    with t.check('it answers a switch that asks for its IPv6 groups'):
        # The one for its own address. Without an answer nobody would find it there any more.
        assert socket.inet_pton(socket.AF_INET6, f'ff02::1:ff67:6e{vm.index:02x}') in ipv6_groups(vm)


STATIC = '''HOSTNAME=web1
ADDRESS={address}/24
GATEWAY={host}
DNS={host}
NTP=time.gneis.test
'''
HEADLESS = STATIC + 'SSH=on\nSSH_KEY={key}\nSSH_FROM={subnet}\n'


@scenario(start=False, settings=STATIC + 'ROOT_PASSWORD={password}\n')
def console(t):
    """With a password hash: console login, network settings, SSH on request, power button."""
    vm = t.vm
    ahead = 7 * 86400
    serve(vm)
    vm.helper(os.path.join(HERE, '..', 'lib', 'ntp-server'), vm.host, str(ahead))
    started = time.monotonic()
    vm.start()
    with t.check('the login prompt appears', needed=True):
        vm.console.expect(r'login: $', 90 * SLOW)
    t.measure('time from power on to the login prompt', round(time.monotonic() - started), 's')
    with t.check('a wrong password is refused on the console'):
        refused_login(vm, 'wrong horse battery')
    with t.check('login on the console with the supplied password', needed=True):
        vm.console.send('\n')
        vm.login(t.run.password)
    with t.check('no unit failed'):
        for _ in range(60 * SLOW):
            state = vm.run('systemctl is-system-running', check=False).strip()
            if state != 'starting':
                break
            time.sleep(1)
        assert state == 'running', state + '\n' + vm.run('systemctl --failed --plain --no-legend; journalctl -b -p err -o cat --no-pager')
    with t.check('host name and static address'):
        assert vm.run('hostname').strip() == 'web1'
        assert f'inet {vm.address}/24 ' in vm.run('ip -4 addr show')
        assert f'default via {vm.host} ' in vm.run('ip route')
        assert 'scope link' not in vm.run('ip -6 addr show'), 'IPv6 is up although only IPv4 was configured'
    with t.check('the time server is found by name and sets the clock'):
        for _ in range(30 * SLOW):
            difference = int(vm.run('date +%s')) - time.time() - ahead
            if abs(difference) < 10:
                break
            time.sleep(1)
        assert abs(difference) < 10, f'{difference:.0f} s off'
    with t.check('only the local DNS stub listens'):
        lines = [line for line in vm.run('netstat -lntuw').splitlines() if re.match(r'(tcp|udp|raw)', line)]
        assert lines, 'no listener found at all, the check itself is broken'
        others = [line for line in lines if not re.search(r'\s127\.0\.0\.5[34]:53\s', line)]
        assert not others, '\n'.join(others)
        assert 'AF_VSOCK' not in vm.run('cat /proc/net/protocols')
    with t.check('the kernel is locked down and takes only signed modules'):
        assert '[confidentiality]' in vm.run('cat /sys/kernel/security/lockdown')
        assert vm.run('cat /sys/module/module/parameters/sig_enforce').strip() == 'Y'
        assert 'Gneis module' in vm.run('cat /proc/keys')
    with t.check('AppArmor confines every service and refused nothing'):
        check_confinement(vm.run)
        profiles = vm.run('cat /sys/kernel/security/apparmor/profiles')
        assert 'systemd-networkd (enforce)' in profiles and '(complain)' not in profiles, profiles
    with t.check('no setuid or setgid file'):
        found = vm.run(r'find / \( -path /proc -o -path /sys \) -prune -o -type f \( -perm -4000 -o -perm -2000 \) -print')
        assert not found, found
    with t.check('no system path is writable'):
        for path in ('/', '/usr', '/usr/bin', '/usr/lib', '/etc', '/bin', '/sbin', '/lib'):
            assert vm.run(f'touch {path}/test && echo written', check=False).find('written') < 0, path
        writable = {line.split()[1] for line in vm.run('grep -v " ro," /proc/mounts').splitlines()}
        unexpected = [path for path in writable if not re.match(r'/(proc|sys|dev|run|tmp|var)(/|$)', path)]
        assert not unexpected, str(unexpected)

    enable = f"gneis ssh enable --key '{t.run.public_key()}' --from {vm.subnet}"
    with t.check('SSH refuses to start without a key and a subnet'):
        assert 'SSH stays off' in vm.run('gneis ssh enable && echo started', check=False)
        assert 'SSH is off.' in vm.run('gneis ssh status')
        assert not reachable(vm, 22)
    with t.check('SSH refuses RSA and ECDSA keys in the settings'):
        for kind in ('rsa', 'ecdsa'):
            text = vm.run(f"gneis ssh enable --key '{t.run.public_key(kind)}' --from {vm.subnet} && echo started", check=False)
            assert 'started' not in text, text
        assert not reachable(vm, 22)
    with t.check('"gneis ssh enable" turns SSH on', needed=True):
        text = vm.run(enable, 60)
        assert 'SSH is on for root' in text and vm.run('gneis ssh status') in text, text
        wait_for_port(vm, 22, 10)
    with t.check('only port 22 is open'):
        assert vm.scan() == [22]
    with t.check('login with the ed25519 key'):
        code, text = vm.ssh(t.run.key(), 'id -u; hostname')
        assert (code, text.split('\n')[-3:-1]) == (0, ['0', 'web1']), text
    with t.check('other keys are refused'):
        for kind in ('other', 'rsa', 'ecdsa'):
            code, text = vm.ssh(t.run.key(kind), 'echo inside')
            assert code == 255 and 'Permission denied (publickey)' in text, f'{kind}: {text}'
    with t.check('only the public key method is offered'):
        code, text = vm.ssh(t.run.key(), 'echo inside', options=['PubkeyAuthentication=no',
                            'PreferredAuthentications=password,keyboard-interactive,hostbased,gssapi-with-mic'])
        assert code == 255 and 'Permission denied (publickey)' in text, text
    with t.check('login with a security key (ed25519-sk), but not without a touch'):
        key = SecurityKey(vm.dir)
        vm.run(f"gneis ssh enable --key '{key.public_key}'", 60)
        agent = [f'IdentityAgent={key.agent}']
        code, text = vm.ssh(key.file, 'hostname', options=agent)
        assert (code, text.split('\n')[-2]) == (0, 'web1'), text
        key.touched = False
        code, text = vm.ssh(key.file, 'echo inside', options=agent)
        assert code == 255 and 'Permission denied (publickey)' in text, text
        vm.run(enable, 60)
    with t.check('forwarding is refused'):
        code, text = vm.ssh(t.run.key(), '', options=[('-W', '127.0.0.53:53')])
        assert code and 'administratively prohibited' in text, text
        code, text = vm.ssh(t.run.key(), 'echo inside', options=['ExitOnForwardFailure=yes', ('-R', '0:127.0.0.1:1')])
        assert code and 'inside' not in text, text
    with t.check('SSH is closed for other subnets'):
        assert reachable(vm, 22), 'not even open for the management subnet'
        assert not reachable(vm, 22, vm.foreign)
    with t.check('"gneis ssh disable" closes it again'):
        vm.run('gneis ssh disable', 60)
        assert 'SSH is off.' in vm.run('gneis ssh status')
        assert not reachable(vm, 22)
        assert vm.scan() == []
    with t.check('settings survive "gneis apply"'):
        vm.run('gneis apply', 60)
        assert vm.run('hostname').strip() == 'web1'
        assert not reachable(vm, 22)

    time.sleep(5 * SLOW)
    memory = dict(re.findall(r'(\w+):\s+(\d+) kB', vm.run('cat /proc/meminfo')))
    t.measure('RAM in use when idle', round((int(memory['MemTotal']) - int(memory['MemAvailable'])) / 1024), 'MB')
    with t.check('"gneis edit" refuses a wrong value and applies a right one'):
        vm.console.send('gneis edit; echo "result $?"\n')
        vm.console.expect('HOSTNAME=web1', 20 * SLOW)
        vm.console.send(':%s/web1/not_valid/\r:wq\r')
        vm.console.expect(r'HOSTNAME is not a valid host name\s+Nothing was changed\. Edit again\? \[Y/n\] $', 20 * SLOW)
        vm.console.send('\n')
        vm.console.expect('HOSTNAME=not_valid', 20 * SLOW)
        vm.console.send(':%s/not_valid/web2/\r:wq\r')
        assert vm.console.expect(r'result (\d+)', 60 * SLOW).group(1) == '0'
        assert vm.run('hostname').strip() == 'web2'
    with t.check('"gneis password" sets another password'):
        password = r"it's\c $HOME `id`"  # nothing in it may be special for a shell
        vm.console.send('gneis password; echo "result $?"\n')
        for prompt in (r'New console password: $', r'Again: $'):
            vm.console.expect(prompt, 10 * SLOW)
            vm.console.send(password + '\n')
        assert vm.console.expect(r'result (\d+)', 20 * SLOW).group(1) == '0'
        vm.console.send('exit\n')
        for other in ('', t.run.password):
            refused_login(vm, other)
        vm.login(password)
    with t.check('the power button shuts it down'):
        vm.qmp('system_powerdown')
        vm.wait_stopped(60)


@scenario(settings=HEADLESS)
def headless(t):
    """With SSH=on and a key: SSH works from the first boot, without a console."""
    vm = t.vm
    with t.check('SSH opens by itself', needed=True):
        wait_for_port(vm, 22, 90)
    with t.check('login with the key'):
        code, text = vm.ssh(t.run.key(), 'gneis status')
        assert code == 0 and 'SSH           on for' in text, text
    with t.check('the console shows the fingerprint of the host key'):
        shown = vm.console.expect(r'Host key: (SHA256:\S+)', 60 * SLOW).group(1)
        assert shown in sh('ssh-keygen', '-lf', os.path.join(vm.dir, 'known_hosts'))
    with t.check('without a password hash nobody can log in on the console'):
        refused_login(vm, '')
        refused_login(vm, t.run.password)
    with t.check('no unit failed'):
        code, text = vm.ssh(t.run.key(), 'systemctl is-system-running --wait || systemctl --failed --plain --no-legend')
        assert text.strip() == 'running', text
    with t.check('restart over SSH'):
        vm.ssh(t.run.key(), 'systemctl reboot')
        vm.wait_stopped(60)


@scenario(settings='ADDRESS=10.77.1.10\nSSH=maybe\nROOT_PASSWORD=secret\nCOLOUR=blue\n')
def refused_settings(t):
    """Invalid settings are refused as a whole and the console says why. Better ones from the host
    are the way back in."""
    vm = t.vm
    with t.check('the console lists the problems and stays locked', needed=True):
        vm.console.expect(r'The settings passed by the host were refused', 90 * SLOW)
        text = vm.console.expect(r'LOCKED: ', 10 * SLOW)
        shown = text.string[:text.start()]
        for word in ('ADDRESS', 'SSH', 'ROOT_PASSWORD', 'COLOUR'):
            assert word in shown, f'{word} is not mentioned:\n{shown}'
        assert 'secret' not in shown, 'the console shows the refused password'
    with t.check('nobody can log in on the console'):
        vm.console.expect(r'login: $', 10 * SLOW)
        refused_login(vm, 'secret')
    vm.kill()
    t.change_settings(HEADLESS)
    vm.start()
    with t.check('new settings from the host open SSH at the next start'):
        wait_for_port(vm, 22, 90)
        assert over_ssh(t)('hostname').strip() == 'web1'
