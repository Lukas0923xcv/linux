"""A security key (ed25519-sk) in software, behind the socket of an SSH agent."""
import base64
import hashlib
import os
import socket
import struct
import subprocess
import threading

TYPE = b'sk-ssh-ed25519@openssh.com'
APPLICATION = b'ssh:'
TOUCHED = 1


def text(data):
    """A string in the format of the SSH protocol."""
    return struct.pack('>I', len(data)) + data


def first_text(data):
    size, = struct.unpack_from('>I', data)
    return data[4:4 + size], data[4 + size:]


class SecurityKey:
    def __init__(self, directory):
        self.directory = directory
        self.touched = True
        self.counter = 0
        self.private = os.path.join(directory, 'security-key.pem')
        self.file = os.path.join(directory, 'security-key.pub')
        self.agent = os.path.join(directory, 'security-key.socket')
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'ed25519', '-out', self.private], check=True)
        public = subprocess.run(['openssl', 'pkey', '-in', self.private, '-pubout', '-outform', 'DER'],
                                check=True, stdout=subprocess.PIPE).stdout[-32:]
        self.blob = text(TYPE) + text(public) + text(APPLICATION)
        self.public_key = f'{TYPE.decode()} {base64.b64encode(self.blob).decode()} security-key'
        with open(self.file, 'w', encoding='ascii') as f:
            f.write(self.public_key + '\n')
        self.listener = socket.socket(socket.AF_UNIX)
        self.listener.bind(self.agent)
        self.listener.listen()
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            connection, _ = self.listener.accept()
            with connection, connection.makefile('rwb') as stream:
                while size := stream.read(4):
                    message = stream.read(*struct.unpack('>I', size))
                    stream.write(text(self.answer(message[0], message[1:])))
                    stream.flush()

    def answer(self, kind, data):
        if kind == 11:  # which keys are there
            return b'\x0c' + struct.pack('>I', 1) + text(self.blob) + text(b'security-key')
        if kind == 13:  # sign this
            blob, data = first_text(data)
            if blob == self.blob:
                return b'\x0e' + text(self.sign(first_text(data)[0]))
        return b'\x05'  # no

    def sign(self, message):
        self.counter += 1
        state = struct.pack('>BI', TOUCHED if self.touched else 0, self.counter)
        file = os.path.join(self.directory, 'security-key.message')
        with open(file, 'wb') as f:
            f.write(hashlib.sha256(APPLICATION).digest() + state + hashlib.sha256(message).digest())
        signature = subprocess.run(['openssl', 'pkeyutl', '-sign', '-rawin', '-inkey', self.private, '-in', file],
                                   check=True, stdout=subprocess.PIPE).stdout
        return text(TYPE) + text(signature) + state
