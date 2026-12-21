// SPDX-License-Identifier: GPL-2.0-only
/* Matched calculator test with each shared input mapped for its entire life. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <linux/dma-buf.h>
#include <errno.h>
#include <unistd.h>
#include <remote.h>
#include <rpcmem.h>
extern int calculator_open(const char *, remote_handle64 *);
extern int calculator_close(remote_handle64);
extern int calculator_sum(remote_handle64, const int32_t *, int, int64_t *);
extern int calculator_max(remote_handle64, const int32_t *, int, int32_t *);

enum { LEN=1024, SIZE=LEN*sizeof(int32_t) };
/* Use the public query API after opening the calculator so libcdsprpc
 * can reuse its active CDSP session. Do not start a separate caps task. */
static int capabilities(void) {
    static const struct { uint32_t id, value; const char *name; } attrs[]={
        {ARCH_VER,0x1008c73,"architecture"},
        {UNSIGNED_PD_SUPPORT,1,"unsigned_pd"},
        {HVX_SUPPORT_128B,4,"hvx_128"},
        {HMX_SUPPORT_DEPTH,0,"hmx_depth"},
        {HMX_SUPPORT_SPATIAL,0,"hmx_spatial"},
    };
    for(size_t i=0;i<sizeof(attrs)/sizeof(attrs[0]);i++){
        struct remote_dsp_capability cap={.domain=CDSP_DOMAIN_ID,.attribute_ID=attrs[i].id};
        int rc=remote_handle_control(DSPRPC_GET_DSP_INFO,&cap,sizeof(cap));
        if(rc){printf("query %s failed %#x\n",attrs[i].name,rc);return 1;}
        printf("%s %u (0x%x)\n",attrs[i].name,cap.capability,cap.capability);
        if(cap.capability!=attrs[i].value)return 1;
    }
    return 0;
}
struct sample {
    int32_t expect[LEN],*buf;
    int fd, mapped, n;
    int64_t sum;
    int32_t peak;
};
static int syncbuf(int fd, uint64_t flags) {
    struct dma_buf_sync sync={.flags=flags};
    int rc;
    do {rc=ioctl(fd,DMA_BUF_IOCTL_SYNC,&sync);} while(rc<0 && (errno==EINTR || errno==EAGAIN));
    if(rc) perror("DMA_BUF_IOCTL_SYNC");
    return rc;
}
static void init(struct sample *s, int k) {
    s->n=k==2 ? LEN : 1000;
    for(int i=0;i<s->n;i++) {
        int32_t v=k==0 ? i : k==1 ? s->n-i : i==s->n/2 ? 7117 : (17*i+11)%113;
        s->expect[i]=v;
        s->sum+=v;
        if(s->peak<v)s->peak=v;
    }
}
static int prepare(struct sample *s) {
    s->buf=rpcmem_alloc(RPCMEM_HEAP_ID_SYSTEM,RPCMEM_FLAG_CACHED,SIZE);
    if(!s->buf)return 1;
    s->fd=rpcmem_to_fd(s->buf);
    if(s->fd<0)return 1;
    int rc=fastrpc_mmap(CDSP_DOMAIN_ID,s->fd,s->buf,0,SIZE,FASTRPC_MAP_STATIC);
    if(rc){printf("static map failed %#x\n",rc);return 1;}
    s->mapped=1;
    if(syncbuf(s->fd,DMA_BUF_SYNC_WRITE|DMA_BUF_SYNC_START))return 1;
    memcpy(s->buf,s->expect,SIZE);
    return syncbuf(s->fd,DMA_BUF_SYNC_WRITE|DMA_BUF_SYNC_END);
}
static int check(remote_handle64 h,struct sample *s,int k,int pass) {
    const int32_t *p=pass ? s->buf : s->expect;
    int64_t sum=-1;
    int32_t peak=-1;
    int rc=calculator_sum(h,p,s->n,&sum);
    if(rc){printf("sum failed %#x\n",rc);return 1;}
    rc=calculator_max(h,p,s->n,&peak);
    if(rc){printf("max failed %#x\n",rc);return 1;}
    int unchanged=1;
    if(pass){
        if(syncbuf(s->fd,DMA_BUF_SYNC_READ|DMA_BUF_SYNC_START))return 1;
        unchanged=memcmp(s->buf,s->expect,SIZE)==0;
        if(syncbuf(s->fd,DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END))return 1;
    }
    int ok=(sum==s->sum && peak==s->peak && unchanged);
    printf("%s pass=%d pattern=%d n=%d sum=%ld/%ld max=%d/%d host=%s %s\n",
           pass?"static":"copy",pass,k,s->n,(long)sum,(long)s->sum,peak,s->peak,
           unchanged?"ok":"changed",ok?"PASS":"FAIL");
    return !ok;
}
int main(void) {
    struct sample tests[3]={0};
    setbuf(stdout,NULL);
    if(sysconf(_SC_PAGESIZE)!=SIZE)return 2;
    struct remote_rpc_control_unsigned_module cfg={.domain=CDSP_DOMAIN_ID,.enable=1};
    int rc=remote_session_control(DSPRPC_CONTROL_UNSIGNED_MODULE,&cfg,sizeof(cfg));
    if(rc){printf("session error %#x\n",rc);return 2;}
    remote_handle64 h=0;
    puts("opening calculator");
    rc=calculator_open("file:///libcalculator_skel.so?calculator_skel_handle_invoke&_modver=1.0&_idlver=1.2.3" CDSP_DOMAIN,&h);
    if(rc){printf("open error %#x\n",rc);return 2;}
    puts("calculator open");
    rc=capabilities();
    for(int k=0;k<3 && !rc;k++){
        init(&tests[k],k);
        rc=check(h,&tests[k],k,0);
    }
    for(int k=0;k<3 && !rc;k++)rc=prepare(&tests[k]);
    for(int pass=1;pass<=3 && !rc;pass++)
        for(int k=0;k<3 && !rc;k++)rc=check(h,&tests[k],k,pass);
    for(int k=2;k>=0;k--){
        struct sample *s=&tests[k];
        if(s->mapped && fastrpc_munmap(CDSP_DOMAIN_ID,s->fd,s->buf,SIZE)){
            puts("static unmap failed");
            rc=1;
        }
    }
    if(calculator_close(h)){puts("close failed");rc=1;}
    else puts("calculator closed");
    for(int k=2;k>=0;k--)if(tests[k].buf)rpcmem_free(tests[k].buf);
    return rc?1:0;
}
