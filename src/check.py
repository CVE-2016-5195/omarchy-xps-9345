"""Physical preflight. Run only on the Dell, from the USB session."""
from pathlib import Path as P
import hmac, json, os, subprocess as sp, sys, time
import chooser
from zoneinfo import ZoneInfo
usb=P('/run/archiso/bootmnt')
disk='/dev/nvme0n1'
size=2000398934016
guid='@DISK_GUID@'
model='Samsung SSD 990 EVO Plus 2TB'
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def read(*cmd):return sp.check_output(cmd,text=True).strip()
def validate_config(c,creds):
    d=c['disk_config']
    need(d['config_type']=='default_layout' and len(d['device_modifications'])==1,'Unexpected storage plan')
    item=d['device_modifications'][0]
    need(item['device']==disk and item['wipe'] is True,'Unexpected destination')
    boot,root=item['partitions']
    need(boot['mountpoint']=='/boot' and boot['fs_type']=='fat32' and 'esp' in boot['flags'],'Invalid EFI partition')
    need(root['fs_type']=='btrfs' and any(v['name']=='@' and v['mountpoint']=='/' for v in root['btrfs']),'Invalid Btrfs layout')
    for part,offset,length in [(boot,1048576,2147483648),(root,2148532224,1998249263104)]:
        need(part['status']=='create' and part['start']['value']==offset and part['size']['value']==length and part['start']['unit']==part['size']['unit']=='B','Unexpected partition geometry')
    luks=d['disk_encryption']
    need(luks['encryption_type']=='luks' and luks['partitions']==[root['obj_id']],'Root encryption required')
    secret=creds['encryption_password']
    need(secret and secret==luks['encryption_password'] and len(creds['users'])==1,'Credential files differ')
    need(c['bootloader_config']['bootloader']=='Limine' and c['kernels']==['linux-omarchy'] and not c['custom_commands'],'Unexpected software selection')
    o=c['omarchy_install']
    need(o['mode']=='full_disk' and o['target_mount']=='/mnt' and o['boot']['enable_fallback'] is True and not o['defer_provisioning'],'Wrong mode')
    need(c['locale_config']['kb_layout']=='de-latin1','Unexpected keyboard layout')
    return secret
def hardware():
    need(P('/proc/device-tree/model').read_bytes().rstrip(b'\0')==b'Dell XPS 13 9345','Wrong Dell model')
    need(os.uname().release=='7.3.6-47-omarchy' and P('/sys/firmware/efi').is_dir(),'Unexpected kernel or EFI state')
    need('CPU(s) started at EL2' in P('/run/xps-level').read_text() and int(P('/proc/meminfo').read_text().split()[1])>60000000,'64 GB EL2 boot required')
    need(read('findmnt','-nro','SOURCE','-M',str(usb))==os.path.realpath('/dev/disk/by-uuid/@USB_UUID@'),'Unexpected USB')
    need(read('blkid','-p','-s','LABEL','-o','value',os.path.realpath('/dev/disk/by-uuid/@USB_UUID@'))=='@USB_LABEL@','USB volume label changed')
    need(sorted(p.name for p in P('/sys/block').glob('nvme*'))==['nvme0n1'],'Expected only one internal namespace')
    need(P('/sys/class/nvme/nvme0/model').read_text().strip()==model and read('blockdev','--getsize64',disk)==str(size) and read('blockdev','--getss',disk)=='512','SSD model, size or sector mismatch')
    need(read('blkid','-p','-s','PTUUID','-o','value',disk).lower()==guid,'Windows disk identity changed')
    need(len(list(P('/sys/block/nvme0n1').glob('nvme0n1p*')))==4,'Windows partition count changed')
    for i,(start,length) in enumerate([(1048576,104857600),(105906176,16777216),(122683392,1999264284672),(1999386968064,1010827264)],1):
        p=P('/sys/block/nvme0n1')/f'nvme0n1p{i}'
        need(int((p/'start').read_text())*512==start and int((p/'size').read_text())*512==length,'Windows partition layout changed')
    need(not read('lsblk','-nr','-o','MOUNTPOINTS',disk) and len(read('lsblk','-nr','-o','TYPE',disk).split())==5,'SSD has mounts or holders')
    need(read('blockdev','--getro',disk)=='1','Storage guard unavailable')

def password_matches(secret):
    error=''
    attempts=0
    while attempts<3:
        first=chooser.visible_password('Verify your disk password    (1 of 2)',
            'Enter the disk password you set when preparing this USB.',
            'Disk password',error)
        if not first:
            return False
        second=chooser.visible_password('Confirm your disk password    (2 of 2)',
            'Type the same password again. This check changes no passwords.',
            'Repeat password')
        if not second:
            return False
        if not hmac.compare_digest(first.encode(),second.encode()):
            error='The two entries differ. Please type both again.'
            continue
        if hmac.compare_digest(first.encode(),secret.encode()):
            return True
        attempts+=1
        error='That password does not match the USB. Please try again.'
    raise RuntimeError('Password did not match after three attempts. No installation.')

def main():
    hardware()
    c=json.loads((usb/'user_configuration.json').read_text())
    creds=json.loads((usb/'user_credentials.json').read_text())
    secret=validate_config(c,creds)
    built=int(P('/opt/xps/earliest').read_text())
    if sys.argv[1:]==['time']:
        zone=ZoneInfo(c['timezone'])
        if not chooser.clock(zone,built):
            sys.exit(20)
        need(time.time()>built-86400,'Clock is behind this USB build')
        for name,obj in [('user_configuration',c),('user_credentials',creds)]:
            p=P('/root')/(name+'.json')
            with p.open('x') as out:json.dump(obj,out)
        return
    need(sys.argv[1:]==['confirm'],'Bad action')
    need(time.time()>built-86400,'Clock is behind this USB build')
    need(c==json.loads(P('/root/user_configuration.json').read_text()) and creds==json.loads(P('/root/user_credentials.json').read_text()),'Answer files changed')
    need(P('/run/dell-ready').is_file(),'Preflight was not completed')
    if not password_matches(secret) or chooser.final_choice() != 'erase':
        sys.exit(20)
    hardware()
    need(time.time()>built-86400,'Clock is behind this USB build')
if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt) as e:
        print('STOP. '+(str(e) if isinstance(e,RuntimeError) else type(e).__name__))
        sys.exit(1)
