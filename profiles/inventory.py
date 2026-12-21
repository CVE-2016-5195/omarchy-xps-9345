#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Describe a previously reviewed, installed set. Print private JSON, never write to the ESP."""
import json
from pathlib import Path
import runpy

here=Path(__file__).resolve().parent
g=runpy.run_path(str(here/'guard.py'))
s=runpy.run_path(str(here/'stage.py'))
sha,check=g['sha'],g['require']


def inventory():
    vault=g['STATE']/'pinned'
    modules=g['STATE']/'original/modules'
    rescue=g['TOP']/'@xps-rescue'
    config=Path('/usr/local/lib/xps9345/dell.cfg')
    check(g['mount']('/')=='/@ btrfs' and g['mount']('/boot')=='/ vfat' and
          (g['TOP']/'@').samefile('/') and rescue.stat().st_ino==256 and
          not rescue.samefile('/'),'Check the active and recovery roots')
    check(config.read_text()==s['menu'](),'Unexpected GRUB configuration')
    files={str(p.relative_to(vault)):sha(p) for p in vault.rglob('*') if p.is_file()}
    check(set(g['CORE'])<=set(files) and files[g['GRUB']]==files[g['FALLBACK']],'Incomplete EFI backup')
    check((vault/g['GRUB']).read_bytes().count(config.read_bytes())==1,'Wrong embedded menu')
    for prefix in ('XPSBOOT','XPSRAM','firmware/qcom/x1e80100/dell/xps13-9345'):
        check(any(n.startswith(prefix+'/') for n in files),'Missing '+prefix)
    for name in ('XPSBATT.NSH','XPSBOOT/adsp.efi','XPSRAM/qebspilaa64.efi'):
        check(name in files,'Missing '+name)
    check(b'subvol=/@xps-rescue' in (rescue/'etc/fstab').read_bytes(),'Wrong recovery root in fstab')
    for a,b in (('previous','rescue'),('hwtest','daily')):
        old=s['sections'](vault/'XPSBOOT'/(a+'.efi'))
        old['.cmdline']=s['cmdline'](old['.cmdline'],a)
        check(old==s['sections'](vault/'XPSBOOT'/(b+'.efi')),'Unexpected changes to '+b)
    g['verify_tree'](g['ESP'],files)
    runtime=g['runtime_files'](modules)
    for folder in (modules,g['MOD'],rescue/g['MOD'].relative_to('/')):
        check(sha(folder/'vmlinuz')==s['KERNEL'],'Kernel mismatch')
        g['verify_tree'](folder,runtime)
    return dict(esp=files,release=g['KVER'],modules=runtime,menu=sha(config),
                fstab=sha(rescue/'etc/fstab'),kernel=s['KERNEL'])


if __name__=='__main__':
    print(json.dumps(inventory(),sort_keys=True))
