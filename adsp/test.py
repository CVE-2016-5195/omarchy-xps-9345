#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# Execute the same C decision logic against simulated SMP2P metadata.
from pathlib import Path as P
import tempfile
import stage

if not __debug__:
    raise SystemExit('Run tests without -O')
HERE = P(__file__).resolve().parent
import subprocess as sp
source=(HERE/'xps_adsp_handoff.c').read_text()
c=r'''
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <errno.h>
#include <assert.h>
#define __init
#define __iomem
#define BIT(n) (1u << (n))
#define u32 uint32_t
#define pr_info(...) ((void)0)
#define IS_ERR_OR_NULL(p) (!(p))
#define memcpy_fromio memcpy
struct driver {char *name;};
struct device {struct driver *driver;};
struct platform_device {struct device dev;};
static unsigned char inbuf[340],outbuf[340];
static unsigned wakeups, pauses;
static bool respond;
static int readw(void *p) { uint16_t x; memcpy(&x,p,2); return x; }
static u32 readl(void *p) { u32 x; memcpy(&x,p,4); return x; }
static void put32(void *p,u32 x) { memcpy(p,&x,4); }
static void *platform_get_drvdata(void *p){return p;}
static int platform_get_irq(void *p,int n){return 158;}
static void *qcom_smem_get(int pid,int id,size_t *sz) {
 assert(pid==2 && (id==443||id==429)); *sz=340; return id==443?inbuf:outbuf;
}
static void irq_wake_thread(int i,void *p){assert(i==158);wakeups++;}
static void msleep(int i) {
 assert(i==20); pauses++;
 if(respond && wakeups && pauses==3){put32(outbuf+16,2);put32(inbuf+36,6);}
}
'''
c+=source[source.index('#define ADSP_PID'):source.index('static int __init xps_handoff_init')]
c+=r'''
static void test(int flags,int restart,int ack,bool answer,int expected,int wakes){
 struct driver driver={"qcom_smp2p"}; struct platform_device dev={{&driver}};
 wakeups=pauses=0; respond=answer;
 put32(inbuf+36,flags); put32(inbuf+16,restart); put32(outbuf+16,ack);
 assert(handoff(&dev)==expected); assert(wakeups==wakes); assert(pauses<=150);
}
int main(void){
 put32(inbuf,0x504d5324); put32(outbuf,0x504d5324);
 put32(inbuf+4,0x101); put32(outbuf+4,0x101);
 put32(inbuf+8,2); put32(outbuf+8,2<<16);
 put32(inbuf+12,(2<<16)|16); put32(outbuf+12,(1<<16)|16);
 memcpy(inbuf+20,"slave-kernel",13);
 test(0,1,0,true,0,1);
 test(6,1,2,false,0,0);
 test(6,1,0,false,0,0);
 test(0,1,0,false,-ETIMEDOUT,1);
 test(0,1,2,false,-ETIMEDOUT,0);
 test(0,0,0,false,-ETIMEDOUT,0);
 test(1,1,0,false,-EIO,0);
 test(8,1,0,false,-EIO,0);
 test(2,1,0,false,-ETIMEDOUT,0);
 test(4,1,0,false,-ETIMEDOUT,0);
 put32(inbuf+12,(17<<16)|16);
 test(0,1,0,false,-EPROTO,0);
 puts("11 simulated handoff cases passed");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    (P(tmp)/'simulate.c').write_text(c)
    sp.run(['gcc','-O2','-Wall','-Werror','simulate.c','-o','simulate'],cwd=tmp,check=True)
    sp.run(['./simulate'],cwd=tmp,check=True)

s=(HERE/'xpsadsp').read_text().replace('/proc/device-tree/soc@0/remoteproc@6800000/qcom,broken-reset','/dev/null').replace('/sys/bus/platform/devices/pmic-glink/driver','"$pmic"').replace('/sys/module/','/nonexistent-xps-test/').replace(' > /dev/kmsg','')
test="""
modprobe() { echo "probe $1"; }
err() { echo "err $*"; }
insmod() { echo "load $1"; [ "$1" != "/xpstrial/$fail.ko" ]; }
rmmod() { echo "remove $1"; }
run_latehook
"""
for pmic,fail in [('/tmp',''),('/tmp','xps_adsp_handoff'),('/tmp','qcom_sysmon'),('/tmp','qcom_q6v5_pas'),('/nonexistent','')]:
 r=sp.run(['/bin/sh','-c',s+test],env={'pmic':pmic,'fail':fail,'PATH':'/nonexistent'},capture_output=True,check=True,timeout=4)
 a=r.stdout.decode()
 assert not r.stderr and a.startswith('probe pmic_glink\n')
 if pmic!='/tmp' or fail:
  assert 'err ' in a and 'loaded early-attach' not in a
  if fail!='qcom_q6v5_pas':assert 'load /xpstrial/qcom_q6v5_pas.ko' not in a
 else:
  assert a.index('probe pmic_glink') < a.index('load /xpstrial/xps_adsp_handoff.ko') < a.index('remove xps_adsp_handoff') < a.index('load /xpstrial/qcom_q6v5_pas.ko') < a.index('loaded early-attach')
print('5 initramfs hook cases passed')

def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('Expected a staging rejection')


def archive(items):
    return b''.join(stage.record(i, *row) for i, row in enumerate(items + [('TRAILER!!!', 0, b'')]))


def unpack(data):
    main = sp.check_output(['zstd','-qd'], input=data)
    return {n: (m,d) for n,m,d,_,_ in stage.entries(main)}


early = archive([('early_cpio', 0o100644, b'')])
cfg = b'EARLYHOOKS="udev"\nHOOKS="udev keymap encrypt"\nLATEHOOKS=""\n'
items = [('config', 0o100644, cfg), ('hooks/encrypt', 0o100755, b'original unlock')]
items += [('usr/bin/' + name, 0o120777, b'busybox') for name in ('ash','insmod','rmmod')]


def image(rows):
    return early + sp.check_output(['zstd','-qc'], input=archive(rows))


mods = {'xpstrial/qrtr.ko': (0o100600, b'mock')}
result = stage.ramdisk(image(items), mods)
assert result.startswith(early)
out = unpack(result[len(early):])
assert out['hooks/encrypt'] == (0o100755, b'original unlock')
assert out['xpstrial/qrtr.ko'] == mods['xpstrial/qrtr.ko']
assert b'EARLYHOOKS="xpsqrtr udev"' in out['config'][1]
assert b'LATEHOOKS="xpsadsp"' in out['config'][1]
assert out['hooks/xpsadsp'][0] == out['hooks/xpsqrtr'][0] == 0o100755
reject(lambda: stage.ramdisk(result, mods))
reject(lambda: stage.ramdisk(image(items[:-1]), mods))
reject(lambda: stage.ramdisk(image(items + items[:1]), mods))
reject(lambda: stage.checked(b'wrong image', stage.BASE_DTB, 'DTB'))
reject(lambda: stage.once(b'aaa', b'a', b'b'))
script = stage.startup().decode()
assert script.index(r'load -nc \XPSRAM\qebspilaa64.efi') < script.index(r'load -nc \XPSRAM\slbounce.efi')
assert r'\XPSBOOT\adsp.efi' in script and 'boot.efi' not in script
assert all('if not exist \\' + n.replace('/', '\\') in script for n in stage.PAYLOADS)
assert '\n' not in script.replace('\r\n', '')
print('PASS initramfs round trip, rejection cases and EFI startup order')
