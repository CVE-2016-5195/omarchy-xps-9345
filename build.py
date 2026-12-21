#!/usr/bin/env python3
"""Build a private ARM64 installer in a NEW directory. Never install or edit the USB."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'src'
sys.path.insert(0, str(SRC))
from menus import nsh

KERNEL = 'arch/boot/aarch64/vmlinuz-linux-omarchy'
INITRD = 'arch/boot/aarch64/initramfs-linux-omarchy-qcom.img'
RELEASE = '7.3.6-47-omarchy'
PINNED = {
    KERNEL: '95cc789d83d37c8f8af8832e4d4d1b572d6bc3bf2f333fc44dfa02f691e5dcce',
    INITRD: 'f0627419b1b38ce749000c8e7513b3d11d28bde0e7e13fa2e0d04fdd1d0c7f47',
    'EL2TEST/AUTO/shellaa64.efi': 'ce22900f22bce4e31edc26adc7bdb7608ece852d24370a9cf4095e4a2be5aa9e',
    'XPSRAM/slbounce.efi': '96c89a06a139b9e39cef9f52896a1a2c8cd5437d0feeefb2a5c7ea5b35614e17',
    'tcblaunch.exe': '47dea867fec88f1a672761eec840c20f0af9afc153d5d017afc259b189e8d059',
}
CHECKS = ('arch/aarch64/airootfs.sha512', 'arch/aarch64/omarchy-root.sfs.sha256',
          'arch/aarch64/omarchy-layer.aarch64-qualcomm.tar.zst')
RUNTIME = ('start', 'bootfiles', 'pack', 'dell.cfg', 'finish', 'refresh',
           'xps-refresh.hook', 'prepare', 'preflight-keyring', 'rescue', 'chooser.py')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def profile(raw):
    require(isinstance(raw, dict) and set(raw) == {'usb_uuid', 'usb_label', 'disk_guid'},
            'Supply exactly the three private fields in profile.example.json.')
    fat, label, guid = (raw[name] for name in ('usb_uuid', 'usb_label', 'disk_guid'))
    require(re.fullmatch(r'[A-F0-9]{4}-[A-F0-9]{4}', fat) and fat != '0000-0000',
            'Set the FAT volume UUID in uppercase.')
    require(re.fullmatch(r'[A-Z0-9_-]{1,11}', label) and label != 'CIDATA',
            'Use an uppercase FAT label. CIDATA is reserved for unattended setup.')
    require(re.fullmatch(r'[a-f0-9-]{36}', guid) and str(uuid.UUID(guid)) == guid
            and uuid.UUID(guid).int, 'Provide the current GPT disk GUID in lowercase.')
    return {'@USB_UUID@': fat, '@USB_LABEL@': label, '@DISK_GUID@': guid}


def render(name, fields):
    text = (SRC / name).read_text()
    for token, value in fields.items():
        text = text.replace(token, value)
    require(not re.search(r'@[A-Z_]+@', text), 'Unresolved placeholder')
    return text.strip()


def media_manifest(media):
    for name in ('boot/2026-12-02-14-04-47-00.uuid', 'arch/aarch64/airootfs.sfs',
                 'arch/aarch64/omarchy-root.sfs', 'user_configuration.json', 'user_credentials.json'):
        require((media / name).is_file(), 'Missing media input: ' + name)
    firmware = media / 'omarchy-setup/firmware/windows-driverstore'
    files = sorted(p.relative_to(media).as_posix() for p in firmware.rglob('*') if p.is_file())
    require(files, 'Supply a private firmware backup.')
    lines = []
    for name in [*PINNED, *CHECKS, *files]:
        p = media / name
        require(p.is_file() and p.resolve().is_relative_to(media) and p.stat().st_size > 0
                and not any(c in name for c in '\r\n\\'), 'Invalid source file')
        sha = digest(p)
        if name in PINNED:
            require(sha == PINNED[name], 'Unsupported component: ' + name)
        lines.append(f'{sha}  {name}\n')
    return ''.join(lines).encode()


def device_tree(base, overlay, work):
    require(digest(base) == '494561706e38050eee979f081c3fa01f755e4574fc012ef1137e14cc35ad0c35',
            'Unsupported Dell base DTB')
    require(digest(overlay) == 'd6a9666bd89e8787223ea2d14b8cb798669647da6bbf0f87b835719d409e2df1',
            'Unsupported X1 overlay source')
    # This profile leaves both DSPs under firmware control.
    source = overlay.read_text()
    for label in ('remoteproc_adsp', 'remoteproc_cdsp'):
        pattern = r'^&' + label + r' \{\n\s*iommus = <&apps_smmu [^>]+>;\n\};\n\n'
        source, count = re.subn(pattern, '', source, flags=re.M)
        require(count == 1, 'Overlay does not match the two expected DSP changes')
    dtso, dtbo, dtb = (work / f'dell.{ext}' for ext in ('dtso', 'dtbo', 'dtb'))
    dtso.write_text(source)
    subprocess.run(['dtc','-@','-I','dts','-O','dtb','-o',dtbo,dtso], check=True)
    subprocess.run(['fdtoverlay','-i',base,'-o',dtb,dtbo], check=True)
    require(digest(dtb) == '7da2ddc2a855638e02e28e16256265ad167a437a07d469f1c3979e356cde1ca6',
            'Result differs from the live-tested Dell DTB')
    return dtb


def ramdisk(base, dtb, fields, manifest):
    data = bytearray(base.read_bytes())
    def align():
        data.extend(b'\0' * (-len(data) % 4))

    def add(name, content=b'', mode=stat.S_IFREG | 0o755):
        path = name.encode() + b'\0'
        header = (len(data)+1, mode, 0, 0, 1, 0, len(content), 0, 1, 0, 0, len(path), 0)
        data.extend(b'070701' + ''.join('%08x' % n for n in header).encode() + path)
        align()
        data.extend(content)
        align()

    align()
    add('xps-init', (SRC/'xps-init').read_bytes())
    add('xps', mode=stat.S_IFDIR | 0o755)
    add('xps/session.service', (SRC/'session.service').read_bytes(), stat.S_IFREG | 0o644)
    add('xps/modules', (SRC/'modules').read_bytes().strip())
    add('xps/earliest', str(int(time.time())).encode())
    add('xps/osrel', b'NAME="Omarchy Dell"\nID=omarchy\n')
    add('xps/base-args', (SRC/'installed.cmdline').read_bytes().strip())
    add('xps/dell.dtb', dtb.read_bytes())
    for name, image in [('XPSMAIN','boot'), ('XPSPREV','previous')]:
        add('xps/' + name + '.NSH', nsh(r'XPSBOOT\INTERNAL.TAG', 'XPSBOOT\\'+image+'.efi'))
    for name in RUNTIME:
        add('xps/' + name, (SRC/name).read_bytes())
    check = render('check.py', fields)
    compile(check, 'check.py', 'exec')
    add('xps/check.py', check.encode() + b'\n')
    add('xps/source.sha256', manifest)
    add('xps/POSTINSTALL.md', (ROOT/'POSTINSTALL.md').read_bytes())
    add('TRAILER!!!')
    data.extend(b'\0' * (-len(data) % 512))
    return data


def build(args):
    import pefile
    media = args.media.resolve(strict=True)
    output = args.output.resolve()
    require(not output.exists() and not output.is_relative_to(media)
            and not output.is_relative_to(ROOT), 'Output must be new and outside the source and media.')
    require(not args.profile.resolve().is_relative_to(ROOT), 'Keep your private profile elsewhere.')
    fields = profile(json.loads(args.profile.read_text()))
    manifest = media_manifest(media)
    cmd = render('usb.cmdline', fields)
    require('xps.require_el2=1' in cmd and 'archisodevice=/dev/disk/by-uuid/' +
            fields['@USB_UUID@'] in cmd, 'Unexpected USB command line')
    subprocess.run([sys.executable,'-B',ROOT/'test.py'], check=True)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        dtb = device_tree(args.base_dtb, args.overlay, work)
        init = work/'setup.img'
        init.write_bytes(ramdisk(media/INITRD, dtb, fields, manifest))
        image = work/'SETUP.EFI'
        subprocess.run([args.ukify,'build','--linux='+str(media/KERNEL),'--initrd='+str(init),
                        '--uname='+RELEASE,'--stub='+str(args.stub),'--cmdline='+cmd,
                        '--os-release=@'+str(SRC/'osrel'),'--devicetree='+str(dtb),
                        '--output='+str(image)], check=True)
        with pefile.PE(str(image),fast_load=True) as pe:
            require(pe.FILE_HEADER.Machine == 0xaa64, 'Expected ARM64')
            sections = {s.Name.rstrip(b'\0'):s.get_data()[:s.Misc_VirtualSize] for s in pe.sections}
            for name, path in [(b'.linux',media/KERNEL),(b'.initrd',init),(b'.dtb',dtb)]:
                require(sections[name] == path.read_bytes(), 'EFI section mismatch')
            require(sections[b'.cmdline'].rstrip(b'\0') == cmd.encode(), 'Wrong command line')
        output.mkdir()
        (output/'XPSRAM').mkdir()
        (output/'XPSRAM/SETUP.EFI').write_bytes(image.read_bytes())
        (output/'XPSRAM/DELL.TAG').write_bytes(b'Dell XPS 13 9345\r\n')
        (output/'XPSINST.NSH').write_bytes(nsh(r'XPSRAM\DELL.TAG',r'XPSRAM\SETUP.EFI'))
        (output/'XPSSAFE.NSH').write_bytes(nsh(r'XPSBOOT\INTERNAL.TAG',r'XPSBOOT\boot.efi'))
        listing = ''.join(f'{digest(p)}  {p.relative_to(output).as_posix()}\n'
                          for p in sorted(output.rglob('*')) if p.is_file())
        (output/'SHA256SUMS').write_text(listing)
    print('Private build checked. The source, installation media and SSD are unchanged.')


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('media','profile','base-dtb','overlay','output'):
        parser.add_argument('--'+flag, type=Path, required=True)
    parser.add_argument('--ukify', default='ukify')
    parser.add_argument('--stub', type=Path, default=Path('/usr/lib/systemd/boot/efi/linuxaa64.efi.stub'))
    build(parser.parse_args())
