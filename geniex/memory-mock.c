/* CPU-only tests. The production FastRPC libraries are not linked here. */
#include <assert.h>
#include <stdarg.h>
#define main diagnostic
#include "persistent.c"
#undef main
static int live, peak, step, synced[3], mapped[3], fail, opens, closes, reads, queries;
static void *ptrs[3];
int remote_session_control(uint32_t req, void *data, uint32_t len){
    struct remote_rpc_control_unsigned_module *p=data;
    assert(req==DSPRPC_CONTROL_UNSIGNED_MODULE && len==sizeof(*p));
    assert(p->enable==1 && p->domain==3);
    return 0;
}
int calculator_open(const char *uri, remote_handle64 *h){
    assert(strstr(uri,"&_dom=cdsp"));
    if(fail==9)return -1;
    ++opens;
    *h=7;
    return 0;
}
int remote_handle_control(uint32_t req,void *data,uint32_t len){
    struct remote_dsp_capability *cap=data;
    static const int ids[]={6,1,3,7,8};
    static const unsigned values[]={0x1008c73,1,4,0,0};
    assert(opens==1 && !closes && !step && !live && queries<5);
    assert(req==DSPRPC_GET_DSP_INFO && len==sizeof(*cap) && cap->domain==3);
    assert(cap->attribute_ID==(unsigned)ids[queries]);
    cap->capability=values[queries];
    if(fail==10+queries)cap->capability++;
    ++queries;
    return fail==15 && queries==2 ? -1 : 0;
}
int calculator_close(remote_handle64 h){assert(h==7);++closes;return fail==16;}
void *rpcmem_alloc(int id,uint32_t flags,int n){
    assert(id==RPCMEM_HEAP_ID_SYSTEM && flags==RPCMEM_FLAG_CACHED && n==4096);
    if(fail==7 && live==1)return NULL;
    assert(live<3);
    ptrs[live]=calloc(1,n);peak++;
    return ptrs[live++];
}
void rpcmem_free(void *p){assert(live>0 && ptrs[live-1]==p && !mapped[live-1]);live--;free(p);}
int rpcmem_to_fd(void *p){assert(ptrs[live-1]==p);return 40+live-1;}
int fastrpc_mmap(int domain,int fd,void *p,int off,size_t size,enum fastrpc_map_flags flags){
    int i=fd-40;
    assert(domain==3 && !off && size==4096 && flags==FASTRPC_MAP_STATIC && i==live-1 && ptrs[i]==p && !mapped[i]);
    if(fail==1 && i==1)return 1;
    mapped[i]=1;return 0;
}
int fastrpc_munmap(int domain,int fd,void *p,size_t size){
    int i=fd-40;assert(domain==3 && size==4096 && ptrs[i]==p && mapped[i]);
    mapped[i]=0;return fail==6 && i==2;
}
int ioctl(int fd,unsigned long op,...){
    va_list ap;va_start(ap,op);
    struct dma_buf_sync *s=va_arg(ap,struct dma_buf_sync *);
    va_end(ap);
    int i=fd-40;
    assert(i>=0 && i<3 && mapped[i] && op==DMA_BUF_IOCTL_SYNC);
    int flags=(synced[i]<2?DMA_BUF_SYNC_WRITE:DMA_BUF_SYNC_READ)|(synced[i]%2?DMA_BUF_SYNC_END:DMA_BUF_SYNC_START);
    assert(s->flags==(uint64_t)flags);
    if(fail==2 && i==2){errno=EIO;return -1;}
    if(flags==(DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END))reads++;
    synced[i]++;return 0;
}
int calculator_sum(remote_handle64 h,const int32_t *p,int n,int64_t *v){
    assert(queries==5 && !closes);
    assert(h==7 && n==(step%3==2 ? 1024 : 1000));
    if(step>=3)assert(peak==3 && p==ptrs[step%3] && mapped[step%3] && synced[step%3]%2==0);
    if(fail==5 && step==4)return -1;
    *v=0;while(n)*v+=p[--n];return 0;
}
int calculator_max(remote_handle64 h,const int32_t *p,int n,int32_t *v){
    assert(h==7);
    *v=p[0];while(n){--n;if(p[n]>*v)*v=p[n];}
    if(fail==3 && step==4)*v=840;
    if(fail==4 && step==4)((int32_t *)ptrs[1])[0]=25;
    if(fail==8 && step==3)*v=927;
    ++step;return 0;
}
int main(int argc,char **argv){
    assert(argc==2);fail=atoi(argv[1]);
    int rc=diagnostic();
    assert(!live && opens==closes && closes==(fail!=9) && (rc!=0)==(fail!=0));
    if(fail>=9 && fail<=15)assert(!step && !peak);
    if(fail==9)assert(!queries);
    if(fail>=10 && fail<=14)assert(queries==fail-9);
    if(!fail)assert(peak==3 && step==12 && reads==9);
    if(fail==3 || fail==4)assert(step==5);
    if(fail==8)assert(step==4);
    return rc;
}
