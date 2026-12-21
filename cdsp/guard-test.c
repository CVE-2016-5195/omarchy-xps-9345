// SPDX-License-Identifier: GPL-2.0-only
#include <libfdt.h>
#include <stdio.h>
#include <stdint.h>
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include "guard.h"
static unsigned char dt[300000] __attribute__((aligned(8)));
static int check(void) {
    return xps_cdsp_machine(dt,fdt_path_offset(dt,"/soc@0/remoteproc@32300000"));
}
static void wrong(const char *path,const char *property,int off) {
    int node=fdt_path_offset(dt,path),len;
    unsigned char *p=fdt_getprop_w(dt,node,property,&len);
    assert(p && off<len);
    p[off]^=1; assert(!check()); p[off]^=1; assert(check());
}
int main(int argc, char **argv) {
    assert(argc==3);
    const char **names=(const char **) (argv+1);
    for (int i=0;i<2;++i) {
        FILE *f=fopen(names[i],"rb"); assert(f);
        int n=fread(dt,1,sizeof(dt),f); fclose(f);
        assert(fdt_check_full(dt,n)==0 && check()==i);
    }
    assert(!xps_cdsp_machine(dt,fdt_path_offset(dt,"/soc@0/remoteproc@6800000")));
    wrong("/","compatible",0);
    wrong("/soc@0/power-management@c300000","reg",4);
    wrong("/soc@0/power-management@c300000","reg",15);
    wrong("/soc@0/power-management@c300000","mboxes",3);
    wrong("/soc@0/power-management@c300000","mboxes",11);
    wrong("/soc@0/mailbox@408000","reg",6);
    wrong("/soc@0/remoteproc@32300000","qcom,qmp",3);
    puts("PASS normal, hardware-test, audio node and seven mismatched device trees");
}
