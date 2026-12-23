"""What a running system refuses, also to root."""
import re
import uuid

from base import HEADLESS, check_confinement, over_ssh, wait_for_port
from bench import scenario
from vm import SLOW


@scenario(settings=HEADLESS)
def refusals(t):
    """Kernel settings, core dumps, namespaces, AppArmor, foreign programs and outgoing connections."""
    vm, run = t.vm, over_ssh(t)

    def service(properties, command):
        """Runs a command as a service and returns its result, exit code and output."""
        name = f'test-{uuid.uuid4().hex[:6]}'
        run(f'systemd-run --quiet --unit={name} -p RemainAfterExit=yes {properties} -- {command}')
        return run(f"""while case $(systemctl show -P SubState {name}) in start*|running) ;; *) false ;; esac; do sleep 1; done
            systemctl show -P Result -P ExecMainStatus {name}; journalctl --sync; journalctl -u {name} -o cat""", 60)

    with t.check('SSH opens', needed=True):
        wait_for_port(vm, 22, 90)
    with t.check('AppArmor confines every service and refused nothing'):
        check_confinement(run)
    with t.check('every kernel setting is in force'):
        settings = re.findall(r'^(-?)([\w.]+) =(.*)$', run('cat /usr/lib/sysctl.d/60-gneis.conf'), re.M)
        assert len(settings) > 40, 'the check itself is broken'
        paths = ' '.join('/proc/sys/' + name.replace('.', '/') for _, name, _ in settings)
        values = run(f'for path in {paths}; do echo "$(cat $path 2>/dev/null)"; done').split('\n')
        wrong = [f'{name}: "{value}"' for (optional, name, wanted), value in zip(settings, values)
                 if value.split() != wanted.split() and not (optional and not value)]
        assert not wrong, '\n'.join(wrong)
    with t.check('a crash leaves no core dump'):
        text = run('cd /tmp; sleep 100 & kill -SEGV $!; wait $!; echo "status $?"; ulimit -Hc; ls -A')
        assert re.search(r'status 139\n0\n', text) and 'core' not in text.split('\n0\n')[1], text
    with t.check('nobody gets a user namespace'):
        text = service('-p PrivateMounts=yes', 'true')
        assert text.startswith('success\n0\n'), 'the check itself is broken: ' + text
        text = service('-p PrivateUsers=yes', 'true')
        assert text.startswith('exit-code\n217\n'), text
    with t.check('a service in the sandbox cannot write to /sys, /proc/sys and /run'):
        write = ("sh -c 'true >/sys/devices/virtual/mem/null/uevent && echo sys; true >/proc/sys/kernel/printk && echo proc;"
                 " mkdir /run/test && rmdir /run/test && echo run'")
        text = service('-p ProtectSystem=yes', write)
        assert 'sys\nproc\nrun\n' in text, 'the check itself is broken: ' + text
        text = service('-p ProtectKernelTunables=yes -p ProtectSystem=strict', write)
        assert text.count('Read-only file system') == 3, text
    with t.check('AppArmor stops a program at the limits of its profile'):
        file = '/usr/lib/gneis/gneis.conf.example'
        text = service('-p AppArmorProfile=gneis-settings', f'cat {file}')
        assert 'HOSTNAME=' in text, 'the check itself is broken: ' + text
        text = service('-p AppArmorProfile=gneis-power', f'cat {file}')
        assert 'Permission denied' in text and 'HOSTNAME=' not in text, text
    with t.check('a service whose AppArmor profile is missing does not start'):
        text = service('-p AppArmorProfile=no-such-profile', f'cat {file}')
        assert text.startswith('exit-code\n231\n') and 'HOSTNAME=' not in text, text
    with t.check('no program starts from a place that is writable'):
        mounts = [line.split() for line in run('cat /proc/mounts').splitlines()]
        writable = [path for _, path, _, options, *_ in mounts if {'rw', 'noexec'} & set(options.split(',')) == {'rw'}]
        assert not writable, str(writable)
        for path in ('/tmp', '/var/tmp', '/run', '/dev/shm'):
            text = run(f'cp /usr/bin/busybox {path}/true; for loader in "" /usr/lib/ld-linux-x86-64.so.2; do'
                       f' $loader {path}/true && echo started; done; rm {path}/true', check=False)
            assert 'started' not in text and 'Permission denied' in text, f'{path}: {text}'
    with t.check('connections that no rule allows are dropped, also those of root'):
        # Without an answer the program waits until it is killed.
        connect = f'timeout -s KILL {5 * SLOW} /usr/lib/systemd/systemd-journal-upload --follow=no --url=http://{vm.host}:'
        ports = (22, 53, 80, 123, 443, 853, 19532)
        text = run(f'for port in {" ".join(map(str, ports))}; do ({connect}$port; echo "$port ended with $?") & done; wait', 60)
        ended = dict(re.findall(r'(\d+) ended with (\d+)', text))
        assert ended == {str(port): '137' for port in ports}, text
        text = service('-p User=systemd-resolve -p SupplementaryGroups=systemd-journal', f'{connect}853')
        assert text.startswith('exit-code\n1\n'), 'the check itself is broken: ' + text
        assert re.search(r'gneis drop out: .* DPT=\d+ .*UID=0 ', run('journalctl -b -k -o cat'))
