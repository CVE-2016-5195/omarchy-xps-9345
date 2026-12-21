import tempfile
from pathlib import Path as P
import subprocess as sp
here=P(__file__).resolve().parent
sh=['/usr/lib/initcpio/busybox','ash']
for path in ('branch','unlock'):
 sp.run([*sh,'-n',here/path],check=True)
p=(here/'unlock').read_text()
assert 'read ' not in p and '/proc/sys/kernel/printk' not in p
for size in ('49 160','50 160','25 80','0 0','unavailable'):
 for fail in (0,1):
  script=p.replace('/usr/bin/stty size 2>/dev/null', 'false' if size=='unavailable' else "printf '"+size+"'")
  mock='''
attempts=0
sleep() { :; }
kbd_mode() { :; }
cryptsetup() {
 [ "$*" = "open --type luks /dev/mock root --allow-discards" ] || exit 91
 attempts=$((attempts+1))
 [ "$attempts" -gt %d ]
}
''' % fail
  out=sp.run([*sh,'-c',mock+script,'test','/dev/mock','root','--allow-discards'],capture_output=True,timeout=3,check=True)
  assert not out.stderr and out.stdout.count(b'Unlock your disk')==1+fail and out.stdout.count(b'Please try again')==fail
print('Prompt and retry passed for 5 display conditions')
with tempfile.TemporaryDirectory() as tmp:
    for vt,ok in [(True,True),(True,False),(False,False)]:
     branch=(here/'branch').read_text().replace('[ -c /dev/tty2 ] && [ -x /usr/bin/openvt ]','true' if vt else 'false').replace('[ ! -b "/dev/mapper/$cryptname" ]','[ "$mapped" -eq 0 ]')
     mock='''
    resolved=/dev/mock
    cryptname=root
    cryptargs=" --allow-discards"
    mapped=0
    calls=0
    attempts=0
    openvt() {
     [ "$*" = "-c 2 -s -w /usr/bin/ash /hooks/xps-unlock /dev/mock root --allow-discards" ] || exit 92
     calls=$((calls+1))
     mapped=%d
     return 0
    }
    sleep() { :; }
    cryptsetup() {
     [ "$*" = "open --type luks /dev/mock root --allow-discards" ] || exit 93
     attempts=$((attempts+1))
     [ "$attempts" -gt 1 ] || return 1
     mapped=1
    }
    '''%int(ok)
     assert branch.count('/proc/sys/kernel/printk')==3
     (P(tmp)/'mock-level').write_text('5\t4\t1\t7\n')
     branch=branch.replace('/proc/sys/kernel/printk','mock-level')
     mock=mock.replace('calls=$((calls+1))','[ "$(cat mock-level)" = 1 ] || exit 99; calls=$((calls+1))')
     run=mock+'\nrun_hook() {\n'+branch+'\n}\nrun_hook\n'+'\ntest "$calls,$mapped,$attempts" = "%d,1,%d"\n'%(int(vt),0 if ok else 2)
     sp.run([*sh,'-c',run],cwd=tmp,capture_output=True,timeout=3,check=True)
     assert (P(tmp)/'mock-level').read_text().strip()=='5'
    print('Mapped, missing VT, and failed VT fallback paths passed')
