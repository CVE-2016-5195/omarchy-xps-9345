#!/usr/bin/env python3
"""Use simulated disks and a temporary terminal. Never invoke the installer."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import types
import uuid
from unittest.mock import patch
import build

if not __debug__:
    raise SystemExit('Run tests without -O')
root = build.ROOT
os.chdir(build.SRC)
sys.path.insert(0,str(root/'tests'))

def refuse(fn):
    try:
        fn()
    except (ValueError,RuntimeError):
        return
    raise AssertionError('Unsafe input was accepted')

def binding():
    raw = {'usb_label':'TESTONLY', 'usb_uuid':'1234-ABCD', 'disk_guid':str(uuid.uuid4())}
    refuse(lambda: build.profile(json.loads((root/'profile.example.json').read_text())))
    for field,value in [('disk_guid',''),('usb_label','CIDATA'),('usb_uuid','0000-0000'),
                        ('usb_uuid','../test'),('usb_label','../../'),('extra','unexpected')]:
        refuse(lambda: build.profile({**raw,field:value}))
    tokens = build.profile(raw)
    test = types.ModuleType('check')
    exec(compile(build.render('check.py',tokens), 'check.py','exec'),test.__dict__)
    assert test.guid==raw['disk_guid']
    assert raw['usb_uuid'] in build.render('usb.cmdline',tokens)
    return test

def disk_tests(check):
    disk = check.disk
    values = {('blockdev','--getro',disk):'1',('blockdev','--getsize64',disk):str(check.size),
              ('blockdev','--getss',disk):'512',('lsblk','-nr','-o','MOUNTPOINTS',disk):'',
              ('lsblk','-nr','-o','TYPE',disk):'disk part part part part',
              ('blkid','-p','-s','PTUUID','-o','value',disk):check.guid,
              ('findmnt','-nro','SOURCE','-M',str(check.usb)):'/dev/sda1',
              ('blkid','-p','-s','LABEL','-o','value','/dev/sda1'):'TESTONLY'}
    parts=[(2048,204800),(206848,32768),(239616,3904813056),(3905052672,1974272)]
    def readfile(p):
        if p.name=='meminfo':return 'MemTotal: 65024000 kB'
        if p.name=='xps-level':return 'CPU: All CPU(s) started at EL2'
        if p.name=='model':return check.model
        return str(parts[int(p.parent.name[-1])-1][int(p.name=='size')])
    with (patch.object(check,'read',lambda *a:values[a]),
          patch.object(os,'uname',return_value=types.SimpleNamespace(release=build.RELEASE)),
          patch.object(os.path,'realpath',return_value='/dev/sda1'),
          patch.object(Path,'read_bytes',return_value=b'Dell XPS 13 9345\0'),
          patch.object(Path,'is_dir',return_value=True),
          patch.object(Path,'glob',lambda p,q: [Path('nvme0n1')] if q=='nvme*' else [1,2,3,4]),
          patch.object(Path,'read_text',readfile)):
        check.hardware()
        for key in values:
            with patch.dict(values,{key:'unexpected'}):
                refuse(check.hardware)
        with patch.object(Path,'read_bytes',return_value=b'wrong board'):
            refuse(check.hardware)
        parts[0]=(2049,204800)
        refuse(check.hardware)

def config_tests(check):
    def part(start,length,**kwargs):
        return dict(start=dict(unit='B',value=start),size=dict(unit='B',value=length),status='create',**kwargs)
    boot=part(1048576,2147483648,fs_type='fat32',flags=['esp'],mountpoint='/boot')
    data=part(2148532224,1998249263104,fs_type='btrfs',obj_id='root',btrfs=[dict(name='@',mountpoint='/')])
    plan=dict(device=check.disk,wipe=True,partitions=[boot,data])
    # Generated just for this process. This fixture is never an answer file.
    placeholder=uuid.uuid4().hex
    luks=dict(encryption_type='luks',partitions=['root'],encryption_password=placeholder)
    config=dict(disk_config=dict(config_type='default_layout',device_modifications=[plan],disk_encryption=luks),
                bootloader_config=dict(bootloader='Limine'),kernels=['linux-omarchy'],custom_commands=[],
                locale_config=dict(kb_layout='de-latin1'),
                omarchy_install=dict(mode='full_disk',target_mount='/mnt',boot=dict(enable_fallback=True),
                                     defer_provisioning=False))
    creds=dict(users=[{}],encryption_password=placeholder)
    assert check.validate_config(config,creds)==placeholder
    for item,key,value in [(plan,'device','/dev/sda'),(plan,'wipe',False),(data,'size',dict(value=1,unit='B')),
                            (luks,'partitions',[]),(luks,'encryption_type','none'),(creds,'encryption_password',''),
                            (config,'custom_commands',['example']),(config['omarchy_install'],'mode','free_space')]:
        with patch.dict(item,{key:value}):
            refuse(lambda:check.validate_config(config,creds))

if __name__=='__main__':
    for name in ('start','prepare','preflight-keyring','finish','bootfiles','pack','rescue','refresh'):
        subprocess.run(['bash','-n',name],check=True)
    subprocess.run(['sh','-n','xps-init'],check=True)
    for name in ('usb.grub.cfg','dell.cfg'):
        subprocess.run(['grub-script-check',name],check=True)
    check=binding()
    disk_tests(check)
    config_tests(check)
    print('PASS shell and GRUB syntax, profile, drive binding and encrypted layout.')
    for test in ('confirmation_test.py','console_test.py'):
        runpy.run_path(str(root/'tests'/test),run_name='__main__')
