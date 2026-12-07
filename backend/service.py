from __future__ import annotations
from pathlib import Path
from dataclasses import asdict
import json
import os
import threading
from datetime import datetime

from . import engine, readiness, personal, transfer, vault
from winreinstall import admin, winget_ops
from winreinstall.manifest import BackupManifest
from winreinstall.safety import no_links, inside, digest

DEFAULT={'registry':True,'winget':True,'installers':False,'wallpaper':True,'taskbar':True,'wifi':False,'drivers':False,'wifi_passwords':False}

class Service:
    def __init__(self,profile,emit=lambda value:None):
        self.profile=Path(profile);self.profile.mkdir(parents=True,exist_ok=True)
        self.emit=emit;self.lock=threading.RLock();self.cancel_event=threading.Event();self.thread=None;self.plan=None;self.inspected=None
        self.preferences={'destination':'','sources':[],'restore':'','selected':dict(DEFAULT),'personal_sources':[],'personal_destination':'','personal_conflict':'new'}
        self.history=[];self.configuration_error=None;self.readiness=None
        self.preferences['preparation']={'scenario':'clean','erase_target':'','checks':{key:False for key in readiness.CHECKS}}
        self.job={'status':'idle','kind':'','log':[],'progress':None}
        for filename,attribute in [('preferences.json','preferences'),('history.json','history')]:
            path=self.profile/filename
            if path.exists():
                try:
                    data=json.loads(path.read_text(encoding='utf-8'))
                    if attribute=='preferences':
                        if not isinstance(data,dict) or not isinstance(data.get('sources'),list) or not isinstance(data.get('selected'),dict):raise ValueError('Неверная конфигурация')
                        if 'preparation' in data:
                            readiness.validate_preparation(data['preparation'])
                            preparation=self.preferences['preparation']
                            preparation.update({k:v for k,v in data['preparation'].items() if k!='checks'})
                            preparation['checks'].update(data['preparation'].get('checks',{}))
                            data={k:v for k,v in data.items() if k!='preparation'}
                        self.preferences.update(data)
                    elif not isinstance(data,list):raise ValueError('Неверная история')
                    else:self.history=data[-20:]
                except (ValueError,OSError) as exc:self.configuration_error=f'Не удалось прочитать {filename}. Файл сохранён без изменений: {exc}'

    def save(self,filename,value):
        target=self.profile/filename
        temporary=self.profile/(filename+'.tmp')
        temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
        os.replace(temporary,target)

    def busy(self):return self.thread is not None and self.thread.is_alive()

    def checkpoint(self):
        if self.cancel_event.is_set():raise engine.Cancelled('Остановка запрошена. Выполненные действия сохранены.')

    def log(self,text):
        with self.lock:
            self.job['log']=(self.job['log']+[str(text)])[-300:]
            self.notify()

    def progress(self,current,total,name,*extra):
        with self.lock:
            self.job['progress']={'current':current,'total':total,'name':name,'file_current':extra[0] if extra else None,'file_total':extra[1] if extra else None}
            self.notify()

    def public_plan(self):
        if not self.plan:return None
        if self.plan['kind'].startswith('personal_'):return {k:v for k,v in self.plan.items() if k not in {'entries','manifest_hash'}}
        value={k:v for k,v in self.plan.items() if k not in {'candidates','programs','hashes','manifest_hash'}}
        if self.plan['kind']=='backup':
            value.update(installer_count=len(self.plan['candidates']),program_count=len(self.plan['programs']),files=[Path(v['source']).name for v in self.plan['candidates'][:50]])
        else:value['file_count']=len(self.plan['hashes'])
        return value

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps({'preferences':self.preferences,'readiness':self.readiness,'assessment':readiness.assess(self.readiness,self.preferences['preparation'],self.preferences['destination']),'job':self.job,'plan':self.public_plan(),'inspected':self.inspected,'history':self.history,'admin':admin.is_admin(),'winget':winget_ops.is_available(),'configuration_error':self.configuration_error},ensure_ascii=False))

    def notify(self):self.emit(self.snapshot())

    def start(self,kind,work):
        if self.busy():raise ValueError('Дождитесь окончания текущей операции.')
        self.cancel_event.clear();self.job={'status':'running','kind':kind,'log':[],'progress':None,'started':datetime.now().isoformat(timespec='seconds')}
        def run():
            try:
                result=work()
                with self.lock:
                    self.job.update(status='done',result=result)
                    if kind in {'backup','restore','personal_backup','personal_restore','suite_kit','suite_protect','suite_unlock','suite_settings'}:
                        self.history.append({'kind':kind,'time':datetime.now().isoformat(timespec='seconds'),'path':result['path'],'warnings':result.get('warnings',[]),'status':'partial' if result.get('warnings') else 'done'})
                        self.history=self.history[-20:]
                        try:self.save('history.json',self.history)
                        except OSError as exc:
                            result.setdefault('warnings',[]).append('Операция выполнена, но журнал не удалось записать: '+str(exc))
            except engine.Cancelled as exc:
                with self.lock:self.job.update(status='cancelled',error=str(exc))
            except Exception as exc:
                with self.lock:self.job.update(status='error',error=str(exc))
            finally:self.notify()
        self.thread=threading.Thread(target=run,name='winreinstall-operation',daemon=False);self.thread.start()
        return self.snapshot()

    def dispatch(self,method,params=None):
        params=params or {}
        if method in {'bootstrap','snapshot'}:return self.snapshot()
        if method=='cancel':
            self.cancel_event.set();self.log('Остановка запрошена: текущая системная команда должна завершиться, следующие шаги не начнутся.')
            return self.snapshot()
        if method=='shutdown':
            if self.busy():raise ValueError('Операция ещё выполняется. Дождитесь её завершения.')
            return True
        if self.busy():raise ValueError('Дождитесь окончания текущей операции.')
        if self.configuration_error and method in {'personal_configure','personal_plan','configure','prepare_backup','prepare_restore','execute','configure_preparation','scan_readiness'}:raise ValueError(self.configuration_error)
        if method=='configure_archive':
            if self.configuration_error:raise ValueError(self.configuration_error)
            path=no_links(Path(params['path']))
            if not path.is_file() or path.suffix.lower()!='.7z':raise ValueError('Нужен 7z-файл.')
            self.preferences['archive_path']=str(path);self.save('preferences.json',self.preferences);return self.snapshot()
        if method=='suite':
            if self.configuration_error:raise ValueError(self.configuration_error)
            action=params.get('action')
            if action=='known_add':
                choices=transfer.known_folders();index=params.get('folder')
                if type(index) is not int or not 0<=index<len(choices):raise ValueError('Неверная папка.')
                return self.dispatch('personal_configure',{'source':choices[index]['path']})
            if action=='resume':
                self.plan=json.loads((self.profile/'transfer-plan.json').read_text(encoding='utf-8'))
                self.plan['resume']=True
                return self.snapshot()
            if action=='reset_queue':
                self.save('package-progress.json',{});return self.snapshot()
            if action in {'kit','protect','unlock','settings','network'} and not self.preferences['personal_destination']:raise ValueError('Сначала выберите папку назначения.')
            def work():
                root=Path(self.preferences['restore']);dest=Path(self.preferences['personal_destination'])
                if action=='known':return {'path':'','details':{'folders':transfer.known_folders()},'warnings':[]}
                if action=='packages':
                    packages=transfer.package_ids(root,self.checkpoint)
                    queuepath=self.profile/'package-progress.json'
                    previous=json.loads(queuepath.read_text(encoding='utf-8')) if queuepath.exists() else {}
                    items=previous.get('items',{}) if previous.get('backup')==digest(root/'manifest.json',self.checkpoint) else {}
                    return {'path':str(root),'details':{'packages':packages},'items':items,'warnings':[]}
                if action=='install':return transfer.install_queue(self,params.get('selected'))
                if action=='kit':return transfer.prepare_kit(root,dest,params['runtime'],self.checkpoint)
                if action=='protect':return vault.protect(root,dest,params.get('password',''),self.checkpoint)
                if action=='unlock':return vault.unlock(self.preferences.get('archive_path',''),dest,params.get('password',''),self.checkpoint)
                if action=='hydrate':return transfer.hydrate(self.preferences['personal_sources'],self.checkpoint,self.log)
                if action=='network':return transfer.network_backup(root,dest,self.checkpoint,self.log,self.progress)
                if action=='settings':return transfer.settings_backup(dest,self.checkpoint,self.log,self.progress)
                if action=='report':
                    self.readiness=readiness.scan(self.preferences['destination'],self.checkpoint)
                    return {'path':str(root),'details':{'activation':self.readiness.get('activation'),'devices':self.readiness.get('device_errors'),'preparation':readiness.assess(self.readiness,self.preferences['preparation'],self.preferences['destination']),'history':self.history},'warnings':['Активацию, Windows Update и Диспетчер устройств проверьте вручную.']}
                raise ValueError('Неизвестная операция переноса.')
            return self.start('suite_'+str(action),work)
        if method=='configure_preparation':
            values=readiness.validate_preparation(params)
            preparation=self.preferences['preparation']
            preparation.update({k:v for k,v in values.items() if k!='checks'})
            preparation['checks'].update(values.get('checks',{}))
            self.save('preferences.json',self.preferences)
            return self.snapshot()
        if method=='scan_readiness':
            self.readiness=None
            destination=self.preferences['destination']
            def scan():
                self.log('Читаем сведения Windows, дисков и состояние BitLocker. Ключи и содержимое документов не читаются.')
                self.readiness=readiness.scan(destination,self.checkpoint)
                return {'path':destination,'warnings':self.readiness['issues']}
            return self.start('scan_readiness',scan)
        if method=='configure':
            if self.configuration_error:raise ValueError(self.configuration_error)
            if set(params)-{'destination','source','remove_source','restore','selected'}:raise ValueError('Неизвестная настройка.')
            for key in ('destination','source','restore'):
                if key in params:
                    value=no_links(Path(params[key]))
                    if not value.is_dir():raise ValueError('Папка недоступна.')
                    if key=='source':
                        if str(value) not in self.preferences['sources']:self.preferences['sources'].append(str(value))
                    else:self.preferences[key]=str(value)
                    if key=='restore':self.inspected=None
            if 'remove_source' in params:
                index=params['remove_source']
                if type(index) is not int or not 0<=index<len(self.preferences['sources']):raise ValueError('Папка не найдена.')
                del self.preferences['sources'][index]
            if 'selected' in params:
                values=params['selected']
                if not isinstance(values,dict) or set(values)-set(DEFAULT) or any(type(v) is not bool for v in values.values()):raise ValueError('Неверный выбор компонентов.')
                self.preferences['selected'].update(values)
            self.plan=None;self.save('preferences.json',self.preferences)
            return self.snapshot()
        if method=='personal_policy':
            if self.configuration_error:raise ValueError(self.configuration_error)
            if params.get('policy') not in {'new','skip','keep_both'}:raise ValueError('Неверный вариант конфликта.')
            self.preferences['personal_conflict']=params['policy'];self.plan=None;self.save('preferences.json',self.preferences);return self.snapshot()
        if method=='personal_configure':
            if set(params)-{'source','destination','clear'}:raise ValueError('Неизвестная настройка.')
            for key in ('source','destination'):
                if key in params:
                    path=no_links(Path(params[key]))
                    if not path.is_dir():raise ValueError('Папка недоступна.')
                    if key=='source':
                        if str(path) not in self.preferences['personal_sources']:self.preferences['personal_sources'].append(str(path))
                    else:self.preferences['personal_destination']=str(path)
            if params.get('clear') is True:self.preferences['personal_sources']=[]
            self.plan=None;self.save('preferences.json',self.preferences)
            return self.snapshot()
        if method=='personal_plan':
            restoring=params.get('restore') is True
            def prepare():
                self.plan=personal.plan_restore(self.preferences['restore'],self.preferences['personal_destination'],self.checkpoint,self.preferences['personal_conflict']) if restoring else personal.plan_backup(self.preferences['destination'],self.preferences['personal_sources'],self.checkpoint)
                return self.public_plan()
            self.plan=None
            return self.start('personal_plan',prepare)
        if method=='prepare_backup':
            def prepare():
                self.plan=engine.prepare_backup(self.preferences['destination'],self.preferences['sources'],self.preferences['selected'],self.checkpoint,self.log)
                return self.public_plan()
            self.plan=None
            return self.start('prepare_backup',prepare)
        if method=='inspect':
            self.plan=None;self.inspected=None
            def inspect():
                root=Path(self.preferences['restore']);manifest=BackupManifest.load(root)
                self.inspected={'path':str(root),'manifest':manifest.to_dict(),'verified':False}
                return self.inspected
            return self.start('inspect',inspect)
        if method=='verify':
            def verify():
                root=Path(self.preferences['restore'])
                manifest,_=engine.verify(root,self.checkpoint,self.progress)
                self.inspected={'path':str(root),'manifest':manifest.to_dict(),'verified':manifest.schema_version>=2}
                return self.inspected
            return self.start('verify',verify)
        if method=='prepare_restore':
            def prepare():
                self.plan=engine.prepare_restore(self.preferences['restore'],params.get('selected'),params.get('trust_legacy') is True,self.checkpoint,self.progress)
                return self.public_plan()
            self.plan=None
            return self.start('prepare_restore',prepare)
        if method in {'describe_plan','execute'}:
            if not self.plan or params.get('id')!=self.plan['id']:raise ValueError('План устарел. Подготовьте новый.')
            if method=='describe_plan':return self.public_plan()
            plan=self.plan;self.plan=None
            if plan['kind']=='personal_backup':self.save('transfer-plan.json',plan)
            if plan['kind'].startswith('personal_'):return self.start(plan['kind'],lambda:personal.execute(plan,self.log,self.progress,self.checkpoint))
            if plan['kind']=='backup':return self.start('backup',lambda:engine.run_backup(plan,self.log,self.progress,self.checkpoint))
            return self.start('restore',lambda:engine.run_restore(plan,self.log,self.progress,self.checkpoint))
        if method=='installer':
            if not self.inspected:raise ValueError('Сначала откройте копию.')
            root=Path(self.preferences['restore']);manifest=BackupManifest.load(root)
            index=params.get('index')
            if type(index) is not int or not 0<=index<len(manifest.installers):raise ValueError('Установщик не найден.')
            entry=manifest.installers[index];path=inside(root,entry.backup_path)
            if path.stat().st_size!=entry.size_bytes or digest(path)!=entry.sha256.lower():raise ValueError('Контрольная сумма установщика не совпадает. Запуск запрещён.')
            return {'path':str(path),'name':path.name}
        if method=='open_folder':
            which=params.get('which')
            if which=='backup':value=(self.job.get('result') or {}).get('path') if self.job.get('kind')=='backup' else self.preferences['destination']
            elif which=='restore':value=self.preferences['restore']
            elif which=='history':
                index=params.get('index')
                if type(index) is not int or not 0<=index<len(self.history):raise ValueError('Запись не найдена.')
                value=self.history[index]['path']
            else:raise ValueError('Неизвестная папка.')
            if not value:raise ValueError('Папка ещё не выбрана.')
            value=no_links(Path(value))
            if not value.is_dir():raise ValueError('Папка недоступна.')
            return str(value)
        raise ValueError('Неизвестная команда.')
