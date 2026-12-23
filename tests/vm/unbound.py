"""The module unbound: a DNS server for the network."""
from base import reachable, wait_for_port
from bench import scenario
from modules import MODULES, try_module, write
from vm import SLOW, sh

# The server of the test has no signatures. Only one of its two domains is allowed to.
CONFIG = '''server:
  interface: ADDRESS
  access-control: SUBNET allow
  local-zone: "test." nodefault
  domain-insecure: "gneis.test"
forward-zone:
  name: "gneis.test"
  forward-addr: HOST
forward-zone:
  name: "unsigned.test"
  forward-addr: HOST
'''


@scenario(start=False, settings=MODULES)
def unbound(t):
    """unbound: answers for this system and for a subnet, and none without a valid signature."""
    vm = t.vm

    def ask(name):
        return sh('timeout', str(10 * SLOW), 'busybox', 'nslookup', name, vm.address, check=False)

    def prepare(run):
        with t.check('at first only this system can ask it'):
            assert not reachable(vm, 53)
            assert 'server can' in ask('updates.gneis.test') or 'timed out' in ask('updates.gneis.test')
        write(run, '/etc/gneis/unbound/lan.conf', CONFIG.replace('ADDRESS', vm.address).replace('SUBNET', vm.subnet).replace('HOST', vm.host))
        run('systemctl restart unbound', 60)
        for protocol in ('udp', 'tcp'):
            run(f'gneis port open 53/{protocol} --from {vm.subnet}')
        with t.check('this system can use it for itself'):
            run("sed -i 's/^DNS=.*/DNS=127.0.0.1/' /etc/gneis/gneis.conf && gneis apply", 60)
            assert run('cat /run/systemd/resolve/resolv.conf | grep ^nameserver').split() == ['nameserver', '127.0.0.1']

    def works(run):
        with t.check('a client in the subnet gets an answer, others do not'):
            wait_for_port(vm, 53, 60)
            text = ask('updates.gneis.test')
            assert f'Address: {vm.host}' in text, text
            assert not reachable(vm, 53, vm.foreign)
        with t.check('an answer without a valid signature is refused'):
            text = ask('host.unsigned.test')
            assert 'SERVFAIL' in text, text
        with t.check('this system finds the update server with it'):
            text = run('gneis update', 300)
            assert 'There is no newer version' in text, text

    try_module(t, 'unbound', prepare, works)
