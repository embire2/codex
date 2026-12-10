"""Carry public compiler inputs/outputs between two identical, isolated build workers."""
import os
from pathlib import Path, PurePosixPath
import shutil
import tarfile
import tempfile

def save(archive, root, names):
    if archive.exists() or not all((root/name).is_dir() for name in names):
        raise ValueError("Invalid checkpoint paths")
    with tarfile.open(archive,"x",format=tarfile.PAX_FORMAT,bufsize=1024*1024,dereference=False,copybufsize=1024*1024) as bundle:
        for name in names:
            bundle.add(root/name,arcname=name)
    if not 0 < archive.stat().st_size < 27_000_000_000:
        raise ValueError("Checkpoint exceeds the prepared storage budget")

def restore(archive, root, names):
    if any((root/name).exists() for name in names):
        raise ValueError("Checkpoint would replace an existing directory")
    roots=set(names)
    def filter_member(member, destination):
        path=PurePosixPath(member.name)
        if not path.parts or path.is_absolute() or '..' in path.parts or path.parts[0] not in roots:
            raise ValueError("Invalid checkpoint member")
        return tarfile.data_filter(member,destination)
    with tarfile.open(archive,'r',bufsize=1024*1024,copybufsize=1024*1024) as bundle:
        bundle.extractall(root,filter=filter_member)
    if not all((root/name).is_dir() for name in names):
        raise ValueError("Incomplete checkpoint")

def self_test(parent):
    with tempfile.TemporaryDirectory(prefix='compiler-checkpoint-',dir=parent) as temp:
        path=Path(temp);source=path/'inputs';restored=path/'output';restored.mkdir()
        names=['target','cache']; stamp=1_695_000_000
        for group in names:
            folder=source/group/'nested'/('space plus '+'x'*80)
            folder.mkdir(parents=True)
            sample=folder/'fingerprint-stamp';sample.write_bytes(b'archive round trip\x00\xff')
            os.utime(sample,(stamp,stamp))
        archive=path/'objects.tar';save(archive,source,names);restore(archive,restored,names)
        for file in source.rglob('fingerprint-stamp'):
            result=restored/file.relative_to(source)
            assert file.read_bytes()==result.read_bytes() and result.stat().st_mtime_ns==file.stat().st_mtime_ns
        try: restore(archive,restored,names)
        except ValueError: pass
        else: raise AssertionError("Overwriting a checkpoint was allowed")
