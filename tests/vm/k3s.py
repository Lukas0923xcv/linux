"""The module k3s: a cluster on one machine, what its pods may do and how traffic reaches them."""
import base64
import http.client
import json
import os
import re
import ssl
import subprocess
import tarfile
import time

from base import check_confinement, page, reachable, wait_for_port
from bench import scenario
from modules import MODULES, check_removed, check_services, offer, snapshot, start_with_server, used_memory, write
from podman import publish_web
from vm import SLOW, TestError

IMAGE = 'registry.gneis.test/web:1'
PROGRAMS = r'(/usr/bin/(containerd-shim-runc-v2|k3s|runc)|/usr/libexec/k3s/\S+|containerd|containerd-shim)'
# What k3s starts in a new cluster. Its archive has two more images, which are not used.
IMAGES = ('local-path-provisioner', 'mirrored-coredns-coredns', 'mirrored-library-busybox', 'mirrored-metrics-server', 'mirrored-pause')

MIRROR = '''mirrors:
  docker.io:
    endpoint: ["https://registry.gneis.test"]
'''

POD = '''
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
        fsGroup: 1000
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: main
          image: registry.gneis.test/web:1
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: [ALL]}'''

WORKLOAD = f'''apiVersion: v1
kind: Namespace
metadata: {{name: demo}}
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {{name: notes, namespace: demo}}
spec:
  accessModes: [ReadWriteOnce]
  resources: {{requests: {{storage: 10Mi}}}}
---
apiVersion: apps/v1
kind: Deployment
metadata: {{name: web, namespace: demo}}
spec:
  selector: {{matchLabels: {{app: web}}}}
  template:
    metadata: {{labels: {{app: web}}}}
    spec:{POD}
          readinessProbe: {{httpGet: {{port: 8080, path: /}}}}
          volumeMounts: [{{name: notes, mountPath: /notes}}]
      volumes: [{{name: notes, persistentVolumeClaim: {{claimName: notes}}}}]
---
apiVersion: v1
kind: Service
metadata: {{name: web, namespace: demo}}
spec:
  type: NodePort
  selector: {{app: web}}
  ports: [{{port: 80, targetPort: 8080, nodePort: 30080}}]
---
apiVersion: apps/v1
kind: Deployment
metadata: {{name: client, namespace: demo}}
spec:
  selector: {{matchLabels: {{app: client}}}}
  template:
    metadata: {{labels: {{app: client}}}}
    spec:
      hostUsers: false{POD}
          volumeMounts: [{{name: fast, mountPath: /fast}}]
      volumes: [{{name: fast, emptyDir: {{medium: Memory}}}}]
'''

NOBODY = '''apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: nobody, namespace: demo}
spec:
  podSelector: {matchLabels: {app: web}}
  policyTypes: [Ingress]
'''


def publish_images(archive, registry):
    """Puts the images of the archive that k3s needs into the registry, under their own checksums."""
    store = os.path.join(registry, 'images')
    with subprocess.Popen(['zstd', '--quiet', '-dc', archive], stdout=subprocess.PIPE) as process, \
            tarfile.open(fileobj=process.stdout, mode='r|') as tar:
        tar.extractall(store, filter='data')

    def blob(digest):
        return os.path.join(store, 'blobs', *digest.split(':'))

    def link(name, kind, digest):
        directory = os.path.join(registry, 'v2', name, kind)
        os.makedirs(directory, exist_ok=True)
        if os.path.exists(blob(digest)) and not os.path.exists(os.path.join(directory, digest)):
            os.link(blob(digest), os.path.join(directory, digest))

    def manifest(name, digest):
        if not os.path.exists(blob(digest)):
            return  # for another processor
        link(name, 'manifests', digest)
        with open(blob(digest), encoding='utf-8') as f:
            content = json.load(f)
        for entry in content.get('manifests', []):
            manifest(name, entry['digest'])
        for entry in [content[key] for key in ('config',) if key in content] + content.get('layers', []):
            link(name, 'blobs', entry['digest'])

    with open(os.path.join(store, 'index.json'), encoding='utf-8') as f:
        for entry in json.load(f)['manifests']:
            name = entry['annotations']['io.containerd.image.name'].removeprefix('docker.io/').rpartition(':')[0]
            if name.partition('/')[2] in IMAGES:
                manifest(name, entry['digest'])


def access(directory, text):
    """What kubectl on another machine takes from k3s.yaml, for Python."""
    files = {}
    for name in ('certificate-authority', 'client-certificate', 'client-key'):
        files[name] = os.path.join(directory, name)
        with open(files[name], 'wb') as f:
            f.write(base64.b64decode(re.search(rf'^ *{name}-data: (\S+)$', text, re.M).group(1)))
    context = ssl.create_default_context(cafile=files['certificate-authority'])
    context.load_cert_chain(files['client-certificate'], files['client-key'])
    return context


def nodes(vm, context):
    """The names of the nodes, asked from outside at the address of the machine."""
    connection = http.client.HTTPSConnection(vm.address, 6443, context=context, timeout=10 * SLOW)
    connection.request('GET', '/api/v1/nodes')
    answer = connection.getresponse()
    return answer.status, [item['metadata']['name'] for item in json.load(answer).get('items', [])]


@scenario(start=False, settings=MODULES, memory=2048)
def k3s(t):
    """k3s: ready, a pod that others can reach, names, policies and storage, restarted and removed."""
    vm = t.vm
    images = os.path.dirname(t.run.image)
    published = offer(t)
    publish_web(published, 'first')
    publish_images(os.path.join(images, '../build/tmp/deploy/images/gneis-x86-64/k3s-images.tar.zst'), published)
    run = start_with_server(t, published)
    before, memory = snapshot(run), used_memory(run)

    def inside(command, workload='client'):
        return run(f'kubectl exec --namespace demo deployment/{workload} -- /bin/busybox {command} 2>&1 || :', 60)

    def until(command, text, seconds=60):
        end = time.monotonic() + seconds * SLOW
        while text not in (output := command()):
            if time.monotonic() > end:
                raise TestError(f'"{text}" is not in: {output}')
            time.sleep(1)

    def available(namespace, seconds=300):
        """Waits for every deployment, and shows what is wrong with the pods."""
        run(f'kubectl wait --namespace {namespace} --for=condition=Available deployment --all --timeout={seconds * SLOW}s || '
            f'{{ kubectl get pods --all-namespaces; kubectl get events --all-namespaces | tail -n 20; exit 1; }}', seconds + 30)

    with t.check('"gneis module add k3s" names the weaker settings and installs it', needed=True):
        text = run('gneis module add --yes k3s', 900)
        for key, value, base in (('net.ipv4.ip_forward', 1, 0), ('net.ipv6.conf.all.forwarding', 1, 0),
                                 ('user.max_user_namespaces', 1024, 0), ('vm.overcommit_memory', 1, 0)):
            assert f'{key} = {value} (without the module: {base})' in text, text
        assert re.search(r'^k3s +active ', run('gneis module list'), re.M)
    with t.check('the node gets ready without a connection to anything', needed=True):
        run(f'kubectl wait --for=condition=Ready node --all --timeout={180 * SLOW}s', 200)
    write(run, '/etc/rancher/k3s/registries.yaml', MIRROR)
    run(f'gneis port open 443/tcp --to {vm.host}/32')
    run('systemctl restart k3s.service', 900)
    with t.check('DNS, storage and metrics run, with the images that the module names', needed=True):
        # k3s adds them one after the other. This is the last one.
        until(lambda: run('kubectl get deployment --namespace kube-system 2>&1 || :', 60), 'metrics-server', 180)
        available('kube-system', 600)
        names = run("kubectl get pods --all-namespaces --output jsonpath='{.items[*].spec.containers[*].image}'", 60).split()
        assert len(names) == 3 and all('@sha256:' in name for name in names), names
        t.measure('more RAM in use with k3s and only its own pods', used_memory(run) - memory, 'MB')
    with t.check('a pod with rights that it need not have is refused'):
        for option in ('--privileged', '''--overrides='{"spec": {"hostNetwork": true}}' '''):
            text = run(f'kubectl run bad --image={IMAGE} {option} 2>&1 && echo it was accepted || :', 60)
            assert 'violates PodSecurity "restricted' in text and 'it was accepted' not in text, text
    with t.check('pods start with an image from another registry', needed=True):
        write(run, '/tmp/workload.yaml', WORKLOAD)
        run('kubectl apply --filename /tmp/workload.yaml', 60)
        available('demo')
    with t.check('their programs are confined without any option'):
        for workload in ('web', 'client'):
            assert inside('cat /proc/self/attr/apparmor/current', workload).strip() == 'cri-containerd.apparmor.d (enforce)'
            status = inside('cat /proc/self/status', workload)
            for line in (r'Uid:\s+1000', r'CapEff:\s+0{16}', r'NoNewPrivs:\s+1', r'Seccomp:\s+2'):
                assert re.search(rf'^{line}\b', status, re.M), status
        start = inside('cat /proc/self/uid_map').split()
        assert start[0] == '0' and int(start[1]) >= 65536 and start[2] == '65536', start
    with t.check('a NodePort is closed until the admin opens it, and only for that subnet'):
        assert not reachable(vm, 30080)
        run(f'gneis port open 30080/tcp --from {vm.subnet}')
        assert page(vm, 30080) == 'first' and not reachable(vm, 30080, vm.foreign)
    with t.check('the API answers nobody outside until the admin opens it, and then only with the file k3s.yaml'):
        assert not reachable(vm, 6443) and not reachable(vm, 10250)
        run(f'gneis port open 6443/tcp --from {vm.host}/32')
        context = access(vm.dir, run('cat /etc/rancher/k3s/k3s.yaml'))
        assert nodes(vm, context) == (200, ['web1'])
        assert nodes(vm, ssl.create_default_context(cafile=os.path.join(vm.dir, 'certificate-authority')))[0] == 401
        assert not reachable(vm, 6443, vm.foreign)
    with t.check('a namespace with the label "baseline" allows root, and still no rights over the system'):
        run('kubectl create namespace old', 60)
        run('kubectl label namespace old pod-security.kubernetes.io/enforce=baseline', 60)
        run(f'kubectl run root --namespace old --image={IMAGE}', 60)
        run(f'kubectl wait --namespace old --for=condition=Ready pod/root --timeout={60 * SLOW}s', 90)
        assert run('kubectl exec --namespace old root -- /bin/busybox id -u', 60).strip() == '0'
        text = run(f'kubectl run bad --namespace old --image={IMAGE} --privileged 2>&1 && echo it was accepted || :', 60)
        assert 'violates PodSecurity "baseline' in text and 'it was accepted' not in text, text
        run('kubectl delete namespace old', 120)
    with t.check('pods find each other by name'):
        assert re.search(r'^Address:\s+10\.43\.', inside('nslookup web.demo.svc.cluster.local'), re.M)
        until(lambda: inside('wget -T 5 -q -O - http://web.demo.svc.cluster.local/'), 'first')
    with t.check('a network policy closes a pod for the others'):
        write(run, '/tmp/nobody.yaml', NOBODY)
        run('kubectl apply --filename /tmp/nobody.yaml', 60)
        until(lambda: inside('wget -T 5 -q -O - http://web.demo.svc.cluster.local/'), 'wget: ')
        run('kubectl delete --filename /tmp/nobody.yaml', 60)
        until(lambda: inside('wget -T 5 -q -O - http://web.demo.svc.cluster.local/'), 'first')
    with t.check('a pod cannot connect to others until the admin allows it'):
        connect = f'sh -c "nc -w 3 {vm.host} 443 </dev/null && echo connected"'
        assert 'connected' not in inside(connect)
        run(f'gneis port open 443/tcp --to {vm.host}/32 --containers')
        assert 'connected' in inside(connect)
        run(f'gneis port close 443/tcp --to {vm.host}/32 --containers')
    with t.check('a pod writes to its volume, where no program can start unless it is in memory'):
        inside('sh -c "echo kept >/notes/text && cp /bin/busybox /notes/"', 'web')
        assert inside('cat /notes/text', 'web').strip() == 'kept'
        text = run('kubectl exec --namespace demo deployment/web -- /notes/busybox echo it started 2>&1 || :', 60)
        assert 'denied' in text and 'it started' not in text, text
        assert 'it started' in inside('sh -c "cp /bin/busybox /fast/ && /fast/busybox echo it started"')
    with t.check('the use of memory and CPU is measured'):
        until(lambda: run('kubectl top node 2>&1 || :', 60), '%', 120)
    with t.check('AppArmor confines every container and refused nothing else'):
        check_services(run)
        check_confinement(run, programs=PROGRAMS, refused='profile="cri-containerd.apparmor.d"')

    run('systemctl reboot', check=False)
    vm.restart(300)
    with t.check('after a restart the pod is there again with its data', needed=True):
        wait_for_port(vm, 22, 90)
        wait_for_port(vm, 30080, 900)
        assert page(vm, 30080) == 'first' and not reachable(vm, 30080, vm.foreign)
        available('demo')
        assert inside('cat /notes/text', 'web').strip() == 'kept'
        text = run('systemctl is-system-running --wait || systemctl --failed --plain --no-legend', 60).strip()
        assert text == 'running', text
    for rule in run('gneis port').splitlines():
        run(f'gneis port close {rule}')
    run('gneis module remove --yes k3s', 300)
    check_removed(t, run, before)
