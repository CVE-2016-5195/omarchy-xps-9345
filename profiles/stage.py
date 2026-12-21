#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Derive daily and rescue profiles from previously validated Dell UKIs, off the ESP."""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess as sp
import tempfile

RELEASE = '7.3.6-47-omarchy'
KERNEL = '95cc789d83d37c8f8af8832e4d4d1b572d6bc3bf2f333fc44dfa02f691e5dcce'
TREES = {'previous': '7da2ddc2a855638e02e28e16256265ad167a437a07d469f1c3979e356cde1ca6',
         'hwtest': '09e504fe1f7aedbabffb3993376117eff79b78794edfb356988ee48ea53d71ee',
         'boot': '19b2caba5525e477142140031d9e83f85e95c6c73936be8c29f07160f9b27154'}
ENTRIES = (
    ('Omarchy - XPS 13 9345 (audio, battery and NPU)', 'XPSDAILY'),
    ('Known good - audio and battery, no NPU', 'XPSMAIN'),
    ('Recovery - original kernel and saved system', 'XPSRESC'),
    ('Hardware Test - NPU and diagnostics', 'XPSHW'),
    ('Original Dell kernel - current system, no DSPs', 'XPSPREV'),
    ('Battery & Audio Test', 'XPSBATT'),
)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sections(path):
    data = path.read_bytes()
    pe = struct.unpack_from('<I', data, 60)[0]
    require(data[pe:pe+6] == b'PE\0\0\x64\xaa', 'Expected ARM64 PE')
    result = {}
    start = pe + 24 + struct.unpack_from('<H', data, pe+20)[0]
    for i in range(struct.unpack_from('<H', data, pe+6)[0]):
        name, size, _, raw, pos = struct.unpack_from('<8sIIII', data, start + 40*i)
        key = name.rstrip(b'\0').decode()
        require(key not in result and size <= raw and pos + raw <= len(data), 'Invalid PE section')
        result[key] = data[pos:pos+size]
    return result


def cmdline(cmd, name):
    args = cmd.rstrip(b'\0').split()
    require([a for a in args if a.startswith(b'rootflags=')] == [b'rootflags=subvol=@'],
            'Expected the active @ root')
    require(b'modprobe.blacklist=qcom_q6v5_pas,fastrpc' in args, 'Autoload policy mismatch')
    if name == 'hwtest':
        require(args.count(b'xps.hwtest=1') == 1 and not any(a.startswith(b'module_blacklist=') for a in args),
                'Unexpected test profile')
        args[args.index(b'xps.hwtest=1')] = b'xps.daily=1'
    elif name == 'previous':
        require(b'module_blacklist=qcom_q6v5_pas,fastrpc' in args, 'Recovery must block both drivers')
        args[args.index(b'rootflags=subvol=@')] = b'rootflags=subvol=@xps-rescue'
        args.extend([b'xps.rescue=1', b'systemd.mask=omarchy-boot-confirm.service',
                     b'systemd.mask=omarchy-boot-sync.service', b'systemd.mask=systemd-boot-update.service'])
    else:
        raise ValueError('Unknown profile')
    return b' '.join(args)


def derive(src, dest, name, target, script, newscript):
    parts = sections(src/'XPSBOOT'/(name+'.efi'))
    require(parts['.uname'].rstrip(b'\0').decode() == RELEASE and
            hashlib.sha256(parts['.linux']).hexdigest() == KERNEL and
            hashlib.sha256(parts['.dtb']).hexdigest() == TREES[name], 'Unexpected boot components')
    parts['.cmdline'] = cmdline(parts['.cmdline'], name)
    image = dest/'XPSBOOT'/(target+'.efi')
    with tempfile.TemporaryDirectory() as temp:
        for key in ('linux','initrd','dtb','osrel','cmdline'):
            (Path(temp)/key).write_bytes(parts['.'+key])
        sp.run(['ukify','build','--linux=linux','--initrd=initrd',
                '--stub=/usr/lib/systemd/boot/efi/linuxaa64.efi.stub','--devicetree=dtb',
                '--os-release=@osrel','--cmdline=@cmdline','--uname='+RELEASE,
                '--output='+str(image)], cwd=temp, check=True)
    require(parts == sections(image), 'UKI changed beyond the requested options')
    body = (src/script).read_bytes()
    old = (name+'.efi').encode()
    require(body.count(old) == 3 and body.count(b'\r\n') == body.count(b'\n'), 'Unexpected startup script')
    require(body.count(b'load -nc ') == (2 if name == 'hwtest' else 1), 'Unexpected EFI driver count')
    require((b'qmpcdsp.efi' in body) == (name == 'hwtest'), 'Unexpected CDSP preloader')
    title = b'Starting Omarchy' if name == 'hwtest' else b'Starting saved recovery system'
    body = body.replace(old, (target+'.efi').encode()).replace(body.splitlines()[1], b'echo Dell XPS 13 9345 - '+title, 1)
    (dest/newscript).write_bytes(body)


def menu():
    cfg = 'set timeout=7\nset default=0\ninsmod part_gpt\ninsmod fat\nterminal_output console\n'
    for title, script in ENTRIES:
        cfg += ("menuentry '"+title+"' {\n"
                "    search --no-floppy --file --set=root /XPSBOOT/INTERNAL.TAG\n"
                "    chainloader /XPSBOOT/shellaa64.efi -nomap -nostartup "+script+".NSH\n}\n")
    return cfg + "menuentry 'UEFI setup' {\n    fwsetup\n}\n"


def build(src, dest, tools):
    def grub(cfg, out):
        sp.run([tools/'bin/grub-script-check', cfg], check=True)
        sp.run([tools/'bin/grub-mkstandalone','-d',tools/'lib/grub/arm64-efi',
                '-O','arm64-efi','--locales=','--fonts=','--themes=','-o',out,
                'boot/grub/grub.cfg='+str(cfg)], check=True)
        require(out.read_bytes().count(cfg.read_bytes()) == 1, 'Embedded GRUB menu differs')
    require(os.geteuid() != 0 and not dest.is_relative_to(Path('/boot')), 'Use private staging as a regular user')
    dest.mkdir(mode=0o700)
    (dest/'XPSBOOT').mkdir()
    with tempfile.TemporaryDirectory() as temp:
        ref = Path(temp)/'ref.efi'
        grub(src/'dell.cfg',ref)
        require(ref.read_bytes() == (src/'EFI/BOOT/BOOTAA64.EFI').read_bytes(), 'Cannot reproduce current loader')
    derive(src,dest,'previous','rescue','XPSPREV.NSH','XPSRESC.NSH')
    derive(src,dest,'hwtest','daily','XPSHW.NSH','XPSDAILY.NSH')
    (dest/'dell.cfg').write_text(menu())
    grub(dest/'dell.cfg',dest/'grub.efi')
    print('Reference GRUB reproduced. Both UKIs match their inputs apart from verified command lines.')


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('input','output','grub-prefix'):
        parser.add_argument('--'+key, type=Path, required=True)
    args = parser.parse_args()
    build(args.input.resolve(), args.output.resolve(), args.grub_prefix.resolve())
