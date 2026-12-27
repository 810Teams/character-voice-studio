"""Private Qwen3-TTS driver. Data, subprocesses and model caches stay inside this installation."""
from pathlib import Path
import datetime as dt, hashlib, json, os, re, secrets, shutil, subprocess, sys, unicodedata
from mp3_notes import embed_export
from studio_paths import base, runtime, clones, test, resources, works
from studio_paths import base as session_root
import preferences,devices
from reference_audio import MAX_TEXT, MAX_RECIPE, MAX_WAV, focus_for

root=Path(__file__).resolve().parents[1]
home=root.parent
os.chdir(root)
output=works/'Recordings'
drafts=works/'Drafts'
logs=base/'logs'
local_python=home/'.venv/Scripts/python.exe'
review_python=home/'.qa/Scripts/python.exe'
config=preferences.config()
roots,excluded=preferences.paths(config)
drive=roots[0] if roots else None
languages=['Japanese','English','Chinese','Korean','French','Spanish','German','Italian','Portuguese','Russian','Auto']
audio_types={'.mp3','.m4a','.wav','.ogg','.oga','.opus','.flac','.webm','.aac'}

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,obj):
    with p.open('x',encoding='utf-8') as f:
        json.dump(obj,f,indent=1,ensure_ascii=False)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ascii_id(v):
    if not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',v):
        raise ValueError('Invalid local voice name.')
    return v
def revision(engine):
    return read(root/'models'/('Qwen3-TTS-12Hz-1.7B-'+engine+'.revision.json'))['revision']
def scope(p,base,allow_missing=True):
    base=Path(base)
    if not base.is_absolute() or not base.is_dir() or base.resolve()!=base or base.is_junction() or base.is_symlink():
        raise ValueError('The expected folder is not available. Check the location and try again.')
    if p.is_symlink() or p.is_junction() or p.resolve()!=p or not p.is_relative_to(base) or p==base:
        raise ValueError('The target must be a regular folder in this library.')
    if not allow_missing and not p.exists():raise FileNotFoundError('This file or folder could not be found.')
    return p
def clean_title(title,fallback='New line'):
    t=re.sub(r'[\x00-\x1f<>:"/\\|?*]',' ',str(title)).strip(' .')
    return ' '.join(t.split())[:60].strip(' .') or fallback
def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',str(s)).casefold().split())
def path_key(value):
    # Windows filename casing keeps distinct spellings such as Straße and Strasse apart.
    return os.path.normcase(value)
def reserved_folder(p):
    return path_key(p) in {path_key(x) for x in (*roots,*excluded)}
def valid_folder(name):
    """Immediate folders starting with a Unicode letter or number are characters."""
    if (not isinstance(name,str) or not name or not name[0].isalnum()
            or re.search(r'[\x00-\x1f\ud800-\udfff<>:"/\\|?*]',name) or name.endswith((' ','.'))):
        raise ValueError('Use a folder name starting with a letter or number.')
    m=re.fullmatch(r'(.+?)\s+\(([^()]+)\)',name)
    if m and m[2].strip():return m[1].strip(),m[2].strip()
    return name,''

speakers=read(root/'models/Qwen3-TTS-12Hz-1.7B-CustomVoice/config.json')['talker_config']['spk_id']
# Optional local aliases, pronunciation notes and caption matches are private data.
cast=read(resources/'characters.json') if (resources/'characters.json').is_file() and not test else []
scripts=read(resources/'captions.json') if (resources/'captions.json').is_file() and not test else {}
if test:
    cast=[dict(id=1,key='demo',name='Demo',folder='Demo (デモ)',dir='Demo (デモ)')]
layout={x['id']:x for x in cast}
discovered={}
mirror_names={}

def character(who):
    match=[c for c in cast if c['key']==who]
    if not match and isinstance(who,str) and who in discovered:return discovered[who]
    if len(match)!=1:raise ValueError('Select a character in the voice list.')
    return match[0]
def folder_identity(folder):
    st=folder.stat()
    return [st.st_dev,st.st_ino,st.st_birthtime_ns] if st.st_ino and hasattr(st,'st_birthtime_ns') else []
def clone_info(key):
    if not isinstance(key,str) or not re.fullmatch('clone-[a-f0-9]{16}', key):
        raise ValueError('Choose a saved sample.')
    data=read(scope(clones/(key+'.json'),clones,False))
    path=scope(clones/(key+'.wav'),clones,False)
    if (data['key']!=key or data['bank']!='clones' or path.stat().st_size>MAX_WAV or data['wav']!=sha(path) or
        not isinstance(data['voiceText'],str) or not 0<=len(data['voiceText'])<=MAX_TEXT):
        raise ValueError('The saved voice reference has changed. Check the saved sample.')
    return data
def normalize(lines):
    if not isinstance(lines,str):raise ValueError('Write some dialogue first.')
    text=[s.strip() for s in lines.splitlines() if s.strip()]
    if not text:raise ValueError('Write a line of dialogue first.')
    if len(text)>24:raise ValueError('Use up to 24 lines at a time.')
    if max(map(len,text))>220:raise ValueError('Split long dialogue into lines of 220 characters or less.')
    if any(not any(ch.isalnum() for ch in s) or '\0' in s for s in text):raise ValueError('Every line needs a spoken word.')
    return text
def get_job(job):
    if not isinstance(job,str) or not re.fullmatch(r'take-\d{8}-\d{6}-[a-f0-9]{8}',job):
        raise ValueError('Invalid take number.')
    return scope(runtime/job,runtime,False)
def target(job):
    settings=read(get_job(job)/'settings.json')
    label=ascii_id(settings['label'])
    dest=logs/'launcher-tests' if settings.get('testing') and not test else output
    return dest/(job[5:]+' - '+label)
def language_parts(text,seed):
    """Explicit pronunciation tags let one cloned line change languages."""
    if not re.match(r'^\[[a-zA-Z]+\]',text):return []
    pattern=r'\[([a-zA-Z]+)\]([^\[\]]*)'
    choices={name.lower():name for name in languages if name!='Auto'}
    parts=[];end=0
    for i,m in enumerate(re.finditer(pattern,text)):
        name,words=m[1].lower(),m[2].strip()
        if (m.start()!=end or name not in choices or
                not any(x.isalnum() for x in words) or i>=5):
            raise ValueError('Use two to five language names with words after each, like [Japanese]またね。[English]See you!')
        end=m.end()
        parts.append(dict(lang=choices[name],text=words,seed=(seed+i)%2147483648))
    if len(parts)<2 or end!=len(text):
        raise ValueError('For one language, choose Language. For a change, use [Japanese]またね。[English]See you!')
    return parts

def settings_for(engine,who,voice,lang,style,lines,seed=42,title='',translation='',caption='',
                 pronunciation='',variants=1,method='auto',device='cuda',ref_text=None):
    spoken=normalize(lines)
    if lang not in languages:raise ValueError('Select a language.')
    if not re.fullmatch(r'[0-9]{1,10}',str(seed)) or not 0<=int(seed)<2**31:
        raise ValueError('Seed must be a number between 0 and 2147483647.')
    if not all(isinstance(s,str) for s in [title,translation,caption,style]):raise ValueError('Expected plain text.')
    subtitles=[s.strip() for s in translation.splitlines() if s.strip()]
    if subtitles and len(subtitles)!=len(spoken):raise ValueError('Match each spoken line with one translation. Use a single dash to leave a translation blank.')
    if any(len(t)>1000 for t in subtitles) or len(caption)>260:raise ValueError('Use a shorter translation or scene note.')
    if len(style)>550:raise ValueError('Use a shorter voice description (550 characters or less).')
    if len(title)>70 or any(ch in title for ch in ('\0','\n','\r')):raise ValueError('Shorten the scene title to 70 characters or less.')
    if not isinstance(pronunciation,str):raise ValueError('Expected pronunciation text.')
    override=normalize(pronunciation) if pronunciation.strip() else []
    if override and len(override)!=len(spoken):raise ValueError('Match the number of lines in the pronunciation box to your dialogue.')
    if type(variants)!=int or variants not in (1,2,3) or (variants!=1 and len(spoken)!=1):
        raise ValueError('Use one line for alternate readings or select one reading for a batch.')
    if method not in ('auto','full','vector'):raise ValueError('Choose a cloning method.')
    if not devices.valid(device):raise ValueError('Choose a recording device.')
    if engine=='Base':
        if not isinstance(voice,str) or not isinstance(who,str):raise ValueError('Choose a voice.')
        if who:character(who)
        for text in override:language_parts(text,int(seed))
        ref=clone_info(voice)
        if ref_text is not None and (not ref_text or not reference_text_matches(dict(ref_text=ref_text),ref)):
            raise ValueError('The saved transcript does not belong to this sample. Select the sample again.')
        if not (ref_text or ref['voiceText']) and method=='full':raise ValueError('Full cloning needs a transcript. Choose Audio only.')
        style=''
    elif engine=='VoiceDesign':
        who=voice=''
        if not style.strip():raise ValueError('Describe the new voice first.')
    elif engine=='CustomVoice':
        if who not in speakers:raise ValueError('Choose a Qwen preset.')
        voice=''
    else:raise ValueError('Choose a generation mode.')
    args=dict(engine=engine,who=who,voice=voice,lang=lang,style=style.strip(),lines='\n'.join(spoken),
              seed=int(seed),title=title.strip(),translation='\n'.join(subtitles),caption=caption.strip())
    if override:args['pronunciation']='\n'.join(override)
    if variants!=1:args['variants']=variants
    if method!='auto' and engine=='Base':args['method']=method
    if ref_text and engine=='Base' and method!='vector':args['ref_text']=ref_text
    if device!='cuda':args['device']=device
    return args
def request(engine,who,voice,lang,style,lines,testing=False,seed=42,title='',translation='',caption='',
            pronunciation='',variants=1,method='auto',device='cuda',ref_text=None):
    args=settings_for(engine,who,voice,lang,style,lines,seed,title,translation,caption,pronunciation,variants,method,device,ref_text)
    kw={}
    if engine=='Base':
        c=character(who) if who else None
        ref=clone_info(voice)
        words=args.get('ref_text',ref['voiceText'])
        vector=method=='vector' or (method=='auto' and not words)
        if not vector and not words:raise ValueError('This voice needs Audio only mode.')
        kw.update(ref=voice,bank=ref['bank'],ref_text=words,ref_sha256=ref['wav'],short_tail=True,
                  steady=True,full=True,vector=vector)
        if not vector and (clones/(voice+'.wav')).stat().st_size>60*24000*2:
            focus=focus_for(clones/(voice+'.wav'),words)
            if focus:kw['focus']=focus
        label=(ascii_id(c['key'])+'-' if c else '')+voice
        display=mirror_names.get(who,{}).get('name',c['name']) if c else ref['name']
    elif engine=='CustomVoice':
        label=ascii_id(who);display=who.replace('_',' ').title()
        kw.update(speaker=who,style=args['style'])
    else:
        label=display='New-design';kw.update(style=args['style'])
    stamp=dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(4)
    job='take-'+stamp
    dest=runtime/job
    dest.mkdir(exist_ok=False,parents=True)
    scripts=args['lines'].splitlines()*variants
    subs=args['translation'].splitlines()*variants or ['']*len(scripts)
    override=args.get('pronunciation','').splitlines()*variants
    jobs=[];titles=[]
    # Reuse the pronunciation chosen for an exact original Japanese line. Subtitles keep normal writing.
    readings={}
    if engine=='Base' and c and lang=='Japanese':
        readings=c.get('readings',{})
    for n,text in enumerate(scripts):
        titles.append(clean_title((args['title']+(' '+str(n+1) if len(scripts)>1 else '')) if args['title'] else text[:30]))
        spoken=override[n] if override else readings.get(text,text)
        jobs.append(dict(id=f'{n+1:02}-{label}',text=spoken,seed=(args['seed']+n)%2147483648,
                         lang=lang,limit=min(1100,max(220,7*len(spoken)+64)),**kw))
        if engine=='Base' and override:
            parts=language_parts(spoken,jobs[-1]['seed'])
            if parts:
                jobs[-1].update(parts=parts,text=''.join(part['text'] for part in parts))
    save(dest/'lines.json',jobs)
    save(dest/'settings.json',dict(schema=2,engine=engine,testing=bool(testing),label=label,display=display,
            titles=titles,subtitles=['' if s=='-' else s for s in subs],options=args,revision=revision(engine)))
    return job
def job_details(job):
    src=get_job(job)
    return src,read(src/'settings.json'),read(src/'lines.json')
def environment():
    env=os.environ.copy()
    for k in ('PYTHONHOME','PYTHONPATH','VIRTUAL_ENV'):env.pop(k,None)
    env.update(PYTHONNOUSERSITE='1',PYTHONUTF8='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
               HF_HUB_DISABLE_TELEMETRY='1',TORCH_HOME=str(root/'.cache/torch'),HF_HOME=str(root/'.cache/huggingface'),
               PATH=str(root/'bin')+os.pathsep+str(local_python.parent)+os.pathsep+env.get('PATH',''))
    if (root/'Python/installed.flag').is_file():
        env['PATH']=str(root/'Engine/bin')+os.pathsep+env['PATH']
    for key,folder in [('CUDA_CACHE_PATH','cuda'),('TORCHINDUCTOR_CACHE_DIR','torch-inductor'),('NUMBA_CACHE_DIR','numba')]:
        env[key]=str(root/'.cache'/folder)
    return env
def ffmpeg():
    # Windows resolves the executable before passing the worker's PATH.
    binary=shutil.which('ffmpeg',path=environment()['PATH'])
    if not binary:raise RuntimeError('Put FFmpeg in App/bin or add it to PATH.')
    return binary

def run(job):
    src,s,rows=job_details(job)
    dst=target(job)
    if dst.exists():raise FileExistsError(dst)
    if s['revision']!=revision(s['engine']):raise RuntimeError('The selected model revision has changed.')
    ffmpeg()
    command=[str(local_python),'-s','-B','-X','utf8','-u',str(Path(__file__).with_name('render.py')),str(src/'lines.json'),'--engine',s['engine'],'--folder',job]
    env=environment()
    devices.bind_worker(s['options'].get('device','cuda'),env,command)
    streams={}
    if sys.stdout is not None and hasattr(sys.stdout,'fileno'):
        try:
            sys.stdout.fileno()
            streams=dict(stdout=sys.stdout,stderr=subprocess.STDOUT)
        except (OSError,ValueError):pass
    subprocess.run(command,check=True,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),**streams)
    from master import prepare
    dst.mkdir(parents=True,exist_ok=False)
    entries=[];dialogue=[]
    for i,row in enumerate(rows):
        key=ascii_id(row['id']);level=prepare(key,src,dst)
        (dst/(key+'.json')).replace(src/(key+'.levels.json'))
        title=s['titles'][i]
        eng=s['subtitles'][i]
        display=s['options']['lines'].splitlines()[0 if s['options'].get('variants',1)>1 else i]
        # An unpaired reference name may contain the original filename or private project notes.
        artist=s['display'] if s['engine']=='Base' and s['options']['who'] else ''
        digest=embed_export(dst/(key+'.mp3'),who=artist,title=title,text=display,translation=eng,
                            level=level,lang=row['lang'],caption=s['options']['caption'])
        dialogue.append(title+'\n'+display+('\n'+eng if eng else ''))
        entries.append(dict(key=key,mp3=digest,wav=level['checksum'],seconds=level['seconds'],seed=row['seed'],
                            title=title,reference=row.get('ref_sha256',''),settings=row))
    save(dst/'Take.cuvoice',dict(schema=2,job=job,options=s['options'],revision=s['revision'],tracks=entries))
    (dst/'Dialogue.txt').write_text('\n\n'.join(dialogue)+'\n',encoding='utf-8-sig')
    print('Rendered',len(entries),'clips in',dst.name,flush=True)

def transcript_id(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def reference_text_matches(settings,info):
    """Use a take's original words only if they belong to this exact local sample."""
    words=settings.get('ref_text',info['voiceText'])
    if not isinstance(words,str) or len(words)>MAX_TEXT or '\0' in words:return False
    if words==info['voiceText'] or (settings.get('vector') is True and words==''):return True
    prior=info.get('priorTextHashes',[])
    return bool(words) and isinstance(prior,list) and transcript_id(words) in prior

def replay_options(data):
    """Pin the mode or words that Qwen actually used, leaving the saved take untouched."""
    options=data['options']
    tracks=data.get('tracks',[])
    if options.get('engine')!='Base' or not tracks:return options
    settings=tracks[0].get('settings',{})
    if settings.get('vector') is True:
        options=dict(options,method='vector')
        options.pop('ref_text',None)
    elif settings.get('ref_text'):
        options=dict(options,ref_text=settings['ref_text'])
    return options

def recipe(path):
    """Validate and reopen a saved take with the exact voice reference and model version."""
    path=Path(path)
    if path.stat().st_size>MAX_RECIPE:raise ValueError('Choose a small Voice Studio draft or saved take.')
    data=read(path)
    if not isinstance(data,dict) or data.get('schema')!=2 or not isinstance(data.get('options'),dict):
        raise ValueError('This is not a Voice Studio draft.')
    options=replay_options(data)
    if options.get('engine')=='Base' and options.get('who') and options['who'] not in mirror_names:
        options=dict(options,who='')
    try:args=settings_for(**options)
    except (TypeError,KeyError):raise ValueError('The take has invalid or missing fields.') from None
    if args['engine']=='Base':
        info=clone_info(args['voice'])
        for row in data.get('tracks',[]):
            settings=row.get('settings',{})
            if row.get('reference')!=info['wav'] or settings.get('ref',info['key'])!=info['key']:
                raise ValueError('The cast reference is different from the saved take.')
            if not reference_text_matches(settings,info):
                raise ValueError('The reference transcript differs from the saved take.')
    if data.get('revision') and data['revision']!=revision(args['engine']):
        raise ValueError('This recording used a different Qwen model revision.')
    return args

def rec(job):
    p=target(job)/'Take.cuvoice'
    r=read(p)
    if r['job']!=job or r['schema']!=2:raise ValueError('The recording and its recipe do not match.')
    return r
def active_indices(data,directory):
    """Use the original recording numbers in filenames, recipes, exports and reviews."""
    return [i for i,t in enumerate(data['tracks']) if
            any((directory/(ascii_id(t['key'])+'.'+ext)).is_file() for ext in ('mp3','wav'))]

def track_file(job,n,ext='mp3'):
    if ext not in ('wav','mp3'):raise ValueError('Unsupported audio type.')
    t=rec(job)['tracks'][n];p=target(job)/(ascii_id(t['key'])+'.'+ext)
    if sha(scope(p,target(job),False))!=t[ext]:raise ValueError('This local recording was changed. Review it before sharing.')
    return p
def valid_character_dir(p,base=None):
    base=Path(base) if base else Path(p).parent
    if base not in roots:raise ValueError('Choose a connected character location in Settings.')
    p=scope(Path(p),base,False)
    if p.parent!=base or reserved_folder(p) or not p.is_dir():
        raise ValueError('Choose a character directly inside a configured location.')
    valid_folder(p.name)
    return p

def character_dir(who,base=None):
    binding=mirror_names.get(who)
    if not binding and roots and not mirror_names:
        # Support the command-line workflow as well as the desktop's resident index.
        from drive_library import Mirror
        catalog=Mirror()
        catalog.scan()
        binding=mirror_names.get(who)
    if not binding or (base is not None and Path(base)!=binding['base']):
        raise ValueError('This character location is unavailable. Refresh the character folders.')
    p=valid_character_dir(binding['base']/binding['folder'],binding['base'])
    if not binding['identity'] or folder_identity(p)!=binding['identity']:
        raise ValueError('The character folder changed. Refresh and confirm the destination.')
    return p

def voice_dir(who,create=False,base=None):
    parent=character_dir(who,base)
    match=[p for p in parent.iterdir() if norm(p.name)=='voice']
    if len(match)>1:raise ValueError('There are several voice folders. Keep just one inside the character folder.')
    p=scope(match[0] if match else parent/'Voice',parent)
    if create and not p.exists():p.mkdir(exist_ok=True)
    if p.exists() and not p.is_dir():raise ValueError('The name Voice is already used by a file.')
    return p

def export_identity(folder):
    """A custom destination must be an existing physical folder from the picker."""
    if (not folder.is_absolute() or '..' in folder.parts or str(folder).startswith(('\\\\?\\','\\\\.\\'))
            or (folder.is_relative_to(home) if not test else not folder.is_relative_to(session_root))
            or folder.is_symlink() or folder.is_junction() or not folder.is_dir() or folder.resolve()!=folder):
        raise ValueError('Choose an available folder outside the Studio installation. Links are not supported.')
    identity=folder_identity(folder)
    if not identity:raise ValueError('Studio could not verify the selected folder. Choose another folder.')
    return identity

def publish(job,indices,base=None,titles=None,who=None,*,confirmed_folder=None):
    """Without a one-time confirmed destination, always export to the character's Voice folder."""
    src,s,rows=job_details(job)
    opts=s['options']
    if rec(job)['options']!=opts:raise ValueError('This recording has changed.')
    if who is None:who=opts.get('who') if opts['engine']=='Base' else ''
    if not who:raise ValueError('Choose a character for this export.')
    if test and (base is None or not Path(base).is_relative_to(session_root)):
        raise ValueError('Test files stay local.')
    if not test and s.get('testing'):raise ValueError('Test files stay local.')
    if not indices or not all(type(n) is int and 0<=n<len(rows) for n in indices):
        raise ValueError('Select one or more recordings.')
    sources=[(track_file(job,n),(titles or {}).get('track/'+job+'/'+str(n)) or s['titles'][n]) for n in dict.fromkeys(indices)]
    voice=voice_dir(who,create=confirmed_folder is None,base=base)
    if confirmed_folder is None:
        dest=voice
        identity=export_identity(dest)
    else:
        dest,identity=confirmed_folder
        if not identity:
            if dest!=voice:raise ValueError('The selected folder is no longer available.')
            dest.mkdir()  # Only a missing default Voice directory may be created here.
            identity=export_identity(dest)
    def recheck():
        if voice_dir(who,base=base)!=voice or export_identity(dest)!=identity:
            raise ValueError('The export folder changed. Choose it again.')
    recheck()
    existing=[p for p in dest.iterdir() if p.suffix.casefold() in audio_types
              and not p.is_symlink() and p.is_file() and p.resolve()==p]
    # Default exports also check organized copies. An explicit folder is its own
    # destination, so the same recording can be placed in more than one group.
    from drive_library import collection_files,MAX_AUDIO
    collections=[p for p,_ in collection_files(dest)] if dest==voice else []
    numbers=[int(m[1]) for p in existing if (m:=re.match(r'^(\d{1,6})(?:\s+[-–]|\.)',p.name))]
    next_num=max(numbers+[0])+1
    added=[];dupes=[]
    for src_file,title in sources:
        fingerprint=sha(src_file)
        size=src_file.stat().st_size
        identical=next((p for p in existing if p.stat().st_size==size and sha(p)==fingerprint),None)
        if identical is None and collections:
            import mp3_notes
            if size<=MAX_AUDIO and mp3_notes.read_script(src_file.read_bytes()):
                identical=next((p for p in collections if p.stat().st_size==size and sha(p)==fingerprint),None)
        if identical:
            dupes.append(identical);continue
        recheck()
        final=scope(dest/(f'{next_num:02} - '+clean_title(title)+'.mp3'),dest)
        if final.exists():raise FileExistsError('A recording with that name already exists. Try again.')
        # Stage outside the scanned audio types. Windows rename never replaces a target.
        tmp=scope(dest/('.studio-'+secrets.token_hex(8)+'.partial'),dest)
        with tmp.open('xb') as f:
            try:
                with src_file.open('rb') as st:shutil.copyfileobj(st,f)
            except Exception:
                f.close();tmp.unlink(missing_ok=True);raise
        try:
            if sha(tmp)!=fingerprint:raise IOError('The exported copy did not verify.')
            recheck()
            if final.exists():raise FileExistsError('That name was just taken. Try again.')
            tmp.rename(final)
        finally:
            tmp.unlink(missing_ok=True)
        added.append(final);existing.append(final);next_num+=1
    return added,dupes

if __name__=='__main__':
    run(sys.argv[1])
