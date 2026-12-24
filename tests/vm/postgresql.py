"""The module postgresql: a database for another machine, over TLS and with a password."""
import os
import re

from base import reachable, wait_for_port
from bench import scenario
from modules import MODULES, server_certificate, try_module, upload, write
from vm import SLOW, TestError, sh

NAME = 'web1.gneis.test'
CONFIG = '''listen_addresses = '*'
ssl = on
'''


@scenario(start=False, settings=MODULES)
def postgresql(t):
    """postgresql: an administrator, a database for a client over TLS, and who is refused."""
    vm = t.vm
    rows = []

    def client(statement, **changes):
        options = {'host': NAME, 'hostaddr': vm.address, 'dbname': 'notes', 'user': 'writer', 'password': 'a test password',
                   'sslmode': 'verify-full', 'sslrootcert': os.path.join(vm.dir, 'authority.crt'), 'connect_timeout': 5 * SLOW, **changes}
        return sh('psql', '--no-psqlrc', '--no-align', '--tuples-only', '--command', statement,
                  ' '.join(f"{name}='{value}'" for name, value in options.items()))

    def prepare(run):
        with t.check('root is its administrator, and nobody can reach it from outside'):
            assert run('psql -U postgres -Atc "select current_user"').strip() == 'postgres'
            assert not reachable(vm, 5432)
        server_certificate(t, 'database', NAME)
        for name in ('crt', 'key'):
            with open(os.path.join(vm.dir, f'database.{name}'), 'rb') as f:
                upload(t, f.read(), f'/etc/gneis/postgresql/server.{name}')
        write(run, '/etc/gneis/postgresql/access', f'hostssl  notes  writer  {vm.subnet}  scram-sha-256\n')
        write(run, '/etc/gneis/postgresql/network.conf', CONFIG)
        run('systemctl restart postgresql', 60)
        run('''psql -U postgres -c "create role writer login password 'a test password'" -c "create database notes owner writer"''')
        run(f'gneis port open 5432/tcp --from {vm.subnet}')
        wait_for_port(vm, 5432, 30)
        with t.check('a client makes a table'):
            client('create table notes (text text)')
        with t.check('it leaves the files of an older major version alone, and the data can be moved as README.md says'):
            data = '/var/lib/postgresql'
            version = int(run(f'ls {data}'))
            run('pg_dumpall -U postgres >/var/lib/all.sql', 60)
            run('systemctl stop postgresql', 60)
            run(f'mv {data}/{version} {data}/{version - 1} && echo {version - 1} >{data}/{version - 1}/PG_VERSION')
            assert 'it runs' not in run('systemctl start postgresql && echo it runs || :', 60)
            assert f'has the data of version {version - 1}' in run('journalctl --boot --output=cat --unit=postgresql-setup')
            run(f'mv {data}/{version - 1} {data}-{version - 1}')
            run('systemctl start postgresql', 60)
            text = run('psql -U postgres -f /var/lib/all.sql 2>&1', 60)
            assert re.findall('ERROR: .*', text) == ['ERROR:  role "postgres" already exists'], text
            run(f'rm -r {data}-{version - 1} /var/lib/all.sql')

    def works(run):
        with t.check('a client writes and reads over TLS'):
            wait_for_port(vm, 5432, 60)
            rows.append(f'line {len(rows) + 1}')
            client(f"insert into notes values ('{rows[-1]}')")
            assert client('select * from notes order by text').split('\n')[:-1] == rows
        with t.check('others are refused'):
            for reason, changes in (('password authentication failed', {'password': 'wrong'}),
                                    ('no pg_hba.conf entry', {'sslmode': 'disable'}),
                                    ('no pg_hba.conf entry', {'user': 'postgres', 'dbname': 'postgres'})):
                try:
                    text = client('select 1', **changes)
                except TestError as error:
                    text = str(error)
                assert reason in text, text
            assert not reachable(vm, 5432, vm.foreign)
        with t.check('it cannot start another program'):
            text = run('''psql -U postgres -c "copy (select 1) to program 'cat >/var/lib/postgresql/proof'" 2>&1 || :''')
            assert 'Permission denied' in text or 'permission denied' in text, text
            assert not run('ls /var/lib/postgresql/proof 2>/dev/null || :')
        with t.check('its data can be saved as text'):
            assert rows[-1] in run('pg_dumpall -U postgres', 60)

    try_module(t, 'postgresql', prepare, works, refused='profile="postgresql" name="/usr/bin/busybox"')
