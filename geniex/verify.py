from pathlib import Path
import os,tempfile,subprocess as sp
def expected():
    lines=["opening calculator","calculator open","architecture 16813171 (0x1008c73)",
           "unsigned_pd 1 (0x1)","hvx_128 4 (0x4)","hmx_depth 0 (0x0)","hmx_spatial 0 (0x0)"]
    for n in range(4):
        for k,size in enumerate((1000,1000,1024)):
            data=list(range(size)) if k==0 else list(range(size,0,-1)) if k==1 else [(17*i+11)%113 for i in range(size)]
            if k==2:data[size//2]=7117
            total,maximum=sum(data),max(data)
            lines.append(f"{'static' if n else 'copy'} pass={n} pattern={k} n={size} sum={total}/{total} max={maximum}/{maximum} host=ok PASS")
    return lines+["calculator closed"]
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'mock'
        sp.run(['cc','-O2','-Wall','-Wextra','-Werror','-I'+os.environ['FASTRPC_INCLUDE'],Path(__file__).resolve().with_name('memory-mock.c'),'-o',exe],check=True)
        for i in range(17):
            r=sp.run([exe,str(i)],text=True,capture_output=True)
            assert r.returncode==(2 if i==9 else int(bool(i))),(i,r)
            if not i:assert r.stdout.splitlines()==expected()
            elif i==3:assert "max=840/1000 host=ok FAIL" in r.stdout
            elif i==4:assert "host=changed FAIL" in r.stdout
            elif i==8:assert "max=927/999 host=ok FAIL" in r.stdout
    print("All 12 host references agree. All 16 simulated errors stopped safely, including open, capabilities and both wrong maxima.")
