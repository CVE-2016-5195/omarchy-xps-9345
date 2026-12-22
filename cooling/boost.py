#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-2.0-only
"""Start the XPS 9345 fans earlier. Sends the usual seven board temperatures, but raises sensor 3 to 60-70 C
while the CPU is hot (mode full: 70 C from 55 C CPU). Never sends less than the real value. On any exit systemd turns the normal real feed back on."""
import ctypes as c,fcntl,os,socket,sys,time
from pathlib import Path
class Msg(c.Structure):_fields_=[('addr',c.c_uint16),('flags',c.c_uint16),('len',c.c_uint16),('buf',c.POINTER(c.c_uint8))]
class Rdwr(c.Structure):_fields_=[('msgs',c.POINTER(Msg)),('n',c.c_uint32)]
P=Path('/sys/module/xps_ec_feed/parameters'); RUN=Path('/run/xps-fan-boost')
def target(cpu,real,on,full=False):
    """(value to send for sensor 3, boosting?) in millidegrees. On at 60 C CPU, off below 52 C."""
    if full:   # strongest tested response, starts at 55 C
        on=cpu>=55000 or (on and cpu>=50000); return (max(real,70000) if on else real),on
    on=cpu>=60000 or (on and cpu>=52000)
    return (max(real,min(70000,max(60000,cpu))) if on else real),on
def main():
    assert Path('/proc/device-tree/model').read_bytes()==b'Dell XPS 13 9345\0'
    ec,=Path('/sys/bus/i2c/drivers/xps-ec-feed').glob('*-003b'); p=ec.resolve(); assert 'b94000.i2c' in str(p)
    fd=os.open('/dev/i2c-'+p.name.split('-')[0],os.O_RDWR)
    zones=[z.with_name('temp') for z in Path('/sys/class/thermal').glob('thermal_zone*/type') if z.read_text().startswith('cpu')]; assert len(zones)==30
    n=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM); addr=os.environ['NOTIFY_SOCKET']; addr='\0'+addr[1:] if addr[0]=='@' else addr
    def send(i,mc):
        v=mc//100; b=(c.c_uint8*6)(0xfb,0x20,i+2,2,v&255,v>>8); fcntl.ioctl(fd,0x0707,Rdwr((Msg*1)(Msg(0x3b,0,6,b)),1))
    num=lambda k:int((P/k).read_text())
    (P/'report').write_text('N\n'); time.sleep(.25); cf=os.open(RUN/'reports',os.O_RDWR|os.O_CREAT|os.O_TRUNC,0o644); os.pwrite(cf,b'%012d'%0,0)
    on=False; out=None; count=0; cpu=0; tick=0; samples=num('samples'); errors=num('errors'); seen=time.monotonic()
    n.sendto(b'READY=1',addr)
    while True:
        now=time.monotonic(); t=list(map(int,(ec/'temperatures').read_text().split()))
        s=num('samples')
        if s!=samples:samples,seen=s,now
        if now-seen>1.5 or len(t)!=7 or not all(0<v<100000 for v in t) or num('errors')!=errors:raise SystemExit('board sensors not trustworthy')
        if now>=tick:
            cpu=max(int(z.read_text()) for z in zones); tick=now+.4
            if not 0<cpu<125000:raise SystemExit('CPU sensor')
            want,on=target(cpu,t[2],on,sys.argv[1:]==['full'])
            out=want if out is None or want>=out else max(want,out-400)   # rise at once, fall 1 C per second
            (RUN/'state').write_text(f'cpu {cpu/1000:.1f} real {t[2]/1000:.1f} sent {max(out,t[2])/1000:.1f} boost {int(on)}\n')
            n.sendto(b'WATCHDOG=1',addr)
        for i,v in enumerate(t):send(i,max(v,out) if i==2 else v)
        count+=1; os.pwrite(cf,b'%012d'%count,0); time.sleep(.08)   # fixed width, so readers never see a partial number
if __name__=='__main__':main()
