def nsh(marker,image,vm=False):
    lines=['@echo -off','echo Dell XPS 13 9345 - starting Linux']
    for i in range(32):
        lines+=[f'if exist FS{i}:\\{marker} then',f'  FS{i}:','  goto found','endif']
    lines+=['echo Missing Dell volume','goto failed',':found']
    if not vm:
        for path in ('tcblaunch.exe','XPSRAM\\slbounce.efi',image):
            lines+=[f'if not exist \\{path} then',f'  echo Missing {path}','  goto failed','endif']
        lines+=['load -nc \\XPSRAM\\slbounce.efi','if not %lasterror% == 0 then','  echo Driver load failed','  goto failed','endif']
    lines+=['\\'+image,'echo EFI returned. Status %lasterror%',':failed','echo STOP. Photograph this message.']
    return ('\r\n'.join(lines)+'\r\n').encode()
