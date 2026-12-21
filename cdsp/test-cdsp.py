import tempfile
# Execute the same C decision logic against simulated SMP2P metadata.
from pathlib import Path as P
import subprocess as sp
source=(P(__file__).resolve().parent/'xps_cdsp_handoff.c').read_text()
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
#define pr_warn(...) ((void)0)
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
 assert(pid==5 && (id==94||id==432)); *sz=340; return id==94?inbuf:outbuf;
}
static void irq_wake_thread(int i,void *p){assert(i==158);wakeups++;}
static void msleep(int i) {
 assert(i==20); pauses++;
 if(respond && wakeups && pauses==3){put32(outbuf+16,2);put32(inbuf+36,6);}
}
'''
c+=source[source.index('#define CDSP_PID'):source.index('static int __init xps_handoff_init')]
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
 put32(inbuf+8,5); put32(outbuf+8,5<<16);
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
