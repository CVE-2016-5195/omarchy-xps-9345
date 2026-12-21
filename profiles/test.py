#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Unprivileged simulations. Nothing here mounts or modifies a real ESP."""
from pathlib import Path
import runpy
import tempfile

base = Path(__file__).resolve().parent
guard = runpy.run_path(str(base/'guard.py'))
stage = runpy.run_path(str(base/'stage.py'))


def rejects(fn,*args):
    try:
        fn(*args)
    except (RuntimeError, ValueError):
        return
    raise AssertionError('Expected refusal')


def run(root):
    esp = root/'esp'
    alt = esp/guard['GRUB']
    fall = esp/guard['FALLBACK']
    for path in (alt,fall):
        path.parent.mkdir(parents=True)
        path.write_bytes(b'working loader')
    wanted = {name:guard['sha'](esp/name) for name in (guard['GRUB'],guard['FALLBACK'])}
    restore = guard['restore_fallback']
    restore(esp, root, wanted)
    assert not list(root.glob('displaced-*'))
    fall.write_bytes(b'package fallback')
    restore(esp, root, wanted)
    assert fall.read_bytes()==alt.read_bytes()
    assert next(root.glob('displaced-*')).read_bytes()==b'package fallback'
    fall.unlink()
    restore(esp,root,wanted)
    assert fall.read_bytes()==alt.read_bytes()
    alt.write_bytes(b'bad mirror')
    fall.write_bytes(b'other loader')
    rejects(restore,esp,root,wanted)
    assert fall.read_bytes()==b'other loader'
    vault, live = root/'saved', root/'runtime'
    (vault/'kernel').mkdir(parents=True)
    for name in ('kernel/audio.ko.zst','modules.order','modules.builtin','modules.builtin.modinfo','vmlinuz','pkgbase'):
        (vault/name).write_text(name)
    files = guard['runtime_files'](vault)
    restore = guard['restore_modules']
    assert restore(vault,live,files)==4 and restore(vault,live,files)==0
    assert not (live/'pkgbase').exists() and not (live/'vmlinuz').exists()
    (live/'kernel/audio.ko.zst').unlink()
    (live/'vmlinuz').write_text('new package')
    rejects(restore,vault,live,files)
    (live/'vmlinuz').unlink()
    (live/'kernel/audio.ko.zst').write_text('changed')
    rejects(restore,vault,live,files)
    (live/'kernel/audio.ko.zst').unlink()
    (live/'kernel/audio.ko.zst').symlink_to(vault/'kernel/audio.ko.zst')
    rejects(restore,vault,live,files)
    (live/'kernel/audio.ko.zst').unlink()
    (vault/'modules.order').write_text('bad backup')
    rejects(restore,vault,live,files)
    assert not (live/'kernel/audio.ko.zst').exists()
    cmd=stage['cmdline']
    common=b'rootflags=subvol=@ modprobe.blacklist=qcom_q6v5_pas,fastrpc'
    daily=cmd(common+b' xps.hwtest=1','hwtest')
    assert b'xps.daily=1' in daily and b'xps.hwtest' not in daily
    assert b'rootflags=subvol=@xps-rescue ' in cmd(common+b' module_blacklist=qcom_q6v5_pas,fastrpc','previous')
    rejects(cmd,common,'previous')
    rejects(cmd,common+b' xps.hwtest=1 rootflags=subvol=@other','hwtest')
    rejects(cmd,common+b' xps.hwtest=1 module_blacklist=fastrpc','hwtest')
    m=stage['menu']()
    assert m.index('XPSDAILY') < m.index('XPSMAIN') < m.index('XPSRESC') < m.index('XPSHW')
    assert m.count('menuentry ')==7


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        run(Path(d))
    print('PASS loader restoration, retained modules, corrupt/missing inputs, command lines and menu')
