"""Collects test scenarios, runs them side by side and reports every check."""
import concurrent.futures
import contextlib
import json
import os
import shutil
import threading
import time
import traceback

import vm as machine

SCENARIOS = []
WORD = {True: 'PASS', False: 'FAIL', None: 'SKIP'}


class Stop(Exception):
    """A check failed that everything after it depends on."""


def scenario(**options):
    """Marks a function as a scenario. It gets a Bench and does not start the VM itself
    unless it says start=False. "settings" is the text of gneis.conf, with {net}, {host},
    {address}, {subnet}, {mac} and {key} filled in. "machine" is a class from vm.py."""
    def register(function):
        SCENARIOS.append((function.__name__, function, options))
        return function
    return register


class Bench:
    def __init__(self, name, index, run):
        self.name, self.index, self.run = name, index, run
        self.results, self.values = [], {}
        self.vm = None

    @contextlib.contextmanager
    def check(self, title, needed=False):
        """One named result. A failure is recorded and the scenario goes on, unless the rest needs it."""
        start = time.monotonic()
        try:
            yield
        except Exception as error:  # pylint: disable=broad-except
            text = str(error) if isinstance(error, (machine.TestError, AssertionError)) else traceback.format_exc()
            self.report(title, False, time.monotonic() - start, text or repr(error))
            if needed:
                raise Stop from None
        else:
            self.report(title, True, time.monotonic() - start)

    def skip(self, title, reason):
        """For what this test machine cannot check. It shows up in the summary."""
        self.report(title, None, 0, reason)

    def report(self, title, passed, seconds, detail=''):
        self.results.append({'scenario': self.name, 'check': title, 'passed': passed, 'detail': detail})
        with self.run.lock:
            print(f'{WORD[passed]}  {self.name}: {title} ({seconds:.0f} s)', flush=True)
            if detail:
                print('      ' + detail.strip().replace('\n', '\n      '), flush=True)

    def change_settings(self, text):
        """The host passes these settings from the next start on, with the names in braces filled in."""
        vm, run = self.vm, self.run
        vm.change_settings(text.format(net=vm.net, host=vm.host, address=vm.address, subnet=vm.subnet, mac=vm.mac,
                                       key=run.public_key(), password=run.password_hash))

    def measure(self, name, value, unit):
        self.values[name] = f'{value} {unit}'
        with self.run.lock:
            print(f'      {self.name}: {name} = {value} {unit}', flush=True)


class Run:
    def __init__(self, image, workdir, jobs):
        self.image, self.workdir, self.jobs = image, workdir, jobs
        self.lock = threading.Lock()
        os.makedirs(workdir)
        # Throwaway keys. The admin's is ed25519, the others have to be refused.
        for kind in ('ed25519', 'ecdsa', 'rsa'):
            machine.sh('ssh-keygen', '-q', '-t', kind, '-N', '', '-C', 'test', '-f', self.key(kind))
        machine.sh('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'other', '-f', self.key('other'))
        self.firmware = os.path.join(workdir, 'firmware-with-keys.fd')
        self.password = 'correct horse battery'
        self.password_hash = machine.sh('openssl', 'passwd', '-6', self.password).strip()

    def key(self, name='ed25519'):
        return os.path.join(self.workdir, 'key-' + name)

    def public_key(self, name='ed25519'):
        with open(self.key(name) + '.pub', encoding='ascii') as f:
            return f.read().strip()

    def install_keys(self):
        """A new VM has no Secure Boot keys. It has to install those of the image by
        itself, and all other scenarios go on from there."""
        bench = Bench('new_vm', 0, self)
        vm = machine.VM('new_vm', 0, self.workdir, self.image)
        try:
            with bench.check('a new VM installs the Secure Boot keys and restarts', needed=True):
                vm.network_up()
                vm.start()
                vm.console.expect(r'Custom Secure Boot keys successfully enrolled', 60 * machine.SLOW)
                vm.wait_stopped(30)
                shutil.copyfile(vm.vars, self.firmware)
        except Stop:
            pass
        finally:
            vm.kill()
            vm.network_down()
        return bench

    def save_journal(self, vm):
        """What the system logged about a failure, if SSH is open. One that stopped is started again for it."""
        end = time.monotonic() + 45 * machine.SLOW
        with contextlib.suppress(Exception):
            while time.monotonic() < end:
                code, text = vm.ssh(self.key(), 'journalctl --no-pager --output=short-monotonic', timeout=60)
                if code == 0:
                    with open(os.path.join(vm.logs, 'journal.txt'), 'w', encoding='utf-8') as f:
                        f.write(text)
                    return
                if vm.process.poll() is not None:
                    vm.restart()
                time.sleep(5)

    def one(self, index, name, function, options):
        options = {'firmware': self.firmware, **options}
        start = options.pop('start', True)
        settings = options.pop('settings', None)
        bench = Bench(name, index, self)
        vm = bench.vm = options.pop('machine', machine.VM)(name, index, self.workdir, self.image, **options)
        if settings is not None:
            bench.change_settings(settings)
        try:
            vm.network_up()
            if start:
                vm.start()
            function(bench)
        except Stop:
            pass
        except Exception:  # pylint: disable=broad-except
            bench.report('the scenario ran to its end', False, 0, traceback.format_exc())
        finally:
            if any(result['passed'] is False for result in bench.results):
                self.save_journal(vm)
            vm.kill()
            vm.network_down()
        return bench

    def all(self, scenarios):
        begin = time.monotonic()
        benches = [self.install_keys()]
        if os.path.exists(self.firmware):
            with concurrent.futures.ThreadPoolExecutor(self.jobs) as pool:
                futures = [pool.submit(self.one, index, *entry) for index, entry in enumerate(scenarios, 1)]
                benches += [future.result() for future in futures]
        results = [result for bench in benches for result in bench.results]
        values = {name: value for bench in benches for name, value in bench.values.items()}
        passed, failed, skipped = ([r for r in results if r['passed'] is state] for state in (True, False, None))
        with open(os.path.join(self.workdir, 'results.json'), 'w', encoding='utf-8') as f:
            json.dump({'image': self.image, 'kvm': machine.KVM, 'values': values, 'results': results}, f, indent=2)
        print(f'\n{len(passed)} checks passed, {len(failed)} failed, {len(skipped)} skipped in {len(benches)} scenarios, '
              f'{time.monotonic() - begin:.0f} s{"" if machine.KVM else ", without KVM"}')
        for name, value in values.items():
            print(f'  {name}: {value}')
        for result in failed + skipped:
            print(f'  {WORD[result["passed"]]}  {result["scenario"]}: {result["check"]}')
        print(f'  logs: {self.workdir}')
        return not failed and bool(passed)
