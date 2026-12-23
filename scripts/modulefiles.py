"""What the image of a module has on top of the systems, for assemble and check-image."""
import hashlib
import tarfile

# ldconfig lists all libraries of an image there. Without this file the libraries of
# a module are still found, because they are in the default directory.
IGNORED = {'etc/ld.so.cache'}


def entries(archive):
    """Path -> (entry, everything that has to be equal), for an open tar file."""
    result = {}
    for member in archive:
        name = member.name.removeprefix('./').rstrip('/')
        if name in ('', '.') or name in IGNORED:
            continue
        content = hashlib.sha256(archive.extractfile(member).read()).digest() if member.isfile() else b''
        result[name] = member, (member.type, member.mode, member.uid, member.gid, member.linkname, content)
    return result


def compare(base, metal, module):
    """Returns the paths that only the module has, and a list of what must not be. The image
    is the one for virtual machines with the module in it, and with the kernel modules for
    physical ones."""
    added, problems = [], [f'/{name} is only in the base' for name in sorted(base.keys() - module.keys())]
    base = metal | base
    for name, (member, value) in sorted(module.items()):
        if name not in base:
            added.append(name)
            if not name.startswith('usr/'):
                problems.append(f'/{name} is outside of /usr')
            if member.mode & 0o6000:
                problems.append(f'/{name} is setuid or setgid')
        elif base[name][1] != value:
            problems.append(f'/{name} is not the same as in the base')
    return added, problems


def module_files(base_tar, metal_tar, module_tar):
    with tarfile.open(base_tar) as base, tarfile.open(metal_tar) as metal, tarfile.open(module_tar) as module:
        return compare(entries(base), entries(metal), entries(module))
