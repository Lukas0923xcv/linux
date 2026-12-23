"""The module podman: what a container may do, and how traffic reaches it."""
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import tarfile
import time

from base import HEADLESS, check_confinement, over_ssh, page, reachable, serve, wait_for_port
from bench import scenario
from modules import certificates, check_removed, snapshot, start_server
from vm import SLOW

IMAGE = 'registry.gneis.test/web:1'
WEB = '''[Unit]
Description=Web server in a container

[Container]
Image=registry.gneis.test/web:1
ContainerName=web
AutoUpdate=registry
PublishPort=8080:8080
Volume=notes.volume:/notes:idmap
ReadOnly=true
NoNewPrivileges=true
DropCapability=all
RunInit=true

[Install]
WantedBy=multi-user.target
'''


def publish(registry, name, tag, files, command):
    """Puts a container image with these files into a registry, a directory for file-server."""
    layer = io.BytesIO()
    with tarfile.open(fileobj=layer, mode='w') as tar:
        for path, (content, mode) in files.items():
            entry = tarfile.TarInfo(path)
            entry.size, entry.mode = len(content), mode
            tar.addfile(entry, io.BytesIO(content))
    packed = gzip.compress(layer.getvalue(), mtime=0)

    def blob(content):
        digest = 'sha256:' + hashlib.sha256(content).hexdigest()
        with open(os.path.join(registry, 'v2', name, 'blobs', digest), 'wb') as f:
            f.write(content)
        return {'digest': digest, 'size': len(content)}

    for directory in ('blobs', 'manifests'):
        os.makedirs(os.path.join(registry, 'v2', name, directory), exist_ok=True)
    config = json.dumps({
        'architecture': 'amd64', 'os': 'linux', 'config': {'Cmd': command, 'Env': ['PATH=/bin']},
        'rootfs': {'type': 'layers', 'diff_ids': ['sha256:' + hashlib.sha256(layer.getvalue()).hexdigest()]}}).encode()
    manifest = json.dumps({
        'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.manifest.v1+json',
        'config': {'mediaType': 'application/vnd.oci.image.config.v1+json', **blob(config)},
        'layers': [{'mediaType': 'application/vnd.oci.image.layer.v1.tar+gzip', **blob(packed)}]}).encode()
    for reference in (tag, 'sha256:' + hashlib.sha256(manifest).hexdigest()):
        with open(os.path.join(registry, 'v2', name, 'manifests', reference), 'wb') as f:
            f.write(manifest)


def publish_web(registry, greeting):
    with open('/usr/bin/busybox', 'rb') as f:
        busybox = f.read()
    publish(registry, 'web', '1', {
        'bin/busybox': (busybox, 0o755),
        'etc/passwd': (b'root:x:0:0::/:/bin/sh\nweb:x:1000:1000::/:/bin/sh\n', 0o644),
        'www/index.html': (greeting.encode(), 0o644),
    }, ['/bin/busybox', 'httpd', '-f', '-p', '8080', '-h', '/www'])


@scenario(start=False, settings=HEADLESS + 'UPDATE_URL=https://updates.gneis.test\n', memory=1024)
def podman(t):
    """podman: installed, a container by hand and one from Quadlet, restarted and removed."""
    vm, run = t.vm, over_ssh(t)
    published = os.path.join(vm.dir, 'published')
    shutil.copytree(os.path.join(os.path.dirname(t.run.image), 'server'), published)
    publish_web(published, 'first')
    certificates(t)
    serve(vm)
    start_server(t, 'authority', published)
    vm.start()

    def by_hand(command, options=''):
        return run(f'podman run --rm {options} {IMAGE} /bin/busybox {command}', 120)

    with t.check('SSH opens', needed=True):
        wait_for_port(vm, 22, 90)
    run('mkdir -p /etc/gneis/certificates')
    with open(os.path.join(vm.dir, 'authority.crt'), encoding='ascii') as f:
        run(f"cat >/etc/gneis/certificates/test.crt <<'END'\n{f.read()}END")
    run('gneis apply', 60)
    run('systemctl is-system-running --wait || :', 60)
    before = snapshot(run)

    with t.check('"gneis module add podman" names the weaker settings and installs it', needed=True):
        text = run('gneis module add --yes podman', 300)
        for key, value, base in (('net.ipv4.ip_forward', 1, 0), ('net.ipv6.conf.all.forwarding', 1, 0),
                                 ('user.max_user_namespaces', 1024, 0)):
            assert f'{key} = {value} (without the module: {base})' in text, text
        assert re.search(r'^podman +active ', run('gneis module list'), re.M)
        t.measure('RAM in use with podman installed and no container', round(int(run(
            "awk '/MemTotal|MemAvailable/ { print $2 }' /proc/meminfo | { read -r a; read -r b; echo $((a - b)); }")) / 1024), 'MB')
    with t.check('an image cannot be downloaded until the port is open'):
        assert 'no download' in run(f'timeout {10 * SLOW} podman pull {IMAGE} 2>&1 || echo no download', 20 * SLOW)
    run(f'gneis port open 443/tcp --to {vm.host}/32')
    with t.check('an image is refused until its name is trusted'):
        assert 'rejected by policy' in run(f'podman pull {IMAGE} 2>&1 || :', 60)
    with t.check('a trusted image is downloaded', needed=True):
        run('podman image trust set --type accept registry.gneis.test/web')
        run(f'podman pull {IMAGE}', 120)
    with t.check('a container started by hand is confined', needed=True):
        assert by_hand('cat /proc/self/attr/apparmor/current').strip() == 'gneis-podman-container (enforce)'
        start = by_hand('cat /proc/self/uid_map').split()
        assert start[0] == '0' and int(start[1]) >= 524288, start
        status = by_hand('cat /proc/self/status', '--security-opt no-new-privileges')
        assert re.search(r'^Seccomp:\s+2$', status, re.M) and re.search(r'^NoNewPrivs:\s+1$', status, re.M), status
    with t.check('it cannot make user namespaces, mount or change kernel settings'):
        for command in ('unshare -U /bin/busybox true', 'mount -t tmpfs none /www',
                        "sh -c 'echo 1 >/proc/sys/net/ipv4/ip_forward'"):
            text = run(f'podman run --rm {IMAGE} /bin/busybox {command} 2>&1 && echo it worked', 120, check=False)
            assert 'it worked' not in text and re.search(r'denied|not permitted|Read-only', text), text

    run(f"cat >/etc/containers/systemd/web.container <<'END'\n{WEB}END")
    run('touch /etc/containers/systemd/notes.volume')
    with t.check('a service from a Quadlet file starts', needed=True):
        run('systemctl daemon-reload && systemctl start web.service', 180)
        assert run('podman ps --format "{{.Names}}"').strip() == 'web'
    with t.check('its port is closed until the admin opens it, and only for that subnet'):
        assert not reachable(vm, 8080)
        run(f'gneis port open 8080/tcp --from {vm.subnet}')
        assert page(vm, 8080) == 'first' and not reachable(vm, 8080, vm.foreign)
    with t.check('it cannot connect to others until the admin allows it'):
        connect = f'podman exec web /bin/busybox nc -w 3 {vm.host} 443 </dev/null && echo connected || :'
        assert 'connected' not in run(connect, 60)
        run(f'gneis port open 443/tcp --to {vm.host}/32 --containers')
        assert 'connected' in run(connect, 60)
        run(f'gneis port close 443/tcp --to {vm.host}/32 --containers')
    with t.check('it finds containers and hosts by name'):
        # The tool in this image asks for wrong names when it has to complete one.
        assert '10.88.' in run('podman exec web /bin/busybox nslookup web.dns.podman', 60)
        assert vm.host in run('podman exec web /bin/busybox nslookup updates.gneis.test', 60)
    with t.check('it writes to its volume, where no program can start'):
        run('podman exec web /bin/busybox sh -c "echo kept >/notes/text && cp /bin/busybox /notes/"', 60)
        assert 'denied' in run('podman exec web /notes/busybox true 2>&1 || :', 60)
    with t.check('a health check runs'):
        run(f"podman run -d --init --name checked --health-interval 2s --health-cmd 'CMD /bin/busybox test -f /www/index.html' {IMAGE}", 120)
        for _ in range(20):
            if 'healthy' == run('podman inspect --format "{{.State.Health.Status}}" checked', 60).strip():
                break
            time.sleep(1)
        else:
            raise AssertionError(run('podman inspect checked; systemctl list-timers --all', 60))
    with t.check('"podman auto-update" replaces the container with the new image'):
        publish_web(published, 'second')
        run('systemctl start podman-auto-update.service', 300)
        wait_for_port(vm, 8080, 60)
        assert page(vm, 8080) == 'second'
    with t.check('AppArmor confines every service and refused nothing else'):
        check_confinement(run, programs=r'/usr/bin/(conmon|podman)', refused='gneis-podman-container')

    run('systemctl reboot', check=False)
    vm.restart()
    with t.check('after a restart the container is there again with its data', needed=True):
        wait_for_port(vm, 22, 90)
        wait_for_port(vm, 8080, 90)
        assert page(vm, 8080) == 'second' and not reachable(vm, 8080, vm.foreign)
        assert run('podman exec web /bin/busybox cat /notes/text', 60).strip() == 'kept'
        assert run('systemctl is-system-running --wait || systemctl --failed --plain --no-legend', 60).strip() == 'running'
    run(f'podman run -d --init --name byhand {IMAGE}', 120)
    for rule in run('gneis port').splitlines():
        run(f'gneis port close {rule}')
    run('gneis module remove --yes podman', 180)
    check_removed(t, run, before)
