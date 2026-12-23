"""Starts Gneis in QEMU and drives it over its serial console.

Each VM gets its own TAP device with two subnets on the host side: a management
subnet and a foreign one, so that a test can come from an allowed and from a
forbidden address. Needs CAP_NET_ADMIN and /dev/net/tun, and uses /dev/kvm if it
is there.
"""
import base64
import codecs
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import uuid

OVMF_CODE = '/usr/share/OVMF/OVMF_CODE_4M.secboot.fd'
OVMF_VARS = '/usr/share/OVMF/OVMF_VARS_4M.fd'
KVM = os.access('/dev/kvm', os.R_OK | os.W_OK)
# Emulation is several times slower than KVM.
SLOW = 1 if KVM else 4
KEEP_DISKS = False  # tests/run --keep-disks


class TestError(Exception):
    pass


def sh(*command, check=True, **options):
    """Runs a program on the host side and returns its output."""
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **options)
    if check and result.returncode:
        raise TestError(f'{" ".join(command)}: exit {result.returncode}\n{result.stdout}')
    return result.stdout


class VM:
    def __init__(self, name, index, workdir, image, settings=None, tpm=True, memory=512, cpu=None, smbios=(),
                 firmware=OVMF_VARS):
        self.name, self.index, self.memory, self.cpu = name, index, memory, cpu
        self.settings, self.tpm, self.smbios = settings, tpm, list(smbios)
        # The disk and everything else that is large goes away with the test container.
        self.logs = os.path.join(workdir, name)
        os.makedirs(self.logs)
        self.dir = self.logs if KEEP_DISKS else tempfile.mkdtemp(prefix='gneis-')
        # The image itself is never written to.
        self.disk = os.path.join(self.dir, 'disk.qcow2')
        sh('qemu-img', 'create', '-q', '-f', 'qcow2', '-F', 'qcow2', '-b', os.path.abspath(image), self.disk)
        self.vars = os.path.join(self.dir, 'vars.fd')
        shutil.copyfile(firmware, self.vars)
        self.uuid = str(uuid.uuid4())
        self.tap = f'gneis{index}'
        self.mac = f'52:54:00:67:6e:{index:02x}'
        self.net, self.foreign_net = f'10.77.{index}', f'10.78.{index}'
        self.host, self.foreign, self.address = f'{self.net}.1', f'{self.foreign_net}.1', f'{self.net}.10'
        self.subnet = f'{self.net}.0/24'
        self.process = self.swtpm = self.console = self.recovery_key = None
        self.clock = 'utc'  # or a time such as 2026-12-24T12:00:00, at which the next start begins
        self.helpers = []

    # Network -----------------------------------------------------------------

    def network_up(self):
        sh('ip', 'tuntap', 'add', 'dev', self.tap, 'mode', 'tap')
        for address in (self.host, self.foreign):
            sh('ip', 'address', 'add', f'{address}/24', 'dev', self.tap)
        sh('ip', 'link', 'set', self.tap, 'up')

    def network_down(self):
        sh('ip', 'link', 'delete', self.tap, check=False)

    # Life cycle --------------------------------------------------------------

    def command(self):
        cpu = self.cpu or ('host' if KVM else 'max')
        command = [
            'qemu-system-x86_64', '-nodefaults', '-display', 'none', '-no-user-config', '-no-reboot',
            '-machine', 'q35,smm=on', '-accel', 'kvm' if KVM else 'tcg,thread=multi', '-cpu', cpu,
            '-smp', '2', '-m', str(self.memory), '-uuid', self.uuid, '-rtc', f'base={self.clock}',
            '-global', 'driver=cfi.pflash01,property=secure,value=on',
            '-drive', f'if=pflash,format=raw,unit=0,readonly=on,file={OVMF_CODE}',
            '-drive', f'if=pflash,format=raw,unit=1,file={self.vars}',
            '-chardev', f'socket,id=serial,path={self.dir}/serial.sock,server=on,wait=off,logfile={self.logs}/serial.log,logappend=on',
            '-serial', 'chardev:serial',
            '-qmp', f'unix:{self.dir}/qmp.sock,server=on,wait=off',
            '-device', 'virtio-rng-pci', '-device', 'VGA',
            '-netdev', f'tap,id=net,ifname={self.tap},script=no,downscript=no',
            '-device', f'virtio-net-pci,netdev=net,mac={self.mac}',
            '-device', 'virtio-scsi-pci',
            '-drive', f'if=none,id=disk,format=qcow2,discard=unmap,file={self.disk}',
            '-device', 'scsi-hd,drive=disk',
        ]
        strings = list(self.smbios)
        if self.settings is not None:
            text = base64.b64encode(self.settings.encode()).decode()
            strings.append(f'io.systemd.credential.binary:gneis.conf={text}')
        for value in strings:
            command += ['-smbios', 'type=11,value=' + value.replace(',', ',,')]
        if self.tpm:
            command += ['-chardev', f'socket,id=tpm,path={self.dir}/tpm.sock', '-tpmdev', 'emulator,id=tpm0,chardev=tpm',
                        '-device', 'tpm-tis,tpmdev=tpm0']
        return command

    def start(self):
        self.process = None
        for name in ('serial.sock', 'qmp.sock', 'tpm.sock'):  # left over from the start before
            if os.path.exists(os.path.join(self.dir, name)):
                os.unlink(os.path.join(self.dir, name))
        if self.tpm:
            state = os.path.join(self.dir, 'tpm')
            os.makedirs(state, exist_ok=True)
            self.swtpm = subprocess.Popen(['swtpm', 'socket', '--tpm2', '--tpmstate', f'dir={state}', '--ctrl',
                                           f'type=unixio,path={self.dir}/tpm.sock', '--terminate'],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.wait_for_file('tpm.sock')
        with open(os.path.join(self.logs, 'qemu.log'), 'ab') as log:
            self.process = subprocess.Popen(self.command(), stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        self.wait_for_file('serial.sock')
        self.console = Console(os.path.join(self.dir, 'serial.sock'))

    def helper(self, *command):
        """Starts a service on the host side that ends together with the VM."""
        with open(os.path.join(self.logs, os.path.basename(command[0]) + '.log'), 'ab') as log:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        self.helpers.append(process)
        return process

    def wait_for_file(self, name):
        for _ in range(100):
            if os.path.exists(os.path.join(self.dir, name)):
                return
            if self.process and self.process.poll() is not None:
                break
            time.sleep(0.05)
        with open(os.path.join(self.logs, 'qemu.log')) as log:
            raise TestError(f'{self.name}: {name} did not appear. {log.read()}')

    def qmp(self, command, **arguments):
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(os.path.join(self.dir, 'qmp.sock'))
            stream = s.makefile('rw')
            stream.readline()
            for request in ({'execute': 'qmp_capabilities'}, {'execute': command, 'arguments': arguments}):
                stream.write(json.dumps(request) + '\n')
                stream.flush()
                while True:
                    answer = json.loads(stream.readline())
                    if 'return' in answer or 'error' in answer:
                        break
            return answer

    def wait_stopped(self, timeout=60):
        """Waits until QEMU ends, which it does on power off and on restart."""
        try:
            self.process.wait(timeout * SLOW)
        except subprocess.TimeoutExpired:
            raise TestError(f'{self.name} is still running') from None
        self.console.close()

    def restart(self, timeout=60):
        """QEMU ends when the system restarts, so that a test can change the disk in between."""
        self.wait_stopped(timeout)
        if self.swtpm:
            self.swtpm.wait(10)
        self.start()

    def new_tpm(self):
        """The next start finds a TPM that has never seen this system."""
        state = os.path.join(self.dir, 'tpm')
        os.rename(state, f'{state}-{uuid.uuid4().hex[:6]}')

    # The disk ----------------------------------------------------------------

    def read_disk(self, offset, size):
        file = os.path.join(self.dir, 'read.raw')
        skip, blocks = offset // 4096, (size + 4095) // 4096
        # QEMU 8 counts the skipped blocks too. Later versions only copy more than needed.
        # -U reads it while the VM runs too, and finds what a power cut would leave.
        sh('qemu-img', 'dd', '-U', '-f', 'qcow2', '-O', 'raw', 'bs=4096', f'skip={skip}', f'count={skip + blocks}',
           f'if={self.disk}', f'of={file}')
        with open(file, 'rb') as f:
            data = f.read(size)
        assert len(data) == size, f'{len(data)} of {size} bytes'
        return data

    def write_disk(self, offset, data):
        file = os.path.join(self.dir, 'write.raw')
        with open(file, 'wb') as f:
            f.write(data)
        sh('qemu-io', '-f', 'qcow2', '-c', f'write -s {file} {offset} {len(data)}', self.disk)

    def partitions(self):
        """The partition table: a list of label, offset and size in bytes."""
        table = self.read_disk(0, 34 * 512)
        assert table[512:520] == b'EFI PART', 'no partition table'
        result = []
        for i in range(128):
            entry = table[1024 + i * 128:1024 + (i + 1) * 128]
            if entry[:16] != bytes(16):
                first, last = struct.unpack('<QQ', entry[32:48])
                result.append((entry[56:].decode('utf-16-le').rstrip('\0'), first * 512, (last - first + 1) * 512))
        return result

    def flip_byte(self, offset):
        block = bytearray(self.read_disk(offset // 4096 * 4096, 4096))
        block[offset % 4096] ^= 0xff
        self.write_disk(offset // 4096 * 4096, bytes(block))

    def change_esp(self, change):
        """Calls change() with a copy of the EFI system partition, for mtools, and writes it back."""
        offset, size = self.partitions()[0][1:]
        file = os.path.join(self.dir, 'esp.img')
        with open(file, 'wb') as f:
            f.write(self.read_disk(offset, size))
        change(file)
        with open(file, 'rb') as f:
            self.write_disk(offset, f.read())

    def kill(self):
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        if self.console:
            self.console.close()
        for process in (self.swtpm, *self.helpers):
            if process and process.poll() is None:
                process.terminate()
                process.wait()
        self.helpers = []

    # Over the network --------------------------------------------------------

    def ssh(self, key, command, source=None, address=None, options=(), timeout=20, stdin=subprocess.DEVNULL):
        """Runs a command over SSH, returns the exit code and the output."""
        arguments = ['ssh', '-F', '/dev/null', '-i', key, '-b', source or self.host, '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
                     '-o', 'StrictHostKeyChecking=accept-new', '-o', f'UserKnownHostsFile={self.dir}/known_hosts',
                     '-o', f'ConnectTimeout={timeout}']
        for option in options:
            arguments += option if isinstance(option, (list, tuple)) else ['-o', option]
        result = subprocess.run([*arguments, f'root@{address or self.address}', command], stdin=stdin,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout * SLOW)
        return result.returncode, result.stdout

    def scan(self, address=None, udp=False):
        """Scans all 65535 ports and returns those that answered."""
        address = address or self.address
        command = ['nmap', '-n', '-Pn', '-p-', '-sU' if udp else '-sS', '--min-rate', '6000', '--max-retries', '1',
                   '-oG', '-', '-e', self.tap]
        if ':' in address:
            command.append('-6')
        output = sh(*command, address)
        return sorted(int(port) for port in re.findall(r'(\d+)/open/', output))

    # Inside the VM -----------------------------------------------------------

    def login(self, password, timeout=60):
        self.console.expect(r'login: $', timeout * SLOW)
        self.console.send('root\n')
        self.console.expect(r'Password: $', 10 * SLOW)
        self.console.send(password + '\n')
        shown = self.console.expect(r'\n[^\n]*# $|Type its last eight characters: $', 20 * SLOW)
        if 'eight' in shown.group():
            # The first login shows the recovery key of the disk.
            self.recovery_key = re.search(r'\n\s+([a-z]{8}(-[a-z]{8}){7})\r?\n', shown.string).group(1)
            self.console.send(self.recovery_key[-8:] + '\n')
            self.console.expect(r'\n[^\n]*# $', 20 * SLOW)
        # Neither line wrapping nor the prompt may end up in the output.
        self.console.send("stty -echo cols 500; PS1='' PS2=''; echo rea''dy\n")
        self.console.expect(r'ready\r?\n', 10 * SLOW)

    def run(self, command, timeout=30, check=True):
        """Runs a shell command on the console and returns its output."""
        mark = uuid.uuid4().hex[:12]
        self.console.send(f'{{ {command}\n}} 2>&1; echo "{mark[:6]}""{mark[6:]} $?"\n')
        output = self.console.expect(mark + r' (\d+)\r?\n', timeout * SLOW)
        text = output.string[:output.start()].replace('\r\n', '\n')
        if check and output.group(1) != '0':
            raise TestError(f'{self.name}: "{command}" ended with {output.group(1)}\n{text}')
        return text


class Console:
    def __init__(self, path):
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.connect(path)
        self.text, self.closed = '', False
        self.changed = threading.Condition()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        rest = ''
        while True:
            try:
                data = self.socket.recv(65536)
            except OSError:
                data = b''
            with self.changed:
                if data:
                    # Colours and cursor movements are not part of the text. One of them
                    # can arrive in two pieces.
                    text = rest + decoder.decode(data)
                    cut = re.search(r'\x1b[\[()0-9;:?]*$', text)
                    text, rest = (text[:cut.start()], cut.group()) if cut else (text, '')
                    self.text += re.sub(r'\x1b(\[[0-9;:?]*[a-zA-Z]|[()][A-Z0-9]|[a-zA-Z=>])', '', text)
                else:
                    self.closed = True
                self.changed.notify_all()
            if not data:
                return

    def send(self, text):
        self.socket.sendall(text.encode())

    def expect(self, pattern, timeout):
        """Waits for a pattern, returns the match and forgets the text up to it."""
        end = time.monotonic() + timeout
        with self.changed:
            while True:
                match = re.search(pattern, self.text)
                if match:
                    self.text = self.text[match.end():]
                    return match
                left = end - time.monotonic()
                if left <= 0 or self.closed:
                    reason = 'the console closed' if self.closed else f'nothing after {timeout} s'
                    raise TestError(f'waiting for {pattern!r}: {reason}. Last lines:\n' + self.text[-1500:])
                self.changed.wait(left)

    def close(self):
        self.socket.close()
