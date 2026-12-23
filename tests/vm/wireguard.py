"""The module wireguard: a tunnel from another machine."""
import os
import subprocess
import time

from base import reachable
from bench import scenario
from modules import MODULES, try_module, write
from vm import SLOW, TestError, sh

DEVICE = '''[NetDev]
Name=wg0
Kind=wireguard

[WireGuard]
PrivateKey=OWN
ListenPort=51820

[WireGuardPeer]
PublicKey=OTHER
AllowedIPs=10.9.0.2/32
'''
NETWORK = '''[Match]
Name=wg0

[Network]
Address=10.9.0.1/24
'''


@scenario(start=False, settings=MODULES)
def wireguard(t):
    """wireguard: SSH through a tunnel, and nothing for a machine with another key."""
    vm = t.vm

    def through_tunnel():
        code, text = vm.ssh(t.run.key(), 'cat /proc/sys/kernel/hostname', address='10.9.0.1', source='10.9.0.2',
                            options=['LogLevel=ERROR'], timeout=5)
        return code == 0 and text.strip() == 'web1'

    def tunnel(key, public):
        """The other end, a program in the test container."""
        with open(os.path.join(vm.dir, 'tunnel.key'), 'w', encoding='ascii') as f:
            f.write(key)
        process = vm.helper('wireguard-go', '--foreground', 'wgtest')
        for _ in range(50):
            if 'wgtest' in sh('ip', '-o', 'link'):
                break
            time.sleep(0.1)
        sh('wg', 'set', 'wgtest', 'private-key', os.path.join(vm.dir, 'tunnel.key'), 'peer', public,
           'allowed-ips', '10.9.0.1/32', 'endpoint', f'{vm.address}:51820')
        sh('ip', 'address', 'add', '10.9.0.2/24', 'dev', 'wgtest')
        sh('ip', 'link', 'set', 'wgtest', 'up')
        return process

    def new_key():
        key = sh('wg', 'genkey')
        return key, subprocess.run(['wg', 'pubkey'], input=key, stdout=subprocess.PIPE, text=True, check=True).stdout.strip()

    own, other, stranger = new_key(), new_key(), new_key()

    def prepare(run):
        write(run, '/etc/gneis/wireguard/wg0.netdev', DEVICE.replace('OWN', own[0].strip()).replace('OTHER', other[1]))
        write(run, '/etc/gneis/wireguard/wg0.network', NETWORK)
        with t.check('"systemctl reload gneis-wireguard" makes the tunnel'):
            run('systemctl reload gneis-wireguard', 60)
            for _ in range(20 * SLOW):
                if 'inet 10.9.0.1/24' in run('ip address show dev wg0', check=False):
                    break
                time.sleep(0.5)
            else:
                raise TestError(run('ip address; journalctl --boot --no-pager --unit=gneis-wireguard --unit=systemd-networkd'))
        with t.check('its key is only for root and systemd-networkd'):
            assert run('stat -c "%a %U %G" /run/systemd/network/70-wireguard-wg0.netdev').strip() == '640 root systemd-network'
        process = tunnel(stranger[0], own[1])
        with t.check('a machine with another key gets no answer'):
            assert not through_tunnel()
            assert 'latest handshake' not in sh('wg', 'show', 'wgtest')
        process.terminate()
        process.wait()
        tunnel(other[0], own[1])
        with t.check('what comes through the tunnel meets the firewall'):
            assert not through_tunnel() and 'latest handshake' in sh('wg', 'show', 'wgtest')
        run(f"gneis ssh enable --from '{vm.subnet} 10.9.0.0/24'", 60)

    def works(run):
        with t.check('SSH works through the tunnel'):
            for _ in range(20):
                if through_tunnel():
                    break
            else:
                raise TestError(sh('wg', 'show', 'wgtest') + run('wg show; nft list ruleset'))
        with t.check('only from the addresses that are allowed'):
            assert not reachable(vm, 22, vm.foreign)

    try_module(t, 'wireguard', prepare, works)
