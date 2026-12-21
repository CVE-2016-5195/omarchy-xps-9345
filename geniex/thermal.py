#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-2.0-only
"""XPS 9345 Qwen4 workload guard. No elevated access, trip writes or fan overrides."""
import os, select, signal, subprocess as sp, sys, time, uuid
from pathlib import Path
HERE = Path(__file__).resolve()
NORMAL, WARM, DRAIN = 180, 60, 20  # percent of one CPU
COLD_START, SLOW, STOP, RECOVER = 60000, 68000, 78000, 58000
CORES = {0, 4, 8}
SENSORS = ({f'cpu{i}-{j}-{side}-thermal' for i in range(3) for j in range(4) for side in ('top','btm')}
           | {f'cpuss{i}-{side}-thermal' for i in range(3) for side in ('top','btm')}
           | {f'gpuss-{i}-thermal' for i in range(8)} | {f'nsp{i}-thermal' for i in range(4)})
def find_sensors(root=Path('/sys/class/thermal')):
    paths = {}
    for z in root.glob('thermal_zone*'):
        name=(z/'type').read_text().strip()
        if name in SENSORS:
            if name in paths:raise RuntimeError('Duplicate temperature sensor '+name)
            paths[name]=z/'temp'
    if set(paths)!=SENSORS:
        raise RuntimeError('Missing XPS temperature sensors: '+', '.join(sorted(SENSORS-set(paths))))
    return paths

def hottest(sensors):
    if set(sensors)!=SENSORS:raise RuntimeError('Incomplete temperature sensor set')
    readings=[]
    for name,p in sensors.items():
        value=int(p.read_text())
        if not 0<value<=150000:raise RuntimeError('Invalid temperature reading from '+name)
        readings.append((value,name))
    return max(readings)

def cool_enough():
    t,name=hottest(find_sensors())
    if t>=COLD_START:raise RuntimeError(f'Wait for cooling. {name} is at {t/1000:.1f} C. Startup requires all sensors below 60 C.')
    return t

def target(current,t):
    if current==DRAIN or t>=STOP:return DRAIN
    if t>=SLOW or (current==WARM and t>RECOVER):return WARM
    return NORMAL

def wrap(argv,kind):
    if kind not in ('server','terminal','probe'):raise ValueError('Unknown workload')
    if kind!='probe' and (not argv or argv[0]!='/usr/bin/bwrap'):raise ValueError('Expected the private GenieX sandbox')
    unit='qwen4-protected-'+uuid.uuid4().hex+'.scope'
    return ['/usr/bin/systemd-run','--user','--scope','--quiet','--collect','--unit='+unit,
            '--property=CPUQuota='+str(NORMAL)+'%','--property=CPUQuotaPeriodSec=20ms',
            '/usr/bin/python3','-I',str(HERE),'--worker',unit,kind,*argv]

def preflight():
    cool_enough()
    sp.run(wrap([], 'probe'),check=True)

def quota_ok(group,limit):
    amount,period=(group/'cpu.max').read_text().strip().split()
    if amount=='max' or not (0<int(amount)*100<=limit*int(period)) or not 0<int(period)<=20000:
        raise RuntimeError('CPU cgroup limit is not active')

def change(group,limit):
    sp.run(['/usr/bin/systemctl','--user','set-property','--runtime',group.name,
            'CPUQuota='+str(limit)+'%'],timeout=4,check=True)
    quota_ok(group,limit)

def report(msg):
    print('Qwen4 thermal guard: '+msg,file=sys.stderr,flush=True)

def discharge(child,kind):
    # The server supervisor handles EOF by requesting a single orderly shutdown.
    # It lets the current generation finish before unloading FastRPC.
    if kind=='server':
        child.stdin.close()
    elif child.poll() is None:
        child.terminate()  # only sandboxed CPU/GPU terminal sessions, no DSP node

def monitor(child,kind,group,sensors):
    tier=NORMAL
    draining=False
    def begin_drain(reason):
        nonlocal draining
        if not draining:
            draining=True
            report(reason+' Closing after pending work.')
            discharge(child,kind)
    while child.poll() is None:
        try:
            t,name=hottest(sensors)
            new=target(tier,t)
            if new!=tier:
                change(group,new)
                tier=new
                report(f'{name} {t/1000:.1f} C, CPU quota {tier}%.')
            else:quota_ok(group,tier)
            if tier==DRAIN:begin_drain('Temperature cutoff reached.')
        except (OSError,ValueError,RuntimeError,sp.SubprocessError) as err:
            if not draining:report('Sensor or limit failure: '+str(err))
            if tier!=DRAIN:
                try:change(group,DRAIN);tier=DRAIN
                except (OSError,ValueError,RuntimeError,sp.SubprocessError):pass
            begin_drain('Cannot verify safe operation.')
        if kind=='server' and not draining:
            if select.select([0],[],[],0.5)[0] and not os.read(0,128):
                draining=True
                discharge(child,kind)
        else:time.sleep(.5)
    return child.wait()

def worker(unit,kind,argv):
    if not unit.startswith('qwen4-protected-') or not unit.endswith('.scope'):
        raise RuntimeError('Unexpected workload scope')
    path=next(line[3:] for line in Path('/proc/self/cgroup').read_text().splitlines() if line.startswith('0::'))
    group=Path('/sys/fs/cgroup')/path.lstrip('/')
    if group.name!=unit:raise RuntimeError('Not inside the dedicated Qwen4 scope')
    quota_ok(group,NORMAL)
    os.sched_setaffinity(0,CORES)
    if os.sched_getaffinity(0)!=CORES:raise RuntimeError('Cannot limit CPU affinity')
    temp=cool_enough()
    if kind=='probe':
        change(group,WARM)
        change(group,DRAIN)
        print(f'Qwen4 guard verified {len(SENSORS)} sensors, peak {temp/1000:.1f} C, CPU caps 180/60/20% and CPUs 0,4,8.')
        return 0
    if kind not in ('terminal','server') or not argv or argv[0]!='/usr/bin/bwrap':
        raise RuntimeError('Invalid GenieX child')
    if kind=='terminal' and any(x in argv for x in ('/dev/fastrpc-cdsp','/dev/dma_heap/system')):
        raise RuntimeError('Direct terminal access to FastRPC is disabled')
    # A terminal-only client can stop immediately. Do not leave an orphan
    # workload if the sandbox supervisor exits. Server RPCs drain via EOF.
    if kind=='terminal':
        argv=[argv[0],'--die-with-parent',*argv[1:]]
    sensors=find_sensors()
    child=sp.Popen(argv,stdin=sp.PIPE if kind=='server' else None)
    if kind=='terminal':
        signal.signal(signal.SIGINT,signal.SIG_IGN)
    return monitor(child,kind,group,sensors)

if __name__=='__main__':
    try:
        if sys.argv[1:]==['--check']:preflight()
        elif len(sys.argv)>=4 and sys.argv[1]=='--worker':
            sys.exit(worker(sys.argv[2],sys.argv[3],sys.argv[4:]))
        else:sys.exit('Use --check')
    except (OSError,ValueError,RuntimeError,sp.SubprocessError,StopIteration) as e:
        sys.exit('Qwen4 workload refused: '+str(e))
