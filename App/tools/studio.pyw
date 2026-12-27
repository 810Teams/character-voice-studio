"""Voice Studio desktop launcher and private message bridge."""
import os,sys,subprocess,time,threading,json,traceback,shutil,secrets,tempfile
from pathlib import Path
tools=Path(__file__).resolve().parent
root=tools.parent
check='--check' in sys.argv
os.environ.pop('CU_STUDIO_CHECK',None)
if check:
    session='session-'+secrets.token_hex(8)
    work=root/'logs'/session
    work.mkdir(parents=True,exist_ok=False)
    os.environ['CU_STUDIO_CHECK']=session

def main():
    # The installer contains the private interpreter and this window. The speech
    # libraries and model files may still be missing on first launch or after a move.
    from resource_setup import prepare
    if '--check-downloads' in sys.argv:
        from check_downloads import check_window
        check_window()
        return
    if not prepare(check, manage='--manage-downloads' in sys.argv):
        return
    # The installer may have created a package directory in this very process.
    import importlib
    importlib.invalidate_caches()
    import line
    from studio_api import Studio
    cache=(work if check else root/'.cache')/'desktop'
    args=[str(tools/'desktop/VoiceStudio.exe'),str(cache)]
    if check:
        snapshots=root/'logs'/'previews'
        snapshots.mkdir(parents=True,exist_ok=True)
        args.append(str(snapshots))
        if '--render' in sys.argv:args.append('render')
    logs=root/'logs'
    logs.mkdir(exist_ok=True)
    lock=threading.Lock()
    def send(msg):
        with lock:
            if p.poll() is not None:return
            try:
                p.stdin.write((json.dumps(msg,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n').encode('utf8'))
                p.stdin.flush()
            except BrokenPipeError:
                # The window may close with a portrait or a mirror refresh in flight.
                # The main loop still verifies the host's actual exit status.
                if p.wait(timeout=2)!=0:raise
    def task(msg,background=False):
        result={'id':msg['id']}
        try:
            result['result']=service.dispatch(msg['op'],msg.get('data',{}),msg.get('selectedPath',''))
        except Exception as exc:
            if isinstance(exc,(ValueError,RuntimeError,FileNotFoundError,FileExistsError,PermissionError)):
                result['error']=str(exc)[:540]
            else:
                result['error']='This action could not finish. Check the selected file or see App\\logs\\studio-error.txt.'
                (logs/'studio-error.txt').write_text(traceback.format_exc(),encoding='utf8')
                if check:print(traceback.format_exc(),flush=True)
        finally:
            if background:service.running=False
        send(result)
    with (logs/'desktop.log').open('ab') as report:
        p=subprocess.Popen(args,cwd=tools/'desktop',env=line.environment(),creationflags=subprocess.CREATE_NO_WINDOW,
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=report)
        service=Studio(send)
        tests=None
        manage=False
        if check:
            timer=threading.Timer(800 if '--render' in sys.argv else 140,p.kill)
            timer.daemon=True;timer.start()
        for raw in p.stdout:
            m=json.loads(raw.decode('utf-8-sig'))
            if check and m['op']=='testDone':
                tests=m['data']
                print(json.dumps(tests,ensure_ascii=False),flush=True)
                send(dict(id=m['id'],result=True))
            elif m['op']=='manageDownloads':
                if check or service.running:
                    send(dict(id=m['id'],error='Finish the current task before opening downloads.'))
                else:
                    manage=True
                    send(dict(id=m['id'],result=True))
            elif m['op']=='scanDrive':
                # Scanning the mirror never blocks a take or holds the window open.
                threading.Thread(target=task,args=(m,),daemon=True).start()
            elif m['op'] in ('generate','review','transcribe','import','fromClip','offset','importBatch','combine','transcribeSamples','suggestTranscript','exportWork','inspectWork','importWork'):
                if service.running:send(dict(id=m['id'],error='Wait for the current job to finish.'))
                else:
                    service.begin_background(m['op'])
                    threading.Thread(target=task,args=(m,True)).start()
            else:task(m)
        service.stop_suggestion()
        with service.scan_lock:
            if service.transfer:service.transfer.close()
        code=p.wait()
        if check:
            timer.cancel()
            if not tests or not tests.get('ok') or code:raise RuntimeError('Desktop checks failed. Exit '+str(code))
        elif code:raise RuntimeError('The desktop window did not start.')
        elif manage:
            # A new process can switch the private engine without keeping its DLLs loaded.
            subprocess.Popen([str(root.parent/'Voice Studio.exe'),'--manage-downloads'],
                             cwd=root.parent,creationflags=subprocess.CREATE_NO_WINDOW)
try:
    main()
except Exception as exc:
    (root/'logs').mkdir(exist_ok=True)
    (root/'logs'/'studio-error.txt').write_text(traceback.format_exc(),encoding='utf8')
    if check or '--check-downloads' in sys.argv:raise
    import ctypes
    from downloads import TransferError
    message = str(exc) if isinstance(exc, TransferError) else 'Studio could not start. See App\\logs\\studio-error.txt for details.'
    ctypes.windll.user32.MessageBoxW(0, message, 'Voice Studio', 0x10)
finally:
    if check:
        # Only this invocation's randomly named private test root is disposable.
        if work.resolve()==work and work.parent==root/'logs' and work.name==session:
            for i in range(6):
                try:shutil.rmtree(work);break
                except OSError:time.sleep(.35)
