"""Use fictional answers. No disk access and no clock changes."""
import check, chooser, sys, io
from contextlib import redirect_stderr, nullcontext
from datetime import datetime
from unittest.mock import patch
from pathlib import Path
assert __debug__
def run(passwords,keys,ready=True,changed=False,late_error=False):
    stages=[]
    def hw():
        stages.append("hardware")
        if late_error and len(stages)>1:
            raise RuntimeError("disk changed")
    def read(path):
        if path.name=='earliest':return '1'
        return '{"changed":true}' if changed and path.parent.name=="root" else '{}'
    with patch.object(check,"hardware",hw), patch.object(Path,"read_text",read), \
         patch.object(Path,"is_file",return_value=ready), patch.object(check,"validate_config",return_value="simulated"), \
         patch.object(chooser,"visible_password",side_effect=passwords) as entry, \
         patch.object(chooser,"controls",nullcontext), patch.object(chooser,"key",side_effect=keys) as prompt, \
         patch.object(sys,"argv",["check.py","confirm"]), redirect_stderr(io.StringIO()):
        try:check.main()
        except RuntimeError as err:return (str(err),entry.call_count,prompt.call_count,len(stages))
        except SystemExit as err:return (err.code,entry.call_count,prompt.call_count,len(stages))
        return ('confirmed',entry.call_count,prompt.call_count,len(stages))

def tests():
    yes=(['simulated','simulated'],['down','enter'])
    assert run(*yes)==('confirmed',2,2,2)
    assert run(*yes,ready=False)==('Preflight was not completed',0,0,1)
    assert run(*yes,changed=True)==('Answer files changed',0,0,1)
    assert run(*yes,late_error=True)==('disk changed',2,2,2)
    assert run([''],[])==(20,1,0,1)
    assert run(['simulated',''],[])==(20,2,0,1)
    assert run(['simulated','typo',''],[])==(20,3,0,1)
    assert run(['typo','simulated',''],[])==(20,3,0,1)
    assert run(['simulated ','simulated ',''],[])==(20,3,0,1)
    assert run(['bad','bad','wrong','wrong','Simulated','Simulated'],[])==('Password did not match after three attempts. No installation.',6,0,1)
    assert run(['oops','simulated']+yes[0],yes[1])==('confirmed',4,2,2)
    assert run(['oops','oops']+yes[0],yes[1])==('confirmed',4,2,2)
    for keys in (['enter'],['esc'],['down','esc'],['down','up','enter'],['up','enter'],
                 ['right','enter'],[None,'enter'],['x','enter']):
        assert run(yes[0],keys)==(20,2,len(keys),1)
    adjust=chooser.adjust
    assert adjust(datetime(2028,1,31),1,1,2025)==datetime(2028,2,29)
    assert adjust(datetime(2028,2,29),2,1,2025)==datetime(2029,2,28)
    assert adjust(datetime(2026,1,1),0,-1,2025)==datetime(2026,1,31)
    assert adjust(datetime(2026,1,1),3,-1,2025).hour==23
    assert adjust(datetime(2026,1,1,0,59),4,1,2025).minute==0
    print('PASS: double entry, saved password, safe default, cancellation, explicit selection, late drive changes and calendar.')

if __name__=='__main__':tests()
