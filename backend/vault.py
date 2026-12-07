"""Standard 7z AES archives. Password via stdin, never a command-line argument."""
import os
import sys
import subprocess
import shutil
from pathlib import Path
from uuid import uuid4
from . import engine
from winreinstall.safety import no_links,inside


def executable():
    candidates=[Path(sys.executable).parent/'7z.exe',Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'7-Zip/7z.exe']
    for path in candidates:
        if path.is_file():return str(no_links(path))
    raise ValueError('7-Zip не найден. Нужна сборка с включённым 7-Zip.')


def command(args,password,cwd=None):
    result=subprocess.run([executable(),*args,*(['-p'] if args[0]=='a' else []),'-sccUTF-8'],input=(password+'\n'+password+'\n').encode('utf-8'),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=cwd,creationflags=0x08000000 if os.name=='nt' else 0)
    if result.returncode:raise ValueError('Операция архива не выполнена. Проверьте пароль, свободное место и целостность архива.')
    return result.stdout.decode('utf-8',errors='strict')


def protect(root,destination,password,checkpoint):
    if not isinstance(password,str) or len(password)<12 or '\n' in password or '\r' in password:raise ValueError('Нужен пароль минимум 12 символов без переводов строки.')
    root=no_links(Path(root));destination=no_links(Path(destination))
    manifest,_=engine.verify(root,checkpoint)
    if manifest.status=='incomplete':raise ValueError('Копия не завершена.')
    if destination.is_relative_to(root):raise ValueError('Архив должен находиться вне исходной копии.')
    archive=destination/('Protected-'+uuid4().hex[:12]+'.7z')
    checkpoint();command(['a','-t7z','-mhe=on','-bso0','-bsp0',str(archive),'.'],password,root)
    checkpoint();command(['t','-bso0','-bsp0',str(archive)],password)
    engine.verify(root,checkpoint)
    return {'path':str(archive),'warnings':['Исходная незашифрованная копия сохранена. Сохраните пароль отдельно; восстановить его нельзя.']}


def unlock(archive,destination,password,checkpoint):
    if not isinstance(password,str) or '\n' in password or '\r' in password:raise ValueError('Неверный пароль.')
    archive=no_links(Path(archive));destination=no_links(Path(destination))
    listing=command(['l','-slt',str(archive)],password).replace('\r\n','\n')
    entries=[]
    for block in listing.split('\n\n'):
        fields=dict(line.split(' = ',1) for line in block.splitlines() if ' = ' in line)
        if 'Path' not in fields or 'Type' in fields:continue
        name=fields['Path'].rstrip('\r')
        if name==str(archive):continue
        if any('Link' in key for key in fields):raise ValueError('Ссылки в архиве запрещены.')
        size=int(fields.get('Size','0').strip())
        if size<0:raise ValueError('Неверный размер файла.')
        entries.append((name,size,(fields.get('Folder','').strip()=='+' or fields.get('Attributes','').strip().startswith('D'))))
    if not entries or len(entries)>20000 or sum(e[1] for e in entries)>shutil.disk_usage(destination).free-16*1024*1024:raise ValueError('Недостаточно места или неверный архив.')
    target=destination/('Unlocked-'+uuid4().hex[:12])
    for name,_,_ in entries:inside(target,name)
    target.mkdir()
    for name,size,folder in entries:
        checkpoint();path=inside(target,name)
        if folder:path.mkdir(parents=True,exist_ok=True);continue
        path.parent.mkdir(parents=True,exist_ok=True)
        proc=subprocess.Popen([executable(),'x','-so','-sccUTF-8',str(archive),'--',name],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=0x08000000 if os.name=='nt' else 0)
        try:
            proc.stdin.write((password+'\n').encode('utf-8'));proc.stdin.close();total=0
            with path.open('xb') as output:
                while chunk:=proc.stdout.read(1024*1024):
                    checkpoint();total+=len(chunk)
                    if total>size:raise ValueError('Распакованный файл превышает заявленный размер.')
                    output.write(chunk)
            if proc.wait()!=0 or total!=size:raise ValueError('Ошибка пароля или повреждённый архив.')
        finally:
            if proc.poll() is None:proc.terminate();proc.wait()
    engine.verify(target,checkpoint)
    return {'path':str(target),'warnings':[]}
