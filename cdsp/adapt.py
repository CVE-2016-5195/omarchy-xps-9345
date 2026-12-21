from pathlib import Path
import shutil
def edit(fname,old,new):
    p=Path("source/src")/fname
    s=p.read_text()
    assert s.count(old)==1,(fname,old)
    p.write_text(s.replace(old,new))
shutil.copyfile("guard.h","source/src/guard.h")
edit("pil-types.c",'\t\t.load_state = "adsp",\n','')
edit("dtb.c",'#include "qebspil.h"','#include "qebspil.h"\n#include "guard.h"')
edit("dtb.c",'if (!type)\n\t\t\tcontinue;', '''if (!type)
            continue;
        if (type->load_state && !xps_cdsp_machine(dtb, node)) {
            Print(u"XPS: CDSP QMP hardware check failed, skipping compute\\n");
            continue;
        }''')
edit("pil.c",'''\t\tqmp_send_load_state(pil->type->load_state, FALSE);
\t\tqmp_send_load_state(pil->type->load_state, TRUE);''','''        status = qmp_send_load_state(pil->type->load_state, FALSE);
        if (EFI_ERROR(status))
            return status;
        status = qmp_send_load_state(pil->type->load_state, TRUE);
        if (EFI_ERROR(status))
            return status;''')
edit("qmp.c",'''\tif (!rd(QMP_DESC_MCORE_MBOX_SIZE))''','''    /* XPS 9345 has a 1 KiB channel. Leave an occupied mailbox alone. */
    UINT32 capacity = rd(QMP_DESC_MCORE_MBOX_SIZE);
    if (mbox_off < 0x40 || (mbox_off & 3) ||
        mbox_off > 0x400 - 4 - QMP_MSG_LEN ||
        capacity < QMP_MSG_LEN || capacity > 0x400 - mbox_off)''')
edit("qmp.c",'''\tfor (i = 0; i < sizeof(buf); i++)''','''    if (rd(QMP_DESC_MCORE_MBOX_OFFSET) != mbox_off ||
        rd(QMP_DESC_MCORE_MBOX_SIZE) < QMP_MSG_LEN ||
        !wait_eq(mbox_off, 0))
        return EFI_NOT_READY;

    for (i = 0; i < sizeof(buf); i++)''')
