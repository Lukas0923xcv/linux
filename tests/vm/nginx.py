"""The module nginx: pages over HTTPS, and requests passed on to another machine."""
import os
import time

from base import reachable, wait_for_port
from bench import scenario
from modules import MODULES, server_certificate, try_module, upload, write
from vm import SLOW, TestError, sh

NAME = 'web1.gneis.test'
CONFIG = '''server {
    listen 80;
    return 301 https://$host$request_uri;
}
server {
    listen 443 ssl;
    server_name web1.gneis.test;
    ssl_certificate /etc/gneis/nginx/web.crt;
    ssl_certificate_key /etc/gneis/nginx/web.key;
    root /var/lib/nginx;
    add_header Answer first;
    location /releases/ {
        proxy_pass https://HOST/;
        proxy_connect_timeout 2s;
    }
}
'''


@scenario(start=False, settings=MODULES)
def nginx(t):
    """nginx: a page over HTTPS, a changed configuration, one with a mistake, and a proxy."""
    vm = t.vm
    config = CONFIG.replace('HOST', vm.host)

    def get(path, *options, source=None):
        return sh('curl', '--silent', '--show-error', '--fail', '--max-time', str(10 * SLOW), '--location', '--interface', source or vm.host,
                  '--cacert', os.path.join(vm.dir, 'authority.crt'), '--resolve', f'{NAME}:80:{vm.address}',
                  '--resolve', f'{NAME}:443:{vm.address}', *options, f'http://{NAME}{path}')

    def prepare(run):
        with t.check('it runs, and answers nothing without a configuration'):
            assert run('systemctl is-active nginx.service').strip() == 'active'
            assert not reachable(vm, 80) and not reachable(vm, 443)
        server_certificate(t, 'web', NAME)
        for name in ('web.crt', 'web.key'):
            with open(os.path.join(vm.dir, name), 'rb') as f:
                upload(t, f.read(), f'/etc/gneis/nginx/{name}')
        write(run, '/etc/gneis/nginx/web.conf', config)
        write(run, '/var/lib/nginx/index.html', 'Hello over HTTPS\n')
        run('chmod -R a+rX /var/lib/nginx')
        run('systemctl reload nginx', 60)
        for port in (80, 443):
            wait_for_port(vm, port, 10)
        with t.check('it cannot pass requests on until the way is open'):
            try:
                text = get('/releases/SHA256SUMS')
            except TestError as error:
                text = str(error)
            assert ' 504' in text or ' 502' in text, text
            run(f'gneis port open 443/tcp --to {vm.host}/32')

    def works(run):
        with t.check('everyone gets the page over HTTPS, and HTTP leads there'):
            for source in (vm.host, vm.foreign):
                assert get('/', source=source) == 'Hello over HTTPS\n'
        with t.check('it passes requests on to another machine'):
            assert '.root.raw' in get('/releases/SHA256SUMS')
        with t.check('the programs that answer requests have no rights'):
            status = run('for i in $(pgrep -P "$(cat /run/nginx/nginx.pid)"); do grep -E "^(Uid|CapEff)" /proc/$i/status; done')
            lines = [line.split() for line in status.splitlines()]
            assert len(lines) >= 4 and all(line[1] == ('200' if line[0] == 'Uid:' else '0' * 16) for line in lines), status
        with t.check('a changed configuration is used after "systemctl reload nginx"'):
            write(run, '/etc/gneis/nginx/web.conf', config.replace('Answer first', 'Answer second'))
            run('systemctl reload nginx', 60)
            # It answers with the old one until the new programs run.
            end = time.monotonic() + 10 * SLOW
            while 'answer: second' not in get('/', '--include').lower():
                assert time.monotonic() < end
                time.sleep(0.5)
        with t.check('one with a mistake is refused, and it goes on with the old one'):
            write(run, '/etc/gneis/nginx/web.conf', config.replace('listen 443', 'lissen 443'))
            text = run('systemctl reload nginx && echo it was accepted', 60, check=False)
            assert 'it was accepted' not in text, text
            assert 'answer: second' in get('/', '--include').lower()
            assert 'lissen' in run('journalctl --boot --unit=nginx.service --output=cat --no-pager')
            write(run, '/etc/gneis/nginx/web.conf', config)

    try_module(t, 'nginx', prepare, works)
