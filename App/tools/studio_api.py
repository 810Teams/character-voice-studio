"""Desktop commands for the local library and explicit exports."""
from pathlib import Path
import json,os,io,base64,secrets,shutil,re,sys,subprocess,threading,time,traceback
import line,voicebank,drive_library,library_store,preferences,devices
from studio_paths import base,test

def atomic(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name('.studio-'+secrets.token_hex(8)+'.partial')
    try:
        line.save(tmp,obj)
        tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)

def portrait(key,large,mirror=None):
    from PIL import Image
    try:
        data=mirror.photo(key) if mirror else None
        if not data:
            data=drive_library.portrait_bytes(drive_library.portrait_files(line.character_dir(key)))
        if data:
            if large:return voicebank.audio_url(data,'image/jpeg')
            with Image.open(io.BytesIO(data),formats=['JPEG']) as im:
                buf=io.BytesIO()
                im.resize((86,86),Image.Resampling.LANCZOS).save(buf,format='JPEG',quality=91)
                return voicebank.audio_url(buf.getvalue(),'image/jpeg')
    except (ValueError,KeyError,OSError):pass
    return ''

def file_data(path):
    types={'.mp3':'audio/mpeg','.m4a':'audio/mp4','.aac':'audio/aac','.flac':'audio/flac',
           '.oga':'audio/ogg','.ogg':'audio/ogg','.opus':'audio/ogg','.webm':'audio/webm'}
    if path.suffix.lower()=='.wav' and path.stat().st_size>180*48000:
        return voicebank.long_preview(path.read_bytes())
    return voicebank.audio_url(path.read_bytes(),types.get(path.suffix.lower(),'audio/wav'))

def unavailable_ref(d):
    """Keep access to exported takes when a user reference has been removed."""
    o=d['options']
    if o.get('engine')!='Base':return False
    raw=o.get('voice')
    if not raw:return False
    try:info=line.clone_info(raw)
    except (ValueError,KeyError,OSError):return True
    if 'ref_text' in o and not line.reference_text_matches(o,info):return True
    return any(row.get('reference')!=info['wav'] or
               row.get('settings',{}).get('ref',raw)!=raw or
               not line.reference_text_matches(row.get('settings',{}),info)
               for row in d.get('tracks',[]))

def read_document(p):
    if p.suffix.casefold()!='.cuvoice' or p.stat().st_size>line.MAX_RECIPE or p.is_symlink() or p.is_junction():
        raise ValueError('Open a Voice Studio draft or Take.cuvoice.')
    d=line.read(p)
    if not isinstance(d,dict) or d.get('schema')!=2 or not isinstance(d.get('options'),dict):
        raise ValueError('This file is not a Studio draft or take.')
    opts=d['options']
    if d.get('kind')=='draft':
        required={'lines','who','voice','engine','seed','style','lang','caption','title','translation'}
        if not required<=opts.keys() or set(opts)-required-{'variants','method','pronunciation','device','ref_text'} or any(
            type(v) not in (str,int) or '\0' in str(v) for v in opts.values()):
            raise ValueError('Incomplete draft settings.')
        if opts['engine']=='Base':
            if unavailable_ref(d):
                return dict(options=opts,notice='This sample is unavailable. Restore it or choose a new voice.')
            if opts['voice']:line.clone_info(opts['voice'])
        elif opts['engine']=='CustomVoice':
            if opts['who'] not in line.speakers:raise ValueError('Missing Qwen preset.')
        elif opts['engine']!='VoiceDesign':raise ValueError('Unknown voice type.')
        return dict(options=opts)
    job=d.get('job')
    if unavailable_ref(d) and job and (line.target(job)/'Take.cuvoice').resolve()==p.resolve() and line.rec(job)==d:
        return dict(options=opts,take=take(job))
    args=line.recipe(p)
    try:
        if job and (line.target(job)/'Take.cuvoice').resolve()==p.resolve() and line.rec(job)==d:
            return dict(options=args,take=take(job))
    except (ValueError,KeyError,OSError):pass
    return dict(options=args,notice='Settings recovered. The original take folder is missing.')

def take(job):
    data=line.rec(job)
    src,s,rows=line.job_details(job)
    if data['options']!=s['options'] or len(data['tracks'])!=len(rows):raise ValueError('The job and its saved take differ.')
    items=[]
    try:reviews=line.read(src/'review.json')
    except (OSError,ValueError):reviews=[]
    live=set(line.active_indices(data,line.target(job)))
    if not live:raise ValueError('This recording is unavailable. Check Trash.')
    for i,t in enumerate(data['tracks']):
        if i not in live:continue
        a=t['settings']
        r=reviews[i] if len(reviews)>i and reviews[i] and reviews[i]['expected']==a['text'] else None
        level=src/(line.ascii_id(t['key'])+'.levels.json')
        items.append(dict(index=i,title=t['title'],seed=t['seed'],seconds=t['seconds'],spoken=a['text'],review=r,
                          bars=line.read(level)['bars'] if level.is_file() else [],translation=s['subtitles'][i]))
    return dict(job=job,options=line.replay_options(data),display=s['display'],tracks=items,total=len(rows),missingVoice=unavailable_ref(data))

def draft_payload(options):
    obj=dict(schema=2,kind='draft',options=options)
    if len(json.dumps(obj,ensure_ascii=False).encode('utf8'))>1_950_000:raise ValueError('Please split this very long draft.')
    return obj

def idx(v):
    if type(v)!=int or v<0 or v>=24:raise ValueError('Select a valid recording.')
    return v

class Studio:
    def __init__(self,notify):
        self.notify=notify
        self.gpus=devices.discover()
        self.devices=devices.choices(self.gpus)
        self.mirror=drive_library.Mirror()
        self.scan_lock=threading.RLock()
        self.media=library_store.MediaActions(self)
        self.source=None
        self.running=False
        self.docs={}
        self.thumbs={}
        self.statefile=base/'studio-settings.json'
        try:self.state=line.read(self.statefile)
        except (OSError,ValueError):self.state={}
        self.recovery=base/'writing.json'
        try:self.memo=line.read(self.recovery)
        except (OSError,ValueError):self.memo={}
        self.batch=None
        self.cancel_import=threading.Event()
        self.suggestion=None
        self.transfer=None
        self.export_plan=None
        self.export_choices={}
        self.folder_plan=None
        self.saved_folder=None
        for p in (line.drafts,line.clones,line.output,line.runtime):
            line.scope(p,base)
            p.mkdir(exist_ok=True,parents=True)

    def library(self,refresh=True):
        clones,bad=voicebank.listed()
        removed,media_issues=library_store.listing()
        docs=[];paths={}
        files=[*line.output.glob('*/Take.cuvoice'),*line.drafts.glob('**/*.cuvoice')]
        for p in sorted(files,key=lambda f:f.stat().st_mtime,reverse=True):
            try:
                limit=line.MAX_RECIPE if p.name=='Take.cuvoice' else 2*1024**2
                if p.resolve()!=p or p.stat().st_size>limit:continue
                d=line.read(p);o=d['options']
                clips=[]
                if d.get('job'):
                    for i in line.active_indices(d,p.parent):
                        t=d['tracks'][i]
                        idx=0 if o.get('variants',1)>1 else i
                        clips.append(dict(index=i,title=t['title'],seed=t['seed'],seconds=t['seconds'],
                                          text=o['lines'].splitlines()[idx],key=t['key']))
                    if not clips:
                        bad.append(p.parent.name)
                        continue
                uid=drive_library.digest(str(p).encode('utf8'))[:24]
                paths[uid]=p
                created=line.dt.datetime.fromtimestamp(p.stat().st_mtime)
                if d.get('job') and re.fullmatch(library_store.JOB,d['job']):
                    created=line.dt.datetime.strptime(d['job'][5:20],'%Y%m%d-%H%M%S')
                docs.append(dict(id=uid,kind='draft' if d.get('kind')=='draft' else 'take',
                    name=o.get('title') or o['lines'][:40] or p.stem,
                    who=o['who'],voice=o['voice'],display=d.get('job',''),lang=o['lang'],engine=o['engine'],
                    date=created.strftime('%d %b %Y   %H:%M'),
                    text=o['lines'][:130],count=len(clips),clips=clips,total=len(d.get('tracks',[])),
                    variants=o.get('variants',1),job=d.get('job','')))
                if d.get('tracks'):docs[-1]['missingVoice']=unavailable_ref(d)
            except (KeyError,IndexError,AttributeError,TypeError,ValueError,OSError):bad.append(p.name)
        if refresh:self.docs=paths
        return dict(clones=clones,docs=docs,mediaTrash=removed,issues=bad+media_issues)

    def settings(self):
        return dict(characterRoots=list(map(str,self.mirror.roots)),excludedFolders=list(map(str,self.mirror.excluded)),
                    firstRun=not line.config,invalid=bool(line.config.get('invalid')),
                    devices=self.devices,cpuBuild=devices.cpu_build(),
                    assets=str(line.clones),works=str(line.works))

    def change_locations(self,values,skip):
        if self.running:raise ValueError('Wait for the current job to finish.')
        roots,excluded=preferences.validate(values,skip,line.config)
        with self.scan_lock:
            candidate=drive_library.Mirror(roots=roots,excluded=excluded,activate=False)
            candidate._scan(False,required=set(roots)-set(self.mirror.roots))
            data=dict(schema=2,characterRoots=list(map(str,roots)),excludedFolders=list(map(str,excluded)))
            preferences.save(data)
            line.config=data
            line.roots,line.excluded=roots,excluded
            line.drive=roots[0] if roots else None
            self.mirror=candidate
            candidate.activate()
            self.export_plan=None
            self.export_choices.clear()
            self.folder_plan=None
            self.media=library_store.MediaActions(self)
            self.thumbs.clear()
            return dict(settings=self.settings(),drive=candidate.listing())

    def edit_sample(self,q):
        if self.running:raise ValueError('Wait for the current job to finish.')
        key=q['key']
        info=line.clone_info(key)
        expected=q.get('expected')
        if expected is not None and expected!={k:info.get(k,'') for k in ('name','who','voiceText','wav')}:
            return dict(self.library(),conflict=True)
        name=' '.join(q['name'].split())
        who=q.get('who','')
        if not name or len(name)>64 or '\0' in name:raise ValueError('Name the sample in 64 characters or less.')
        if who and who!=info.get('who') and who not in self.mirror.folders:raise ValueError('Choose a character from the current folder.')
        if name!=info['name'] and any(c['key']!=key and line.norm(c['name'])==line.norm(name) for c in voicebank.listed()[0]):
            raise ValueError('That sample name is taken. Use another name.')
        updated=dict(info,name=name,who=who)
        text=q.get('voiceText',info['voiceText'])
        if not isinstance(text,str):raise ValueError('Enter the words in the sample as plain text.')
        if text!=info['voiceText']:
            updated['voiceText']=voicebank.reference_text('full',text,manual=True) if text.strip() else ''
            if info['voiceText'] and updated['voiceText']!=info['voiceText']:
                # Takes already contain the words. Only keep fingerprints to validate them on replay.
                history=info.get('priorTextHashes',[])
                if not isinstance(history,list):raise ValueError('This sample has invalid transcript history.')
                prior=line.transcript_id(info['voiceText'])
                if prior not in history:updated['priorTextHashes']=[*history,prior]
        if line.clone_info(key)!=info:return dict(self.library(),conflict=True)
        if updated!=info:atomic(line.scope(line.clones/(key+'.json'),line.clones,False),updated)
        # Reviewing one transcript should not scan and serialize every asset and recording.
        if q.get('single') is True:return dict(sample=updated)
        return self.library()

    def begin_background(self,op):
        self.running=True
        # Register the worker before the next message can stop it, even during thread startup.
        if op=='suggestTranscript':self.suggestion=voicebank.ClipTranscriber()

    def suggest_transcript(self,q):
        """Preview the saved WAV in the editor. Only editClone can commit the result."""
        if self.suggestion is None:self.suggestion=voicebank.ClipTranscriber()
        task=self.suggestion
        try:
            if task.cancelled:return dict(cancelled=True)
            key=q.get('key')
            info=line.clone_info(key)
            if info['wav']!=q.get('wav'):raise ValueError('The audio changed. Reopen this sample.')
            data=voicebank.sample_audio(key,info['wav'])
            return task.run(data,q.get('language','Japanese'))
        finally:
            self.suggestion=None

    def stop_suggestion(self):
        task=self.suggestion
        if task:task.cancel()

    def transcribe_samples(self,q):
        """Fill missing transcripts on exact, already-saved samples. Audio never changes."""
        self.cancel_import.clear()
        items=q.get('samples')
        if not isinstance(items,list) or not items:raise ValueError('Select one or more audio-only samples.')
        selected={}
        for item in items:
            if (not isinstance(item,dict) or not isinstance(item.get('key'),str) or
                    not re.fullmatch(r'clone-[0-9a-f]{16}',item['key']) or
                    not isinstance(item.get('wav'),str) or not re.fullmatch(r'[0-9a-f]{64}',item['wav'])):
                raise ValueError('The selection changed. Select the samples again.')
            selected[item['key']]=item['wav']
        worker=voicebank.BatchTranscriber(q.get('language','Japanese'))
        updated=[];existing=[];failures=[];issue=''
        try:
            for i,(key,expected) in enumerate(selected.items(),1):
                if self.cancel_import.is_set():break
                try:
                    info=line.clone_info(key)
                    if info['wav']!=expected:raise ValueError('The audio changed. Select this sample again.')
                    if info['voiceText'].strip():
                        existing.append(key)
                        continue
                    self.notify(dict(progress=f"Transcribing {i} of {len(selected)} · {info['name']}"))
                    text=worker.transcribe(voicebank.sample_audio(key,expected))
                    # Re-read after recognition to keep any new name, pairing or hand-entered words.
                    latest=line.clone_info(key)
                    if latest['wav']!=expected:raise ValueError('The saved audio changed.')
                    if latest['voiceText'].strip():
                        existing.append(key)
                        continue
                    target=line.scope(line.clones/(key+'.json'),line.clones,False)
                    atomic(target,dict(latest,voiceText=text))
                    updated.append(key)
                except RuntimeError as exc:
                    issue=str(exc)[:240]
                    break
                except (FileNotFoundError,KeyError,TypeError):
                    failures.append([key,'This sample is missing or no longer available.'])
                except (OSError,ValueError) as exc:
                    failures.append([key,str(exc)[:240]])
        finally:
            worker.close()
        return dict(updated=updated,existing=existing,failures=failures,issue=issue,
                    remaining=len(selected)-len(updated)-len(existing)-len(failures))

    def bootstrap(self):
        return dict(settings=self.settings(),speakers=list(line.speakers),languages=line.languages,
                    state=self.state,memo=self.memo,drive=self.mirror.listing(),testing=bool(test),
                    cpuTest=bool(test and (not self.gpus or '--cpu' in sys.argv)),**self.library())

    def source_file(self,q):
        kind=q['kind']
        if kind=='take':return line.track_file(q['job'],idx(q['i']),'wav')
        if kind=='drive':return self.mirror.location(q['id'])
        if kind=='clone':
            key=line.clone_info(q['voice'])['key']
            return line.clones/(key+'.wav')
        raise ValueError('Select an audio source.')

    def worker(self,job,task):
        src,s,rows=line.job_details(job)
        python,script=(line.local_python,'line.py') if task=='render' else (line.review_python,'listenback.py')
        cmd=[str(python),'-s','-B','-X','utf8','-u',str(Path(__file__).with_name(script)),job]
        log=src/(task+'.log')
        with log.open('w',encoding='utf8') as handle:
            proc=subprocess.Popen(cmd,cwd=line.root,env=line.environment(),stdin=subprocess.DEVNULL,
                    stdout=handle,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            last=''
            while proc.poll() is None:
                msg=log.read_text(encoding='utf8',errors='replace')[-20000:]
                count=len(re.findall(r'^(?:Rendering |Review )',msg,re.M))
                if count:
                    state=('Recording' if task=='render' else 'Checking speech')+' '+str(count)+' of '+str(len(rows))
                    if task=='render' and len(re.findall(r'^OK ',msg,re.M))>=len(rows):state='Mastering audio and adding captions'
                    if state!=last:self.notify(dict(progress=state));last=state
                time.sleep(.35)
        if proc.returncode:
            msg=log.read_text(encoding='utf8',errors='replace').casefold()
            if test:print(msg[-3000:],flush=True)
            if s['options'].get('device')=='cpu' and ('cpu memory reserve' in msg or 'out of memory' in msg):
                raise ValueError('Stopped to protect free system memory. Wait for more available RAM and try again.')
            if 'out of memory' in msg or 'less than 6 gb' in msg:
                raise ValueError('The selected GPU needs at least 6 GiB free. Try another device or a shorter script.')
            if 'nvidia gpu unavailable' in msg or 'selected gpu is unavailable' in msg:
                raise ValueError('The selected GPU is unavailable. Choose CPU or restart Studio to check the device list.')
            raise ValueError('Could not finish. Your script is safe. See App\\Works\\Jobs\\'+job+'\\'+log.name)
        return take(job)

    def export_folders(self,who,voice,picked=None):
        """Offer only immediate groups and a folder explicitly picked in Windows."""
        default_id=line.export_identity(voice) if voice.exists() else []
        choices={}
        options=[dict(key='',kind='default',path=str(voice),name=voice.name)]
        selected=''
        def add(folder,identity,kind):
            nonlocal selected
            key=secrets.token_hex(12)
            choices[key]=(who,voice,default_id,folder,identity,kind)
            options.append(dict(key=key,kind=kind,path=str(folder),name=folder.name or str(folder)))
            if folder==picked:selected=key
        if default_id:
            for folder,identity in drive_library.collection_folders(voice):
                add(folder,identity,'group')
        if picked is not None and picked!=voice and not selected:
            identity=line.export_identity(picked)
            if picked.is_relative_to(voice.parent):kind='unlisted'
            elif any(picked.is_relative_to(root) for root in line.roots):kind='other'
            else:kind='external'
            add(picked,identity,kind)
        self.export_choices=choices
        self.export_plan=None
        return dict(options=options,selected=selected,start=str(voice if default_id else voice.parent))

    def export_recordings(self,op,q,path):
        who=q.get('who')
        root=self.mirror.root_for(who)
        if test and not root.is_relative_to(base):raise ValueError('Test exports stay local.')
        if root not in line.roots:raise ValueError('Refresh the character folders.')
        voice=line.voice_dir(who,base=root)
        owner=self.mirror.folders[who]
        if not owner['identity'] or owner['identity']!=line.folder_identity(voice.parent):
            raise ValueError('The character folder changed. Refresh Exports.')
        if op=='exportFolders':return self.export_folders(who,voice)
        if op=='pickExportFolder':
            # Only the desktop host can supply a picker result, never a path in q.
            if test and not path:
                path=base/'Independent copies'
                path.mkdir(exist_ok=True)
            return self.export_folders(who,voice,Path(path)) if path else None

        job=q['job']
        key=q.get('choice','')
        voice_id=line.export_identity(voice) if voice.exists() else []
        dest,identity,kind=voice,voice_id,'default'
        changed='The destination changed. Confirm the folder again.'
        if not isinstance(key,str):raise ValueError(changed)
        if key:
            choice=self.export_choices.get(key)
            if not choice or choice[:3]!=(who,voice,voice_id):raise ValueError(changed)
            dest,identity,kind=choice[3:]
            if line.export_identity(dest)!=identity:raise ValueError(changed)
        plan=(job,who,q['indices'],key,owner['identity'],voice,voice_id,dest,identity,kind)
        if op=='destination':
            self.export_plan=plan
            return str(dest)
        prior,self.export_plan=self.export_plan,None
        if str(dest)!=q.get('confirmed') or prior!=plan:raise ValueError(changed)
        if kind in ('other','external') and q.get('outsideConfirmed') is not True:
            raise ValueError('Confirm the export outside this character’s folder first.')
        self.export_choices.clear()
        added,dupes=line.publish(job,q['indices'],base=root,titles=self.state.get('titles'),who=who,
                                 confirmed_folder=(dest,identity))
        if key:self.saved_folder=dest
        return dict(added=[p.name for p in added],skipped=len(dupes))

    def save_mp3(self,q,path,batch):
        job=q['job']
        info=line.rec(job)
        numbers=q.get('indices') if batch else [idx(q['i'])]
        if not isinstance(numbers,list) or not 1<=len(numbers)<=24:
            raise ValueError('Select one or more recordings.')
        active=set(line.active_indices(info,line.target(job)))
        if any(idx(i) not in active for i in numbers) or len(set(numbers))!=len(numbers):
            raise ValueError('The recordings changed. Reopen this take and try again.')
        # Validate every source before writing anything, including takes with removed readings.
        sources=[(i,line.track_file(job,i)) for i in numbers]
        if test and not path:
            output=base/'MP3 exports'
            output.mkdir(exist_ok=True)
            path=output if batch else output/(secrets.token_hex(8)+'.mp3')
        dest=Path(path)
        folder=dest if batch else dest.parent
        if not folder.is_absolute() or not folder.is_dir() or folder.resolve()!=folder:
            raise ValueError('Choose an available folder on this computer.')
        if test and not folder.is_relative_to(base):raise ValueError('Test exports stay local.')
        if preferences.contains(folder,line.roots):
            raise ValueError('Choose a folder outside the character locations. To save in a character’s voice folder, choose Export to character.')
        if not batch:
            if dest.suffix.casefold()!='.mp3' or ':' in dest.name or dest.is_reserved():
                raise ValueError('Choose a valid MP3 filename.')
            if dest.exists() or dest.is_symlink():
                raise ValueError('This file already exists. Choose a new name to keep both files.')
        saved=[]
        titles=self.state.get('titles',{})
        for i,source in sources:
            if batch:
                title=titles.get(f'track/{job}/{i}') or info['tracks'][i]['title']
                stem=f'{i+1:02} - '+line.clean_title(title)
                dest=folder/(stem+'.mp3')
                counter=2
                while dest.exists() or dest.is_symlink():
                    dest=folder/(stem+f' ({counter}).mp3')
                    counter+=1
            temp=folder/('.studio-'+secrets.token_hex(8)+'.partial')
            try:
                with source.open('rb') as src,temp.open('xb') as out:shutil.copyfileobj(src,out)
                if line.sha(temp)!=info['tracks'][i]['mp3']:raise OSError('Copy failed verification.')
                # Windows rename refuses to replace a file created while we were copying.
                temp.rename(dest)
                saved.append(dest.name)
            except OSError as exc:
                raise ValueError(f'Saved {len(saved)} of {len(sources)} MP3 files. Check the filename, folder permissions and free space.') from exc
            finally:temp.unlink(missing_ok=True)
        self.saved_folder=folder
        if not test:
            try:
                cache=base/'.cache'
                cache.mkdir(exist_ok=True)
                (cache/'mp3-folder.txt').write_text(str(folder),encoding='utf8')
            except OSError:pass
        return dict(files=saved,folder=folder.name or str(folder))

    def dispatch(self,op,q,path=''):
        if op=='init':return self.bootstrap()
        if op=='library':return self.library()
        if op in ('exportWork','inspectWork','importWork','dropWork'):
            import work_transfer
            if test and op in ('exportWork','inspectWork') and not path:
                path=base/('rendered.zip' if q.get('rendered') else 'diagnostic.zip')
            return work_transfer.dispatch(self,op,q,path)
        if op in ('folderPlan','folderConfirm'):
            if self.running:raise ValueError('Wait for the current job to finish.')
            import export_folders
            return export_folders.dispatch(self,op,q)
        if op in ('mediaPlan','mediaConfirm'):
            if self.running:raise ValueError('Wait for the current job to finish.')
            if op=='mediaPlan':return self.media.prepare(q)
            return self.media.confirm(q['token'])
        if op=='editClone':
            if self.running:raise ValueError('Wait for the current job to finish.')
            return self.edit_sample(q)
        if op=='suggestTranscript':return self.suggest_transcript(q)
        if op=='stopSuggestion':
            self.stop_suggestion()
            return True
        if op=='transcribeSamples':return self.transcribe_samples(q)
        if op=='pickRoot':return path or None
        if op=='settings':return self.change_locations(q.get('characterRoots'),q.get('excludedFolders',[]))
        if op=='scanDrive':
            with self.scan_lock:
                before=self.mirror.folders
                self.mirror.scan(force=q.get('force') is True)
                if before is not self.mirror.folders:self.thumbs.clear()
                return self.mirror.listing()
        if op=='photo':
            key=(q['who'],bool(q.get('large')))
            if key not in self.thumbs:self.thumbs[key]=portrait(*key,self.mirror)
            return self.thumbs[key]
        if op=='state':
            self.state={k:v for k,v in q.items() if k in ('last','titles','lastSample','lastMode','device')}
            atomic(self.statefile,self.state);return True
        if op=='play':
            if q['kind']=='deleted':
                data,ext=library_store.preview(q['id'],q.get('i',0))
                mime={'.mp3':'audio/mpeg','.aac':'audio/aac','.m4a':'audio/mp4','.flac':'audio/flac',
                      '.ogg':'audio/ogg','.oga':'audio/ogg','.opus':'audio/ogg','.webm':'audio/webm'}
                if ext=='.wav' and len(data)>180*48000:return voicebank.long_preview(data)
                return voicebank.audio_url(data,mime.get(ext,'audio/wav'))
            return file_data(self.source_file(q))
        if op=='generate':
            args=line.settings_for(**q)
            if not self.gpus and 'device' not in args:args['device']='cpu'
            if args.get('device')=='cpu':
                import psutil
                if psutil.virtual_memory().available<7*1024**3:raise ValueError('CPU recording needs at least 7 GiB of available system memory. Try again after other work finishes.')
            else:
                gpu=devices.selected(args.get('device','cuda'),self.gpus)
                args['device']=devices.gpu_key(gpu['uuid'])
                free=devices.free_gpu_mb(gpu)
                if free is not None and free<6144:
                    raise ValueError('GPU %d (%s) has %.1f GiB free. Recording needs at least 6 GiB. Choose another device or wait for other work to finish. Your draft is safe.'%(gpu['index'],gpu['name'],free/1024))
            job=line.request(**args,testing=bool(test))
            return self.worker(job,'render')
        if op=='review':return self.worker(q['job'],'speech')
        if op=='saveFile':
            p=Path(path)
            if p.suffix.lower()!='.cuvoice' or p.stem.casefold()=='take' or p.is_symlink() or p.is_junction() or preferences.contains(p,line.roots):
                raise ValueError('Choose a draft filename outside the character locations. Take.cuvoice is reserved for finished recordings.')
            if p.exists() and line.read(p).get('kind')!='draft':raise ValueError('Please use another name. The existing file is unchanged.')
            atomic(p,draft_payload(q))
            return p.name
        if op=='workspace':
            if not isinstance(q,dict) or len(json.dumps(q,ensure_ascii=False))>8000000:
                raise ValueError('Please save long drafts separately.')
            if self.memo!=q:atomic(self.recovery,q);self.memo=q
            return True
        if op=='openFile':return read_document(Path(path))
        if op=='load':return read_document(self.docs[q['id']])
        if op=='inspectTake':return take(q['job'])
        if op in ('export','exportBatch'):
            return self.save_mp3(q,path,op=='exportBatch')
        if op=='folder':
            if test:raise ValueError('External folders are disabled in tests.')
            if q.get('job'):dest=line.target(q['job'])
            elif q.get('exportId'):dest=self.mirror.location(q['exportId']).parent
            elif q.get('who') and q.get('subfolder'):
                import export_folders
                with self.scan_lock,self.mirror.lock:
                    dest=export_folders.open_folder(self,q)
            elif q.get('who'):
                dest=line.voice_dir(q['who'],base=self.mirror.root_for(q['who']))
                if not dest.is_dir():dest=dest.parent
            elif q.get('place')=='samples':dest=line.clones
            elif q.get('place')=='works':dest=line.works
            elif q.get('place')=='drafts':dest=line.drafts
            elif q.get('place')=='saved':
                dest=self.saved_folder
                if not dest or dest.resolve()!=dest:raise ValueError('The saved folder is unavailable.')
            elif q.get('place')=='root':
                index=q.get('index',0)
                if type(index)!=int or not 0<=index<len(self.mirror.roots):raise ValueError('Choose a character location in Settings.')
                dest=self.mirror.roots[index]
                if not drive_library.safe_dir(dest):raise ValueError('Reconnect the character location and try again.')
            else:dest=line.output
            if not dest.is_dir():raise ValueError('This folder is no longer available.')
            # The foreground desktop host opens this validated path and acknowledges the click.
            return str(dest)
        if op in ('exportFolders','pickExportFolder','publish','destination'):
            with self.scan_lock,self.mirror.lock:
                return self.export_recordings(op,q,path)
        if op=='cancelImport':
            self.cancel_import.set()
            return True
        if op=='dropBatch':
            if self.batch and self.batch.token==q.get('token'):
                self.batch.close()
                self.batch=None
            return True
        if op in ('combine','partAudio'):
            token=q.get('token')
            batch=None
            if token is not None:
                if not self.batch or token!=self.batch.token:raise ValueError('Choose the files again.')
                batch=self.batch
            if op=='partAudio':
                if self.running:raise ValueError('Wait for this job to finish.')
                return voicebank.long_preview(voicebank.load_part(q['item'],batch)[0])
            sample=voicebank.combine(q.get('parts'),q.get('pause',180),batch)
            data=dict(sample.info(),kind=sample.kind,text=sample.words,suggested=sample.suggested,
                      combined=sample.count,skipped=sample.skipped)
            self.source=sample
            # Keep the prepared originals until save/discard so the mix can be adjusted.
            return data
        if op=='importBatch':
            if not self.batch or self.batch.token!=q.get('token'):raise ValueError('Choose the files again.')
            batch,self.batch=self.batch,None
            try:
                return batch.save(q.get('trim') is True,self.notify,self.cancel_import,
                                  q.get('mode','vector'),q.get('language','Japanese'))
            finally:batch.close()
        if op in ('import','fromClip','offset','testImport'):
            previous=self.source
            if op=='import' and isinstance(path,list):
                if not 2<=len(path)<=4096:raise ValueError('Select up to 4,096 files in one import.')
                self.cancel_import.clear()
                if self.batch:self.batch.close();self.batch=None
                batch=voicebank.ImportBatch()
                try:
                    report=batch.check([Path(p) for p in path],self.notify,self.cancel_import)
                    if not report:return dict(cancelled=True)
                    self.source=None
                    if batch.audio or len(batch.parts)>1:self.batch=batch
                    return report
                finally:
                    if self.batch is not batch:batch.close()
            if op=='testImport' and test:
                import library_fixture
                path=library_fixture.tone()
            elif op=='offset':path=self.source.path
            elif op=='fromClip':path=self.source_file(q)
            elif op!='import':raise ValueError('Invalid source.')
            text=''
            if op in ('import','testImport'):
                index=voicebank.SampleIndex()
                sample,_,match=voicebank.read_external(path,index)
                if match:return dict(duplicate=True,name=Path(path).name,match=match)
                sample.suggested=index.available(sample.path.stem)
            else:
                sample=voicebank.Import(path,q.get('offset',0))
                sample.external=False
            if op=='offset':
                sample.kind=previous.kind
                sample.external=previous.external
            elif op=='fromClip' and q['kind']=='take':
                settings=line.rec(q['job'])
                if settings['options']['engine'] in ('VoiceDesign','CustomVoice'):sample.kind='designed'
                text=settings['tracks'][q['i']]['settings']['text']
            elif op=='fromClip' and q['kind']=='drive':
                text=self.mirror.clips[q['id']][1]['script'].get('text','')
            elif op=='fromClip' and q['kind']=='clone':
                ref=line.clone_info(q['voice'])
                sample.kind=ref['kind']
                text=ref['voiceText']
            if self.batch:self.batch.close();self.batch=None
            self.source=sample
            return dict(sample.info(),kind=sample.kind,text=text,suggested=sample.suggested)
        if op=='dropSource':
            if self.batch and getattr(self.source,'count',0):self.batch.close();self.batch=None
            self.source=None
            return True
        if op in ('analyze','transcribe','clone'):
            if self.source is None:raise ValueError('Import a voice sample first.')
            if op=='analyze':return voicebank.analyze(self.source.clip(q))
            if op=='transcribe':return self.source.transcribe(q)
            result=self.source.store(q)
            if self.batch and getattr(self.source,'count',0):self.batch.close();self.batch=None
            self.source=None
            return result
        if op=='testBatch' and test:
            import library_fixture
            paths=[str(library_fixture.tone())]*3
            if q.get('recording'):
                clip=str(line.track_file(q['recording'],0,'wav'))
                paths=[paths[0],clip,clip]
            elif q.get('mixed'):
                paths=[paths[0],str(library_fixture.tone(378)),str(library_fixture.tone(378))]
            return self.dispatch('import',{},paths)
        if op=='testRecordings' and test:
            import library_fixture
            job=library_fixture.fake_take('Base',1,'もう、起きてる？',who='demo',voice=q['key'],title='Wake up')
            library_fixture.fake_take('Base',1,'紅茶、いれたよ。',who='demo',voice=q['key'],title='Tea break')
            return take(library_fixture.fake_take(tagged=True))
        if op=='testMirror' and test:
            import library_fixture
            root=library_fixture.test_mirror(q.get('empty',False))
            paths=[str(root)] if q.get('empty') else [str(root),str(root/'(More)')]
            return self.change_locations(paths,[])
        if op=='testLibrary' and test:
            atomic(line.drafts/'sample.cuvoice',draft_payload(q))
            return self.library()
        raise ValueError('Unavailable command.')

