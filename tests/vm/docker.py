"""The module docker: what a container may do, and how traffic reaches it."""
import re

from base import check_confinement, page, reachable, wait_for_port
from bench import scenario
from modules import MODULES, check_removed, offer, snapshot, start_with_server, used_memory, write
from podman import publish_web
from vm import SLOW

IMAGE = 'registry.gneis.test/web:1'
PROGRAMS = r'/usr/bin/(containerd|containerd-shim-runc-v2|dockerd|runc)'


@scenario(start=False, settings=MODULES, memory=1024)
def docker(t):
    """docker: containers by hand and one that starts with the system, restarted and removed."""
    vm = t.vm
    published = offer(t)
    publish_web(published, 'first')
    run = start_with_server(t, published)
    before, memory = snapshot(run), used_memory(run)

    def by_hand(command, options='', check=True):
        return run(f'docker run --rm {options} {IMAGE} /bin/busybox {command} 2>&1', 120, check=check)

    with t.check('"gneis module add docker" names the weaker settings and installs it', needed=True):
        text = run('gneis module add --yes docker', 300)
        for key, value, base in (('net.ipv4.ip_forward', 1, 0), ('net.ipv6.conf.all.forwarding', 1, 0),
                                 ('user.max_user_namespaces', 1024, 0)):
            assert f'{key} = {value} (without the module: {base})' in text, text
        assert re.search(r'^docker +active ', run('gneis module list'), re.M)
        run('docker version', 120)
        t.measure('more RAM in use with docker and no container', used_memory(run) - memory, 'MB')
    with t.check('an image cannot be downloaded until the port is open'):
        assert 'no download' in run(f'timeout {10 * SLOW} docker pull {IMAGE} 2>&1 || echo no download', 20 * SLOW)
    run(f'gneis port open 443/tcp --to {vm.host}/32')
    with t.check('an image is downloaded', needed=True):
        run(f'docker pull {IMAGE}', 120)
    with t.check('a container is confined without any option', needed=True):
        assert by_hand('cat /proc/self/attr/apparmor/current').strip() == 'docker-default (enforce)'
        start = by_hand('cat /proc/self/uid_map').split()
        assert start == ['0', '1878982656', '65536'], start
        status = by_hand('cat /proc/self/status')
        assert re.search(r'^Seccomp:\s+2$', status, re.M) and re.search(r'^NoNewPrivs:\s+1$', status, re.M), status
        assert 'docker-init' in by_hand('cat /proc/1/cmdline', '--init')
    with t.check('it cannot make user namespaces, mount or change kernel settings'):
        for command in ('unshare -U /bin/busybox true', 'mount -t tmpfs none /www',
                        "sh -c 'echo 1 >/proc/sys/net/ipv4/ip_forward'"):
            text = by_hand(f'{command} && echo it worked', check=False)
            assert 'it worked' not in text and re.search(r'denied|not permitted|Read-only', text), text
    with t.check('one with all rights finds no disk, no key of the system and no way to systemd'):
        every = '--privileged --userns=host --volume /:/host'
        assert by_hand('ls /host/var/lib/gneis', every).split() == ['config']
        assert by_hand('ls /host/var/lib/gneis/config', every).split() == ['docker']
        assert 'private' not in by_hand('ls /host/run/systemd', every).split()
        assert not re.search(r'\b(vd|dm-|tpm)', by_hand('ls /dev /host/dev', every))
        assert 'it worked' not in by_hand('mknod /disk b 253 0 && echo it worked', every, check=False)
    with t.check('the IDs of the system are only for a container with rights that are named'):
        assert 'not permitted' in by_hand('true', '--userns=host', check=False)
        assert by_hand('cat /proc/self/uid_map', '--userns=host --cap-drop all --cap-add chown').split()[1] == '0'

    run('docker network create web && docker volume create notes', 60)
    write(run, '/etc/gneis/docker/page', 'from the owner\n')
    run('chmod 644 /etc/gneis/docker/page')
    run('docker run --detach --name web --network web --restart unless-stopped --read-only --cap-drop all --publish 8080:8080 '
        f'--volume notes:/notes --volume /etc/gneis/docker/page:/www/index.html:ro {IMAGE}', 120)
    with t.check('its port is closed until the admin opens it, and only for that subnet'):
        assert not reachable(vm, 8080)
        run(f'gneis port open 8080/tcp --from {vm.subnet}')
        assert page(vm, 8080) == 'from the owner\n' and not reachable(vm, 8080, vm.foreign)
    with t.check('it cannot connect to others until the admin allows it'):
        connect = f'docker exec web /bin/busybox nc -w 3 {vm.host} 443 </dev/null && echo connected || :'
        assert 'connected' not in run(connect, 60)
        run(f'gneis port open 443/tcp --to {vm.host}/32 --containers')
        assert 'connected' in run(connect, 60)
        run(f'gneis port close 443/tcp --to {vm.host}/32 --containers')
    with t.check('it finds containers and hosts by name'):
        # The dot at the end keeps the tool in this image from completing the name wrongly.
        assert '172.' in run('docker exec web /bin/busybox nslookup web.', 60)
        assert vm.host in run('docker exec web /bin/busybox nslookup updates.gneis.test', 60)
    with t.check('it reaches the others in its network, and no other network'):
        run(f'docker run --detach --name second --network web {IMAGE} && docker run --detach --name third {IMAGE}', 120)
        address = run("docker inspect --format '{{.NetworkSettings.Networks.web.IPAddress}}' web", 60).strip()
        fetch = f'/bin/busybox wget -T 5 -q -O - http://{address}:8080/ 2>&1 || :'
        assert run(f'docker exec second {fetch}', 60) == 'from the owner\n'
        assert 'timed out' in run(f'docker exec third {fetch}', 60)
        run('docker rm --force second third', 60)
    with t.check('it writes to its volume, where no program can start'):
        run('docker exec web /bin/busybox sh -c "echo kept >/notes/text && cp /bin/busybox /notes/"', 60)
        assert 'denied' in run('docker exec web /notes/busybox true 2>&1 || :', 60)
        text = run(f'docker run --rm --volume notes:/notes:ro {IMAGE} /notes/busybox echo it started 2>&1 || :', 120)
        assert 'denied' in text and 'it started' not in text, text
    with t.check('"docker logs" shows what a container writes'):
        run(f'docker run --name speaks {IMAGE} /bin/busybox echo some words && docker rm speaks', 120)
        run(f'docker run --name speaks {IMAGE} /bin/busybox echo other words', 120)
        assert run('docker logs speaks', 60).strip() == 'other words'
        run('docker rm speaks', 60)
    with t.check('AppArmor confines every container and refused nothing else'):
        check_confinement(run, programs=PROGRAMS, refused='profile="docker-default"')

    run('systemctl reboot', check=False)
    vm.restart()
    with t.check('after a restart the container is there again with its data', needed=True):
        wait_for_port(vm, 22, 90)
        wait_for_port(vm, 8080, 120)
        assert page(vm, 8080) == 'from the owner\n' and not reachable(vm, 8080, vm.foreign)
        assert run('docker exec web /bin/busybox cat /notes/text', 60).strip() == 'kept'
        text = run('systemctl is-system-running --wait || systemctl --failed --plain --no-legend', 60).strip()
        assert text == 'running', text
    for rule in run('gneis port').splitlines():
        run(f'gneis port close {rule}')
    run('gneis module remove --yes docker', 180)
    check_removed(t, run, before)
