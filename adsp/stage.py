#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Stage a private, optional XPS 9345 ADSP test entry. Never write the ESP."""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from build import RELEASE, PINNED, KERNEL, require, nsh

KBUILD = Path('/usr/lib/modules') / RELEASE / 'build'
BASE_DTB = '7da2ddc2a855638e02e28e16256265ad167a437a07d469f1c3979e356cde1ca6'
TEST_DTB = '19b2caba5525e477142140031d9e83f85e95c6c73936be8c29f07160f9b27154'
FW = 'firmware/qcom/x1e80100/dell/xps13-9345/'
PAYLOADS = {
    'XPSRAM/qebspilaa64.efi': '9bd7ca48d03c38a8acb6e35b6449af60959e45ef570863adc7b930c5680b0968',
    FW + 'qcadsp8380.mbn': 'f739add148b76b5b8d140f1d0de0e7e9998d6f7371c3da5539c4f9f6d2624783',
    FW + 'adsp_dtbs.elf': '8897f5d014e1f85d25d8c5cb4e28d69a306569ec08abb7edaf37e81285becb64',
}
SOURCES = {
    'qcom_common.h': '02601daee6453985b6d149a7787c7b0b66b02a423deeab8b62164322a6f5de1d',
    'qcom_pil_info.h': 'c82c7fb7e81431919d95e8cc58f611e78dc16649e4294414d547616ee5f652ec',
    'qcom_q6v5.h': '3c2ad08b2a50f42d7db95952ccdd6c3f65ea679768900bddc387ea9149cea4c1',
    'qcom_q6v5_pas.c': '36ec577c3976118f0c8150348903cf47d761d221fd595223bab861e7201e8eec',
    'remoteproc_internal.h': 'cc1e8b39c2a9f4ab141d58aef21a681af33ebf1f95fb4ad25d77f47117303605',
}
DEPS = 'qrtr qmi_helpers qcom_aoss qcom_glink_smem qcom_common mdt_loader qcom_sysmon qcom_q6v5 qcom_pil_info'.split()


def checked(data, expected, name):
    require(hashlib.sha256(data).hexdigest() == expected, 'Unsupported input ' + name)
    return data


def once(data, before, after):
    require(data.count(before) == 1, 'Expected exactly one ' + repr(before))
    return data.replace(before, after)


def sections(path):
    data = path.read_bytes()
    pe = struct.unpack_from('<I', data, 60)[0]
    machine, count = struct.unpack_from('<HH', data, pe + 4)
    require(data[pe:pe+4] == b'PE\0\0' and machine == 0xaa64, 'Expected ARM64 UKI')
    table = pe + 24 + struct.unpack_from('<H', data, pe + 20)[0]
    result = {}
    for i in range(count):
        raw, size, _, stored, start = struct.unpack_from('<8sIIII', data, table + i*40)
        name = raw.rstrip(b'\0').decode()
        require(name not in result and size <= stored and start + size <= len(data), 'Invalid PE section')
        result[name] = data[start:start+size]
    return result


def modules(src, work):
    for name, sha in SOURCES.items():
        (work/name).write_bytes(checked((src/name).read_bytes(), sha, name))
    # Limit changes to the X1E descriptors in the exact upstream file.
    pas = work/'qcom_q6v5_pas.c'
    text = pas.read_text()
    for dsp, setting in [('adsp', '.auto_boot = true,\n\t.early_boot = true,'),
                         ('cdsp', '.auto_boot = false,')]:
        start = text.index('struct qcom_pas_data x1e80100_' + dsp + '_resource = {')
        end = text.index('\n};', start)
        text = text[:start] + once(text[start:end], '.auto_boot = true,', setting) + text[end:]
    pas.write_text(text)
    checked(pas.read_bytes(), '9d5ed9a6156797c49c043c480fa0da2437d902580b10d1409c945c28e676f092', pas.name)
    (work/'xps_adsp_handoff.c').write_bytes((HERE/'xps_adsp_handoff.c').read_bytes())
    (work/'Makefile').write_text('obj-m := qcom_q6v5_pas.o xps_adsp_handoff.o\n')
    sp.run(['make', '-s', '-C', KBUILD, 'M=' + str(work), 'modules'], check=True)
    result = {}
    for name in DEPS + ['qcom_q6v5_pas', 'xps_adsp_handoff']:
        f = work/(name + '.ko')
        if name in DEPS:
            path = sp.check_output(['modinfo', '-n', name], text=True).strip()
            require(path.endswith('/' + name + '.ko.zst'), 'Unexpected module ' + name)
            f.write_bytes(sp.check_output(['zstd', '-qdc', path]))
        version = sp.check_output(['modinfo', '-F', 'vermagic', f], text=True).split()[0]
        require(version == RELEASE, 'Kernel module mismatch')
        result['xpstrial/' + f.name] = (0o100600, f.read_bytes())
    return result


def entries(data):
    """Walk newc records in memory. Never extract paths from a boot image."""
    pos = 0
    while True:
        require(data[pos:pos+6] == b'070701', 'Expected newc initramfs')
        fields = [int(data[i:i+8], 16) for i in range(pos+6, pos+110, 8)]
        mode, size, length = fields[1], fields[6], fields[11]
        start = (pos + 110 + length + 3) & ~3
        end = (start + size + 3) & ~3
        require(length > 0 and end <= len(data) and data[pos+109+length] == 0, 'Invalid cpio entry')
        name = data[pos+110:pos+109+length].decode()
        yield name, mode, data[start:start+size], pos, end
        if name == 'TRAILER!!!':
            return
        pos = end


def record(ino, name, mode, data):
    path = name.encode() + b'\0'
    fields = (ino, mode, 0, 0, 1, 0, len(data), 0, 1, 0, 0, len(path), 0)
    head = b'070701' + b''.join(b'%08x' % n for n in fields) + path
    return head + bytes(-len(head) % 4) + data + bytes(-len(data) % 4)


def ramdisk(initrd, mods):
    for name, _, _, _, end in entries(initrd):
        require(not name.startswith('xpstrial'), 'Already a test image')
    offset = initrd.index(bytes.fromhex('28b52ffd'), end)
    require(not any(initrd[end:offset]), 'Unexpected archive before main initramfs')
    main = sp.check_output(['zstd', '-qd'], input=initrd[offset:])
    items = list(entries(main))
    old = {n: (m, d) for n, m, d, _, _ in items}
    require(len(old) == len(items) and not any(main[items[-1][4]:]), 'Unexpected initramfs layout')
    require({'hooks/encrypt','usr/bin/insmod','usr/bin/rmmod','usr/bin/ash'} <= old.keys(), 'Missing tools')
    cfg = once(old['config'][1], b'EARLYHOOKS="udev"', b'EARLYHOOKS="xpsqrtr udev"')
    cfg = once(cfg, b'LATEHOOKS=""', b'LATEHOOKS="xpsadsp"')
    extra = {'xpstrial/': (0o40700, b''), **mods}
    for hook in ('xpsqrtr', 'xpsadsp'):
        extra['hooks/' + hook] = (0o100755, (HERE/hook).read_bytes())
    require(not (extra.keys() & old.keys()), 'Duplicate test files')
    extra['config'] = (old['config'][0], cfg)
    out = bytearray()
    for name, _, _, start, end in items:
        if name == 'config':
            for i, (n, (mode, data)) in enumerate(extra.items()):
                out.extend(record(0x54000000+i, n, mode, data))
        else:
            out.extend(main[start:end])
    out.extend(bytes(-len(out) % 512))
    require({n: (m,d) for n,m,d,_,_ in entries(out)} == {**old, **extra}, 'Initramfs verification failed')
    return initrd[:offset] + sp.check_output(['zstd', '-q', '-1', '-c'], input=out)


def startup():
    script = nsh(r'XPSBOOT\INTERNAL.TAG', r'XPSBOOT\adsp.efi').decode()
    checks = []
    for path in PAYLOADS:
        path = '\\' + path.replace('/', '\\')
        checks.extend(['if not exist ' + path + ' then', '  echo Missing ' + path, '  goto failed', 'endif'])
    checks.extend([r'load -nc \XPSRAM\qebspilaa64.efi','if not %lasterror% == 0 then',
                   '  echo ADSP preloader failed', '  goto failed', 'endif'])
    load = r'load -nc \XPSRAM\slbounce.efi'
    return once(script, load, '\r\n'.join(checks + [load])).encode()


def stage(inputs, src, dest, work):
    parts = sections(inputs/'boot.efi')
    require(parts['.uname'].rstrip(b'\0').decode() == RELEASE, 'Wrong kernel release')
    checked(parts['.linux'], PINNED[KERNEL], 'kernel')
    checked(parts['.dtb'], BASE_DTB, 'normal Dell DTB')
    payloads = {n: checked((inputs/Path(n).name).read_bytes(), sha, n) for n, sha in PAYLOADS.items()}
    args = parts['.cmdline'].split()
    require([a for a in args if a.startswith(b'modprobe.blacklist=')] ==
            [b'modprobe.blacklist=qcom_q6v5_pas,fastrpc'], 'Preserve the autoload block')
    require([a for a in args if a.startswith(b'module_blacklist=')] ==
            [b'module_blacklist=qcom_q6v5_pas,fastrpc'], 'Unexpected kernel blacklist')
    parts['.cmdline'] = once(parts['.cmdline'], b'module_blacklist=qcom_q6v5_pas,fastrpc',
                             b'module_blacklist=fastrpc')
    (work/'base.dtb').write_bytes(parts['.dtb'])
    dtc = KBUILD/'scripts/dtc'
    sp.run([dtc/'dtc','-@','-I','dts','-O','dtb','-o','test.dtbo'], cwd=work, check=True,
           input=b'/dts-v1/;\n/plugin/;\n&remoteproc_adsp { qcom,broken-reset; };\n')
    sp.run([dtc/'fdtoverlay','-i','base.dtb','-o','test.dtb','test.dtbo'], cwd=work, check=True)
    parts['.dtb'] = checked((work/'test.dtb').read_bytes(), TEST_DTB, 'test DTB')
    parts['.initrd'] = ramdisk(parts['.initrd'], modules(src, work))
    for key in ('linux', 'initrd', 'cmdline', 'osrel'):
        (work/key).write_bytes(parts['.' + key])
    sp.run(['ukify','build','--linux=linux','--initrd=initrd','--devicetree=test.dtb',
            '--stub=/usr/lib/systemd/boot/efi/linuxaa64.efi.stub','--os-release=@osrel',
            '--cmdline=@cmdline','--uname=' + RELEASE,'--output=adsp.efi'], cwd=work, check=True)
    require(sections(work/'adsp.efi') == parts, 'Unexpected UKI section changes')
    payloads['XPSBOOT/adsp.efi'] = (work/'adsp.efi').read_bytes()
    payloads['XPSBATT.NSH'] = startup()
    dest.mkdir(mode=0o700)
    for name, data in payloads.items():
        path = dest/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        require(path.read_bytes() == data, 'Readback failed for ' + name)
    print('Five private test files staged. Existing boot files and menus are unchanged.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('inputs', 'remoteproc', 'output'):
        parser.add_argument(arg, type=Path)
    opt = parser.parse_args()
    require(os.geteuid() != 0, 'Stage as an unprivileged user')
    require(os.uname().release == RELEASE and os.uname().machine == 'aarch64', 'Unsupported system')
    dest = opt.output.resolve()
    require(not opt.output.is_symlink() and not dest.exists() and
            not dest.is_relative_to(HERE.parent) and not dest.is_relative_to('/boot'),
            'Use a new private directory outside the checkout and /boot')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage(opt.inputs.resolve(), opt.remoteproc.resolve(), dest, Path(tmp))
