from pathlib import Path
import argparse
import json
import sys
import threading

if not getattr(sys,'frozen',False):sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.service import Service

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--profile-dir',required=True)
    args=parser.parse_args()
    for stream in (sys.stdout,sys.stdin,sys.stderr):
        if hasattr(stream,'reconfigure'):stream.reconfigure(encoding='utf-8')
    output=threading.Lock()
    def send(value):
        with output:print(json.dumps(value,ensure_ascii=False,allow_nan=False),flush=True)
    service=Service(args.profile_dir,lambda value:send({'event':'snapshot','payload':value}))
    for line in sys.stdin:
        request={}
        try:
            request=json.loads(line)
            result=service.dispatch(request['method'],request.get('params'))
            send({'id':request['id'],'result':result})
            if request['method']=='shutdown':break
        except Exception as exc:send({'id':request.get('id'),'error':str(exc)})
    service.cancel_event.set()
    if service.thread:service.thread.join()

if __name__=='__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    main()
