"""The journal: copied to a log server, kept over restarts and limited in size."""
import os
import re
import time

from base import HEADLESS, HERE, check_confinement, over_ssh, serve, wait_for_port
from bench import scenario
from vm import SLOW, TestError, sh


def certificate(directory, name, *options):
    """Makes a throwaway certificate and its key, NAME.crt and NAME.key."""
    sh('openssl', 'req', '-x509', '-config', '/dev/null', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-noenc',
       '-days', '30', '-subj', f'/CN={name}', '-keyout', f'{name}.key', '-out', f'{name}.crt', *options, cwd=directory)


def wait_for_text(text, file, timeout=90):
    """Waits until a file on the host side contains this text."""
    end = time.monotonic() + timeout * SLOW
    while time.monotonic() < end:
        if os.path.exists(file):
            with open(file, 'rb') as f:
                if text.encode() in f.read():
                    return
        time.sleep(0.5)
    raise TestError(f'"{text}" did not appear in {os.path.basename(file)}')


@scenario(start=False, settings=HEADLESS + 'LOG_URL=https://log.gneis.test\n')
def log_server(t):
    """The journal goes to the log server, but only to the right one, and stays here as well."""
    vm, run = t.vm, over_ssh(t)
    received, server_log = os.path.join(vm.dir, 'received'), os.path.join(vm.logs, 'log-server.log')
    for name in ('authority', 'stranger'):
        certificate(vm.dir, name, '-addext', 'basicConstraints=critical,CA:TRUE')
        certificate(vm.dir, f'{name}-server', '-CA', f'{name}.crt', '-CAkey', f'{name}.key',
                    '-addext', 'subjectAltName=DNS:log.gneis.test')
    certificate(vm.dir, 'client', '-CA', 'authority.crt', '-CAkey', 'authority.key')

    def start_server(name):
        files = [os.path.join(vm.dir, file) for file in (f'{name}-server.crt', f'{name}-server.key', 'authority.crt')]
        return vm.helper(os.path.join(HERE, '..', 'lib', 'log-server'), vm.host, '19532', *files, received)

    def copy(name, target):
        with open(os.path.join(vm.dir, name), encoding='ascii') as f:
            run(f"cat >/etc/gneis/{target} <<'END'\n{f.read()}END")

    serve(vm)
    vm.start()
    with t.check('SSH opens', needed=True):
        wait_for_port(vm, 22, 90)
    with t.check('it goes on trying while the log server is away'):
        for _ in range(60 * SLOW):
            restarts = int(run('systemctl show -P NRestarts gneis-log.service'))
            if restarts > 2:
                break
            time.sleep(1)
        state = run('systemctl show -P ActiveState gneis-log.service').strip()
        assert restarts > 2 and state in ('activating', 'active'), f'{restarts} restarts, {state}'
    with t.check('a log server with a certificate of somebody else gets nothing'):
        server = start_server('stranger')
        wait_for_text('refused: ', server_log)
        assert not os.path.exists(received), 'it got the journal'
        server.terminate()
        server.wait()
    with t.check('the right one gets the journal from the first message on', needed=True):
        start_server('authority')
        run('mkdir -p /etc/gneis/certificates')
        copy('authority.crt', 'certificates/log.crt')
        copy('client.crt', 'log-client.crt')
        copy('client.key', 'log-client.key')
        run('gneis apply', 60)
        run('echo first-marker | systemd-cat -t test')
        wait_for_text('MESSAGE=first-marker\n', received)
        wait_for_text('Linux version ', received)
        assert 'log.gneis.test:19532, running' in run('gneis status')
    with t.check('messages from the time without a log server arrive later'):
        vm.helpers[-1].terminate()
        vm.helpers[-1].wait()
        run('echo second-marker | systemd-cat -t test')
        time.sleep(5 * SLOW)
        start_server('authority')
        wait_for_text('MESSAGE=second-marker\n', received)
    with t.check('AppArmor refused nothing'):
        check_confinement(run)
    run('systemctl reboot', check=False)
    vm.restart()
    with t.check('after a restart the journal is still there and has its size limit'):
        wait_for_port(vm, 22, 90)
        assert run('journalctl -b -1 -t test -o cat').split() == ['first-marker', 'second-marker']
        assert re.search(r'System Journal \(/var/log/journal/\w+\) is [\d.]+M, max 200M,', run('journalctl -b -u systemd-journald -o cat'))
    with t.check('the upload goes on where it stopped'):
        run('echo third-marker | systemd-cat -t test')
        wait_for_text('MESSAGE=third-marker\n', received)
        with open(received, 'rb') as f:
            assert f.read().count(b'MESSAGE=first-marker\n') == 1, 'it sent everything again'
