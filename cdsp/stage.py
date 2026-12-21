#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a guarded CDSP candidate and an audio-only candidate without writing to EFI."""
import argparse
import os
from pathlib import Path
import runpy
import subprocess as sp
import tempfile

HERE=Path(__file__).resolve().parent
audio=runpy.run_path(str(HERE.parent/'adsp/stage.py'))
require, once, checked=(audio[n] for n in ('require','once','checked'))
release=audio['RELEASE']
FW=audio['FW']
EXTRA={
    'XPSRAM/qmpcdsp.efi':'adc5b6c691ae42533301fb6d0f3cacc240dbe9431c78b23284848b1f0941f4a0',
    FW+'qccdsp8380.mbn':'6e96c4c8bf9704197d83ee878321d2e5734becb8da7b1ea2b40a0405bd9ea818',
    FW+'cdsp_dtbs.elf':'fe90300a8b0b03ef58615e27333f4876dee6ba18ee2fda8ad587377e85679f1a',
}
TREE='09e504fe1f7aedbabffb3993376117eff79b78794edfb356988ee48ea53d71ee'


def add_modules(work):
    # The audio stage has already pinned the upstream sources and applied the ADSP change.
    sp.run(['patch','--batch','--fuzz=0','-p1','-i',HERE/'attach.patch'],cwd=work,check=True)
    checked((work/'qcom_q6v5_pas.c').read_bytes(),
            '58d1fa6cb21504bd304259bfc45959d012a9406774e8a3dee9cb3702aac9c787','PAS source')
    (work/'xps_cdsp_handoff.c').write_bytes((HERE/'xps_cdsp_handoff.c').read_bytes())
    (work/'Makefile').write_text('obj-m := qcom_q6v5_pas.o xps_cdsp_handoff.o\n')
    sp.run(['make','-s','-C',audio['KBUILD'],'M='+str(work),'modules'],check=True)
    result={}
    for name in ('xps_cdsp_handoff','qcom_q6v5_pas'):
        path=work/(name+'.ko')
        require(sp.check_output(['modinfo','-F','vermagic',path],text=True).split()[0]==release,
                'Wrong module version')
        result['xpstrial/'+path.name]=(0o100600,path.read_bytes())
    require(b'xps_cdsp_ready:' in sp.check_output(['modinfo','-F','parm',work/'qcom_q6v5_pas.ko']),
            'Missing attach guard')
    return result


def ramdisk(blob, compute):
    entries=audio['entries']
    end=list(entries(blob))[-1][-1]
    offset=blob.index(bytes.fromhex('28b52ffd'),end)
    require(not any(blob[end:offset]),'Unexpected early archive')
    main=sp.check_output(['zstd','-qd'],input=blob[offset:])
    items=list(entries(main))
    old={n:(m,b) for n,m,b,_,_ in items}
    require(len(items)==len(old) and not any(main[items[-1][-1]:]),'Unexpected cpio layout')
    require(old['usr/bin/openvt'][1]==b'busybox' and 'keymap.utf8' in old, 'Missing unlock tools')
    encrypted=checked(old['hooks/encrypt'][1],
                      'e67c30a02c82eabd6b143f51438a1d4ee106dc376c0f03cd254404b9e4c39999','encrypt')
    start=encrypted.index(b'                    echo ""\n                    echo "A password is required')
    stop=encrypted.index(b'                    done\n',start)+len(b'                    done\n')
    unlock=HERE.parent/'unlock'
    hook=encrypted[:start]+(unlock/'branch').read_bytes()+encrypted[stop:]
    checked(hook,'9f72c2ee6ef957c027d44edfc27ec1ed6bd4400d4ce2d433fb9e8972da252442','unlock branch')
    edits={'hooks/encrypt':(0o100755,hook),'hooks/xps-unlock':(0o100755,(unlock/'unlock').read_bytes())}
    if compute:
        edits.update(compute)
        edits['xpstrial/audio-only.ko']=old['xpstrial/qcom_q6v5_pas.ko']
        edits['hooks/xpsadsp']=(0o100755,(HERE/'xpsadsp').read_bytes())
        edits['hooks/xpsobserve']=(0o100755,(HERE/'xpsobserve').read_bytes())
        cfg=old['config'][1]
        for kind,before,after in [(b'EARLYHOOKS',b'xpsqrtr udev',b'xpsqrtr xpsobserve udev'),
                                  (b'HOOKS',b'udev keymap encrypt',b'udev keymap xpsobserve encrypt'),
                                  (b'LATEHOOKS',b'xpsadsp',b'xpsobserve xpsadsp'),
                                  (b'CLEANUPHOOKS',b'udev',b'xpsobserve udev')]:
            cfg=once(cfg,b'\n'+kind+b'="'+before+b'"',b'\n'+kind+b'="'+after+b'"')
        edits['config']=(old['config'][0],cfg)
    out=bytearray()
    for name,_,_,start,end in items:
        if name=='TRAILER!!!':
            for index,(key,(mode,data)) in enumerate(edits.items()):
                out.extend(audio['record'](0x55000000+index,key,mode,data))
        if name not in edits:
            out.extend(main[start:end])
    out.extend(bytes(-len(out)%512))
    require({n:(m,b) for n,m,b,_,_ in entries(out)}=={**old,**edits},'Ramdisk changed unexpectedly')
    return blob[:offset]+sp.check_output(['zstd','-q','-1','-c'],input=out)


def package(parts,path,work):
    for k in ('linux','initrd','dtb','osrel','cmdline'):
        (work/k).write_bytes(parts['.'+k])
    sp.run(['ukify','build','--linux=linux','--initrd=initrd','--devicetree=dtb',
            '--stub=/usr/lib/systemd/boot/efi/linuxaa64.efi.stub','--os-release=@osrel',
            '--cmdline=@cmdline','--uname='+release,'--output='+str(path)],cwd=work,check=True)
    require(audio['sections'](path)==parts,'Unexpected PE changes')


def stage(inputs,remoteproc,out,work):
    payload={name:checked((inputs/Path(name).name).read_bytes(),h,name) for name,h in EXTRA.items()}
    audio['stage'](inputs,remoteproc,out,work)
    parts=audio['sections'](out/'XPSBOOT/adsp.efi')
    cmd=once(parts['.cmdline'],b'loglevel=5 console=tty0 ',b'loglevel=5 console=tty1 systemd.show_status=yes ')
    base=parts['.initrd']
    parts['.cmdline']=cmd
    parts['.initrd']=ramdisk(base,None)
    package(parts,out/'XPSBOOT/boot.efi',work)
    parts['.initrd']=ramdisk(base,add_modules(work))
    parts['.cmdline']=once(cmd,b' module_blacklist=fastrpc ',b' xps.hwtest=1 ')
    dtc=audio['KBUILD']/'scripts/dtc'
    sp.run([dtc/'dtc','-@','-I','dts','-O','dtb','-o','cdsp.dtbo'],cwd=work,check=True,
           input=b'/dts-v1/;\n/plugin/;\n&remoteproc_cdsp { qcom,broken-reset; };\n')
    sp.run([dtc/'fdtoverlay','-i','test.dtb','-o','compute.dtb','cdsp.dtbo'],cwd=work,check=True)
    parts['.dtb']=checked((work/'compute.dtb').read_bytes(),TREE,'CDSP tree')
    package(parts,out/'XPSBOOT/hwtest.efi',work)
    main=(out/'XPSBATT.NSH').read_bytes().replace(b'adsp.efi',b'boot.efi')
    (out/'XPSMAIN.NSH').write_bytes(main)
    script=main.replace(b'boot.efi',b'hwtest.efi').replace(b'qebspilaa64.efi',b'qmpcdsp.efi')
    mark=b'load -nc \\XPSRAM\\qmpcdsp.efi'
    for name,data in payload.items():
        dest=out/name
        dest.write_bytes(data)
        require(dest.read_bytes()==data,'Firmware readback failed')
        if name.startswith(FW):
            name=b'\\'+name.encode().replace(b'/',b'\\')
            checks=b'if not exist '+name+b' then\r\n  echo Missing '+name+b'\r\n  goto failed\r\nendif\r\n'
            script=once(script,mark,checks+mark)
    (out/'XPSHW.NSH').write_bytes(script.replace(b'ADSP preloader failed',b'DSP preloader failed'))
    print('Staged audio and compute candidates privately. No live boot files changed.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('inputs','remoteproc','output'):
        parser.add_argument(name,type=Path)
    opt=parser.parse_args()
    require(os.geteuid()!=0 and os.uname().release==release and os.uname().machine=='aarch64',
            'Use an unprivileged user on the pinned ARM64 kernel')
    out=opt.output.resolve()
    require(not opt.output.is_symlink() and not out.exists() and not out.is_relative_to(HERE.parent)
            and not out.is_relative_to('/boot'),'Use a new private staging directory')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage(opt.inputs.resolve(),opt.remoteproc.resolve(),out,Path(tmp))
