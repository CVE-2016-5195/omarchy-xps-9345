#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-2.0-only
"""Keep a verified Dell boot chain independent of package-managed kernels."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time

STATE = Path('/var/lib/xps9345')
KVER = '7.3.6-47-omarchy'
MOD = Path('/usr/lib/modules') / KVER
TOP = Path('/run/omarchy-boot/top')
FALLBACK = 'EFI/BOOT/BOOTAA64.EFI'
GRUB = 'EFI/DellLinux/bootaa64.efi'
ESP = Path('/boot')
CORE = ('XPSBOOT/INTERNAL.TAG','XPSBOOT/previous.efi','XPSBOOT/rescue.efi',
        'XPSBOOT/daily.efi','XPSBOOT/boot.efi','XPSBOOT/hwtest.efi','XPSBOOT/shellaa64.efi',
        'XPSRAM/slbounce.efi','XPSRAM/qmpcdsp.efi','XPSRESC.NSH','XPSDAILY.NSH',
        'XPSHW.NSH','XPSMAIN.NSH','XPSPREV.NSH','tcblaunch.exe',GRUB,FALLBACK)


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def sha(path):
    require(path.is_file() and not path.is_symlink(), f'Missing regular file {path}')
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def matches(path, digest):
    return path.is_file() and not path.is_symlink() and sha(path) == digest


def verify_tree(root, wanted):
    for name, digest in wanted.items():
        path = root/name
        require(path.resolve() == path and path.is_relative_to(root) and matches(path, digest),
                f'Unexpected file or content at {path}')


def replace(src, dest, digest):
    require(matches(src, digest) and dest.parent.resolve() == dest.parent, 'Unverified copy path')
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix='.dell-', delete=False) as handle:
        tmp = Path(handle.name)
        try:
            with src.open('rb') as inp:
                shutil.copyfileobj(inp, handle)
            handle.flush()
            os.fsync(handle.fileno())
            require(matches(tmp, digest), 'Staging readback failed')
            os.replace(tmp, dest)
            syncdir(dest.parent)
            require(matches(dest, digest), 'Published file mismatch')
        finally:
            tmp.unlink(missing_ok=True)


def syncdir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def runtime_files(mod):
    # No build tree, pkgbase or vmlinuz. Omarchy must not see an extra packaged kernel.
    items = list((mod/'kernel').rglob('*'))
    items += [mod/x for x in ('modules.order','modules.builtin','modules.builtin.modinfo')]
    files = {str(p.relative_to(mod)): sha(p) for p in items if p.is_file()}
    require(any(n.startswith('kernel/') and '.ko' in n for n in files), 'No kernel modules')
    return files


def restore_modules(src, dest, wanted):
    verify_tree(src, wanted)
    require(dest.resolve() == dest, 'Module destination redirected')
    require(not (dest/'vmlinuz').exists() and not (dest/'pkgbase').exists(),
            'Refusing to overwrite an installed kernel with the same release')
    missing = []
    for name, digest in wanted.items():
        path = dest/name
        require(path.resolve() == path and path.is_relative_to(dest), 'Module path redirected')
        if not path.exists():
            missing.append(name)
        else:
            require(matches(path,digest), f'Conflicting module {name}')
    for name in missing:
        target = dest/name
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        shutil.copyfile(src/name, target)
        target.chmod(0o644)
    verify_tree(dest, wanted)
    return len(missing)


def restore_fallback(esp, state, wanted):
    if matches(esp/FALLBACK, wanted[FALLBACK]):
        return
    require(matches(esp/GRUB, wanted[GRUB]) and wanted[GRUB] == wanted[FALLBACK],
            'Dell GRUB mirror mismatch')
    dest = esp/FALLBACK
    if dest.exists():
        backup = state/('displaced-'+str(time.time_ns())+'.efi')
        shutil.copyfile(dest, backup)
        require(sha(backup) == sha(dest), 'Unable to save alternate loader')
    replace(esp/GRUB, dest, wanted[FALLBACK])


def mount(where):
    return sp.check_output(['findmnt','-rn','-o','FSROOT,FSTYPE','-M',where],text=True).strip()


def verify(mode):
    require(os.geteuid()==0 and mount('/')=='/@ btrfs' and mount(ESP)=='/ vfat',
            'Check the internal root and EFI mounts')
    require(Path('/proc/device-tree/model').read_bytes().rstrip(b'\0') == b'Dell XPS 13 9345',
            'Wrong system')
    require((ESP/'XPSBOOT/INTERNAL.TAG').read_bytes()==Path('/usr/local/lib/xps9345/uuid').read_bytes(),
            'Wrong ESP')
    require(mount(TOP)=='/ btrfs' and (TOP/'@').samefile('/'), 'Missing Btrfs top-level view')
    data = json.loads((STATE/'pinned.json').read_text())
    files, modules = data['esp'], data['modules']
    require(set(CORE)<=set(files) and data['release']==KVER, 'Incomplete boot inventory')
    require(sha(Path('/usr/local/lib/xps9345/dell.cfg'))==data['menu'], 'Menu source changed')
    rescue=TOP/'@xps-rescue'
    require(rescue.is_dir() and not rescue.is_symlink() and rescue.stat().st_ino==256 and
            sha(rescue/'etc/fstab')==data['fstab'], 'Missing or changed recovery snapshot')
    saved = STATE/'original/modules'
    require(sha(saved/'vmlinuz')==data['kernel'] and sha(rescue/MOD.relative_to('/')/'vmlinuz')==data['kernel'],
            'Recovery kernel mismatch')
    if mode=='post':
        restore_fallback(ESP, STATE, files)
    verify_tree(ESP,files)
    if mode in ('pre','audit'):
        verify_tree(saved,modules)
        verify_tree(rescue/MOD.relative_to('/'),modules)
        verify_tree(STATE/'pinned',files)
        require((rescue/MOD.relative_to('/')/'modules.dep').stat().st_size>0, 'Missing recovery module index')
    if mode=='pre':
        require(shutil.disk_usage(ESP).free >= 384*1024**2, 'Need at least 384 MiB of EFI space')
        require(shutil.disk_usage('/').free >= 3*1024**3, 'Need at least 3 GiB on the root filesystem')
        require(not Path('/sys/module/fastrpc').exists(), 'Close NPU session before updating')
    if (MOD/'vmlinuz').exists():
        require(sha(MOD/'vmlinuz')==data['kernel'], 'A different kernel reused the original release')
    elif mode=='post':
        count=restore_modules(saved, MOD, modules)
        if count or not (MOD/'modules.dep.bin').exists():
            sp.run(['depmod','-a',KVER],check=True)
            print(f'Restored {count} runtime files for the pinned Dell kernel.')
    verify_tree(MOD,modules)
    for index in ('modules.dep','modules.dep.bin','modules.alias.bin'):
        require((MOD/index).stat().st_size>0, 'Missing module index '+index)
    if mode=='post':
        sp.run(['sync','-f',str(ESP)],check=True)
    print(f'Dell profiles verified. {len(files)} boot files, {len(modules)} runtime files, recovery {KVER}.')
    if not (MOD/'vmlinuz').exists():
        print('Newer package kernel installed. Boot stays pinned until its replacement passes hardware tests.')


if __name__=='__main__':
    os.umask(0o022)
    try:
        require(sys.argv[1:] in (['pre'],['post'],['verify'],['audit']), 'Use pre, post, verify or audit')
        with (STATE/'guard.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
            verify(sys.argv[1])
    except (OSError,ValueError,RuntimeError,KeyError,sp.CalledProcessError) as err:
        sys.exit(f'Dell boot check failed. Do not reboot until resolved. {err}')
