"""Private, versioned Studio backups. The ZIP is data, never a tree to extract."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import wave
import zipfile

import drive_library
import devices
import library_store as store
import line
import preferences
from studio_paths import base, test
import voicebank

FORMAT='voice-studio-work'
VERSION=1
from reference_audio import MAX_WAV,MAX_SECONDS,MAX_TEXT,MAX_RECIPE
MIB=1024**2
LIMIT=64*1024**3
BAD='This is not a complete Voice Studio work archive, or its contents have changed.'
CHANGED='The library changed during preview. Choose the ZIP again to refresh.'
HASH=r'[0-9a-f]{64}'
SAMPLE=r'clone-[0-9a-f]{16}'
COMMON=store.COMMON-{'job/render.log','job/speech.log'}


def check(ok,message=BAD):
    if not ok:raise ValueError(message)


def counts():
    return dict(samples=0,recordings=0,drafts=0)


def regular(path):
    return path.is_file() and drive_library.plain(path) and path.resolve()==path


def safe_path(path,writing=False):
    p=Path(path)
    check(p.is_absolute() and p.suffix.casefold()=='.zip' and drive_library.safe_dir(p.parent)
          and drive_library.plain(p) and p.resolve()==p and '..' not in p.parts,
          'Choose a ZIP file in a regular folder.')
    store.safe_name(p.name)
    if test:
        check(p.parent==base,'Keep diagnostic transfers in the test folder.')
    elif writing:
        check(not p.is_relative_to(line.root) and not preferences.contains(p,line.roots),
              'Save your ZIP outside App and your character locations.')
    if writing:check(not p.exists(),'Choose a new ZIP filename. Your existing backup has not been changed.')
    else:check(regular(p),'Choose an existing work archive.')
    return p


def items(svc):
    """Include only active library items, never arbitrary files from a project tree."""
    samples,bad=voicebank.listed()
    check(not bad,'Check the sample reported in Settings before exporting your work. '+', '.join(bad[:3]))
    for sample in samples:
        meta,files=store.sample_view(svc,dict(key=sample['key']))
        yield dict(kind='sample',key=meta['key']),files,meta['who']
    for p in sorted(line.output.glob('*/Take.cuvoice')):
        check(regular(p) and p.stat().st_size<=(MAX_RECIPE if p.name=='Take.cuvoice' else 2*MIB))
        job=line.read(p)['job']
        meta,files=store.recording_view(svc,dict(job=job))
        check(files['mix/Take.cuvoice']==p)
        files={k:v for k,v in files.items() if k in COMMON or k not in store.COMMON}
        titles=svc.state.get('titles',{})
        keys=['set/'+job]+['track/'+job+'/'+str(i) for i in meta['indices']]
        saved={k:titles[k] for k in keys if titles.get(k)}
        yield dict(kind='take',job=job,indices=meta['indices'],titles=saved),files,meta['who']
    for p in sorted(line.drafts.rglob('*.cuvoice')):
        parts=list(p.relative_to(line.drafts).parts)
        check(store.safe_draft(parts)==p and regular(p) and p.stat().st_size<=(MAX_RECIPE if p.name=='Take.cuvoice' else 2*MIB))
        d=line.read(p)
        check(d['kind']=='draft' and d['schema']==2)
        o=d['options']
        yield dict(kind='draft',parts=parts),{'draft':p},o['who'] if o['engine']=='Base' else ''
    for key,o in sorted(svc.memo.items()):
        check(key==store.session_key(o))
        data=store.encode(dict(kind='draft',schema=2,options=o))
        yield dict(kind='working',key=key),{'draft':data},o['who'] if o['engine']=='Base' else ''


def notify(svc,verb,n,total):
    if n==1 or n==total or n%10==0:svc.notify(dict(progress=f'{verb} {n} of {total}'))


def pack(z,archive_name,data):
    h=hashlib.sha256()
    size=0
    with z.open(archive_name,'w') as dst:
        if isinstance(data,bytes):
            dst.write(data)
            h.update(data)
            size=len(data)
        else:
            check(regular(data))
            before=data.stat()
            with data.open('rb') as src:
                while chunk:=src.read(MIB):
                    h.update(chunk)
                    size+=len(chunk)
                    dst.write(chunk)
            check(before.st_size==size and before.st_mtime_ns==data.stat().st_mtime_ns,CHANGED)
    check(0<size<=(256*MIB if archive_name.endswith(('.wav','.mp3','/wav')) else MAX_RECIPE if archive_name.endswith(('Take.cuvoice','lines.json')) else 2*MIB),
          'A library file is empty or too large for a Studio backup.')
    return dict(size=size,sha=h.hexdigest())


def export_work(svc,path):
    p=safe_path(path,True)
    report=counts()
    records=[]
    batch=list(items(svc))
    check(batch,'There are no local samples, recordings or drafts to export yet.')
    check(len(batch)<=50000,'A backup supports up to 50,000 items.')
    total=0
    tmp=p.with_name('.studio-'+secrets.token_hex(12)+'.partial')
    try:
        with tmp.open('xb') as stream:
            with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_STORED,allowZip64=True) as z:
                for i,(meta,files,who) in enumerate(batch):
                    notify(svc,'Packing',i+1,len(batch))
                    kind=meta['kind']
                    if kind=='sample':report['samples']+=1
                    elif kind=='take':report['recordings']+=len(meta['indices'])
                    else:report['drafts']+=1
                    meta['folder']=svc.mirror.folders.get(who,{}).get('folder','')
                    meta['files']={}
                    for name,data in files.items():
                        info=pack(z,f'items/{i}/{name}',data)
                        total+=info['size']
                        check(total<=LIMIT and len(z.filelist)<100000,'This library exceeds the size of one Studio archive.')
                        meta['files'][name]=info
                    records.append(meta)
                index=store.encode(dict(format=FORMAT,version=VERSION,items=records))
                check(len(index)<=16*MIB,'This library exceeds the size of one Studio archive.')
                z.writestr('manifest.json',index)
            stream.flush()
            os.fsync(stream.fileno())
        svc.notify(dict(progress='Verifying your backup'))
        with zipfile.ZipFile(tmp) as z:check(z.testzip() is None,'The exported ZIP failed its integrity check.')
        # Windows rename fails if a destination appeared while the archive was being written.
        check(not p.exists(),CHANGED)
        tmp.rename(p)
    finally:
        tmp.unlink(missing_ok=True)
    return dict(path=str(p),counts=report)


def read_index(z,folder):
    entries=z.infolist()
    check(2<=len(entries)<=100000 and len({f.filename.casefold() for f in entries})==len(entries))
    for f in entries:
        check(not f.is_dir() and f.orig_filename==f.filename and not f.flag_bits&1
              and f.compress_type==zipfile.ZIP_STORED and f.compress_size==f.file_size
              and (f.external_attr>>16)&0o170000 in (0,0o100000))
    check(z.getinfo('manifest.json').file_size<=16*MIB)
    index=json.loads(z.read('manifest.json'))
    check(index['format']==FORMAT and index['version']==VERSION)
    batch=index['items']
    check(isinstance(batch,list) and 0<len(batch)<=50000)
    total=0
    count=1
    for i,m in enumerate(batch):
        check(isinstance(m['files'],dict) and 1<=len(m['files'])<=128)
        if m['folder']:line.valid_folder(m['folder'])
        for slot,info in m['files'].items():
            check(re.fullmatch(r'(?:json|wav|draft|(?:mix|job)/[A-Za-z0-9_.-]{1,105})',slot))
            expected=info['size']
            check(type(expected)==int and 0<expected<=(256*MIB if slot=='wav' or slot.endswith(('.wav','.mp3')) else MAX_RECIPE if slot in ('mix/Take.cuvoice','job/lines.json') else 2*MIB))
            check(re.fullmatch(HASH,info['sha']) and z.getinfo(f'items/{i}/{slot}').file_size==expected)
            total+=expected
            count+=1
    check(len(entries)==count and total<=LIMIT)
    check(total+32*MIB<shutil.disk_usage(folder).free,'Free up space on the Studio drive before previewing this backup.')
    return batch


def read_files(z,folder,i,manifest):
    """Only generated numeric filenames are written to the private staging directory."""
    files={}
    for n,(slot,expected) in enumerate(manifest.items()):
        p=folder/f'{i}-{n}'
        with z.open(f'items/{i}/{slot}') as src,p.open('xb') as dst:
            shutil.copyfileobj(src,dst,MIB)
        check(p.stat().st_size==expected['size'] and line.sha(p)==expected['sha'])
        files[slot]=p
    return files


def read_json(p):
    check(p.stat().st_size<=MAX_RECIPE)
    data=line.read(p)
    store.encode(data)  # Reject invalid Unicode and non-finite numbers.
    return data


def bars(value):
    check(isinstance(value,list) and 0<len(value)<=720 and all(type(b)==int and 0<=b<=100 for b in value))


def check_sample(meta,files):
    check(set(files)=={'wav','json'} and files['wav'].stat().st_size<=MAX_WAV)
    a=read_json(files['json'])
    check(a['key']==meta['key'] and re.fullmatch(SAMPLE,a['key']) and a['bank']=='clones'
          and a['kind'] in ('cloned','designed') and a['wav']==meta['files']['wav']['sha'])
    check(all(isinstance(a[k],str) and '\0' not in a[k] for k in ('name','voiceText','who','created')))
    check(0<len(a['name'].strip())<=64 and len(a['voiceText'])<=MAX_TEXT and 2.99<=a['seconds']<=MAX_SECONDS)
    if a['who']:line.ascii_id(a['who'])
    bars(a['bars'])
    if a.get('sourceSha256'):check(re.fullmatch(HASH,a['sourceSha256']))
    check(isinstance(a.get('priorTextHashes',[]),list) and all(re.fullmatch(HASH,v) for v in a.get('priorTextHashes',[])))
    with wave.open(str(files['wav']),'rb') as audio:
        n=audio.getnframes()
        check(audio.getframerate()==24000 and audio.getnchannels()==1 and audio.getsampwidth()==2
              and abs(n/24000-a['seconds'])<.002 and len(audio.readframes(n))==n*2)
    return a


def options(o,finished=False):
    required={'lines','who','voice','engine','seed','style','lang','caption','title','translation'}
    check(isinstance(o,dict) and required<=o.keys() and not set(o)-required-{'variants','method','pronunciation','device','ref_text'})
    check(all(isinstance(v,str) and '\0' not in v for k,v in o.items() if k not in ('seed','variants')))
    check(o['engine'] in ('Base','CustomVoice','VoiceDesign') and o['lang'] in line.languages)
    check(type(o['seed']) in (int,str) and type(o.get('variants',1))==int and o.get('variants',1) in (1,2,3))
    check(o.get('method','auto') in ('auto','vector','full') and devices.valid(o.get('device','cuda')))
    if o['engine']=='Base':
        if finished or o['voice']:check(re.fullmatch(SAMPLE,o['voice']))
        if o['who']:line.ascii_id(o['who'])
    if o['engine']=='CustomVoice':check(o['who'] in line.speakers)
    if finished:
        check(type(o['seed'])==int and 0<=o['seed']<2**31)
        line.normalize(o['lines'])


def check_take(meta,files):
    job=store.valid_id(meta['job'],store.JOB)
    check(store.ESSENTIAL<=files.keys())
    take=read_json(files['mix/Take.cuvoice'])
    settings=read_json(files['job/settings.json'])
    rows=read_json(files['job/lines.json'])
    o=take['options']
    options(o,True)
    label=line.ascii_id(settings['label'])
    live=meta['indices']
    check(take['schema']==settings['schema']==2 and take['job']==job and take['revision']==settings['revision']
          and settings['options']==o and settings['engine']==o['engine'] and isinstance(settings['display'],str))
    check(not settings.get('testing') or test,'Diagnostic recordings cannot be imported into a personal library.')
    check(isinstance(rows,list) and len(take['tracks'])==len(rows)==len(settings['subtitles'])==len(settings['titles'])
          ==len(o['lines'].splitlines())*o.get('variants',1) and 1<=len(rows)<=24)
    check(isinstance(live,list) and live and all(type(i)==int and 0<=i<len(rows) for i in live)
          and sorted(set(live))==live)
    allowed=set(COMMON)
    keys={'set/'+job}
    for i,t in enumerate(take['tracks']):
        row=rows[i]
        slots=store.recording_slots(label,i)
        check(row==t['settings'] and row['id']==t['key'] and slots[0]=='mix/'+t['key']+'.mp3')
        check(row['lang']==o['lang'] and isinstance(row['text'],str) and isinstance(t['title'],str)
              and isinstance(settings['subtitles'][i],str) and type(t['seed'])==int and t['seed']==row['seed']
              and type(t['seconds']) in (int,float) and 0<t['seconds']<3600)
        if o['engine']=='Base':
            check(row['ref']==o['voice'] and row['bank']=='clones' and re.fullmatch(HASH,t['reference'])
                  and row['ref_sha256']==t['reference'] and isinstance(row.get('ref_text',''),str))
        if i not in live:continue
        keys.add(f'track/{job}/{i}')
        allowed.update(slots)
        for slot,ext in zip(slots,('mp3','wav')):
            check(meta['files'][slot]['sha']==t[ext])
        if slots[-1] in files:bars(read_json(files[slots[-1]])['bars'])
        if slots[2] in files:check(read_json(files[slots[2]])['input']==row)
    check(set(files)<=allowed and set(meta['titles'])<=keys and
          all(isinstance(t,str) and 0<len(t)<=120 for t in meta['titles'].values()))
    if 'job/review.json' in files:
        reviews=read_json(files['job/review.json'])
        check(isinstance(reviews,list) and len(reviews)<=len(rows))
        for r in reviews:
            if r is not None:
                check(type(r['match'])==int and 0<=r['match']<=100 and
                      isinstance(r['heard'],str) and isinstance(r['expected'],str))
    return take,settings,rows


class Preview:
    """A short-lived, validated snapshot. Confirm never reopens a user-selected ZIP."""
    def __init__(self,svc,path):
        self.svc=svc
        self.name=path.name
        self.token=secrets.token_hex(16)
        self.counts=counts()
        self.conflicts=[]
        self.skipped=0
        self.unmatched=set()
        self.working=0
        self.titles={}
        self.files={}
        self.used=set()
        self.refs={}
        self.existing=voicebank.SampleIndex()
        self.existing_jobs={d.name.split(' - ',1)[0] for d in line.output.iterdir()}
        self.character_map={k:row['folder'] for k,row in svc.mirror.folders.items()}
        self.temp=tempfile.TemporaryDirectory(prefix='transfer-',dir=store.folder(base/'.cache',base,True))
        try:
            with zipfile.ZipFile(path) as z:
                folder=Path(self.temp.name)
                batch=read_index(z,folder)
                order=sorted(range(len(batch)),key=lambda i:batch[i]['kind']!='sample')
                for n,i in enumerate(order):
                    notify(svc,'Checking',n+1,len(order))
                    m=batch[i]
                    files=read_files(z,folder,i,m['files'])
                    kind=m['kind']
                    if kind=='sample':self.sample(m,files)
                    elif kind=='take':self.take(m,files)
                    elif kind in ('draft','working'):self.draft(m,files['draft'])
                    else:raise ValueError(BAD)
        except BaseException:
            self.close()
            raise

    def close(self):
        self.temp.cleanup()

    def report(self):
        return dict(name=self.name,counts=self.counts,skipped=self.skipped,conflicts=self.conflicts,
                    unmatched=len(self.unmatched),working=self.working)

    def pairing(self,who,name):
        if not who:return ''
        target=line.path_key(name)
        if who in self.character_map and (not name or line.path_key(self.character_map[who])==target):
            return who
        matches=[key for key,folder in self.character_map.items() if line.path_key(folder)==target]
        if len(matches)==1:return matches[0]
        self.unmatched.add(who)
        return ''

    def replace_options(self,o,folder):
        if o['engine']!='Base':return False
        old=o.copy()
        o['who']=self.pairing(o['who'],folder)
        o['voice']=self.refs.get(o['voice'],o['voice'])
        return old!=o

    def skip(self,title,conflict=False,count=1):
        self.skipped+=count
        if conflict and len(self.conflicts)<80:self.conflicts.append(title)

    def add(self,dest,source):
        line.scope(dest,base)
        check(dest not in self.files and not dest.exists(),CHANGED)
        self.files[dest]=(source,line.sha(source))

    def sample(self,m,files):
        a=check_sample(m,files)
        key=a['key']
        check(key not in self.used)
        self.used.add(key)
        paths=store.sample_paths(key)
        if any(p.exists() for p in paths.values()):
            try:
                old=line.clone_info(key)
                conflict=any(a.get(k)!=old.get(k) for k in ('name','wav','kind','voiceText'))
                if m['folder'] and self.character_map.get(old.get('who'))!=m['folder']:conflict=True
            except (ValueError,OSError,KeyError):conflict=True
            return self.skip(a['name'],conflict)
        for match in self.existing.audio.get(a['wav'],[]):
            try:other=line.clone_info(match)
            except (ValueError,KeyError,OSError):continue
            if other['wav']==a['wav']:
                self.refs[key]=match
                return self.skip(a['name'],a['voiceText']!=other['voiceText'])
        updated=dict(a,who=self.pairing(a['who'],m['folder']),name=self.existing.available(a['name']))
        self.existing.names.add(line.norm(updated['name']))
        if updated!=a:files['json'].write_bytes(store.encode(updated))
        self.add(paths['wav'],files['wav'])
        self.add(paths['json'],files['json'])
        self.counts['samples']+=1

    def take(self,m,files):
        take,s,rows=check_take(m,files)
        job=m['job']
        check(job not in self.used)
        self.used.add(job)
        mix=line.output/(job[5:]+' - '+s['label'])
        src=line.runtime/job
        live=m['indices']
        if src.exists() or mix.exists() or job[5:] in self.existing_jobs:
            different=True
            try:
                old=line.rec(job)
                different=any(old['tracks'][i][ext]!=take['tracks'][i][ext]
                              for i in live for ext in ('mp3','wav'))
                if not different:
                    for i in live:
                        for ext in ('mp3','wav'):line.track_file(job,i,ext)
                different|=any(self.svc.state.get('titles',{}).get(k)!=v for k,v in m['titles'].items())
            except (OSError,ValueError,KeyError,IndexError):pass
            return self.skip(s['display']+' · '+job,different,len(live))
        if self.replace_options(take['options'],m['folder']):
            s['options']=take['options']
            files['job/settings.json'].write_bytes(store.encode(s))
            for i,row in enumerate(rows):
                if row.get('ref')!=take['options']['voice']:
                    row['ref']=take['options']['voice']
                    take['tracks'][i]['settings']=row
                    data_name='job/'+row['id']+'.json'
                    if data_name in files:
                        data=read_json(files[data_name])
                        data['input']=row
                        files[data_name].write_bytes(store.encode(data))
            files['job/lines.json'].write_bytes(store.encode(rows))
            files['mix/Take.cuvoice'].write_bytes(store.encode(take))
        for slot in sorted(files,key=lambda k:k=='mix/Take.cuvoice'):
            side,fn=slot.split('/')
            self.add((src if side=='job' else mix)/store.safe_name(fn),files[slot])
        self.titles.update(m['titles'])
        self.counts['recordings']+=len(live)

    def draft(self,m,p):
        check(set(m['files'])=={'draft'})
        doc=read_json(p)
        check(doc['kind']=='draft' and doc['schema']==2 and set(doc)=={'kind','schema','options'})
        o=doc['options']
        options(o)
        if self.replace_options(o,m['folder']):p.write_bytes(store.encode(doc))
        if m['kind']=='working':
            key=m['key']
            check(key==store.session_key(o) and key not in self.used)
            self.used.add(key)
            if self.svc.memo.get(key)==o:return self.skip(key)
            # Working scripts become saved drafts. Never replace the writer's autosave slot.
            tag=hashlib.sha256(json.dumps(o,sort_keys=True).encode()).hexdigest()[:14]
            parts=['Imported',f'Working-{key}-{tag}.cuvoice']
        else:parts=m['parts']
        check(isinstance(parts,list) and 0<len(parts)<=40)
        for part in parts:store.safe_name(part)
        dest=line.drafts.joinpath(*parts)
        check(dest.suffix.lower()=='.cuvoice' and dest.stem.casefold()!='take')
        line.scope(dest,line.drafts)
        if dest.exists():
            try:changed=not regular(dest) or read_json(dest)!=doc
            except (OSError,ValueError):changed=True
            return self.skip(dest.name,changed)
        self.add(dest,p)
        self.counts['drafts']+=1
        if m['kind']=='working':self.working+=1

    def commit(self):
        from studio_api import atomic
        svc=self.svc
        check(self.files,'There are no new items to import.')
        check(self.character_map=={key:r['folder'] for key,r in svc.mirror.folders.items()},CHANGED)
        written=[]
        created=[]
        state=svc.state
        try:
            for i,(dest,(src,digest)) in enumerate(self.files.items()):
                notify(svc,'Adding files',i+1,len(self.files))
                line.scope(dest,base)
                parent=base
                for part in dest.parent.relative_to(base).parts:
                    parent=parent/part
                    if not parent.exists():
                        parent.mkdir()
                        created.append(parent)
                    check(drive_library.safe_dir(parent),CHANGED)
                check(regular(src) and not dest.exists() and line.sha(src)==digest,CHANGED)
                # Keep exclusive creation even if another process writes after preview.
                with src.open('rb') as inp,dest.open('xb') as out:
                    written.append(dest)
                    shutil.copyfileobj(inp,out,MIB)
                check(line.sha(dest)==digest,'The imported copy did not verify. No items were kept.')
            library=svc.library()
            if self.titles:
                line.scope(svc.statefile,base)
                check((line.read(svc.statefile) if svc.statefile.exists() else {})==state,CHANGED)
                state=dict(state,titles={**self.titles,**state.get('titles',{})})
                atomic(svc.statefile,state)
                svc.state=state
            return dict(self.report(),library=library,state=state)
        except BaseException:
            for dest in reversed(written):
                if regular(dest):dest.unlink(missing_ok=True)
            for directory in reversed(created):
                try:directory.rmdir()
                except OSError:pass
            svc.library()
            raise


def dispatch(svc,op,q,path):
    with svc.scan_lock:
        if op=='exportWork':return export_work(svc,path)
        if op=='inspectWork':
            if svc.transfer:
                svc.transfer.close()
                svc.transfer=None
            try:svc.transfer=Preview(svc,safe_path(path))
            except (zipfile.BadZipFile,KeyError,TypeError,AttributeError,IndexError,RecursionError,
                    OverflowError,EOFError,wave.Error,json.JSONDecodeError,NotImplementedError):
                raise ValueError(BAD) from None
            return dict(svc.transfer.report(),token=svc.transfer.token)
        plan=svc.transfer
        if not plan or plan.token!=q.get('token'):
            if op=='dropWork':return False
            raise ValueError('This preview has expired. Choose the ZIP again.')
        svc.transfer=None
        try:
            if op=='dropWork':return True
            return plan.commit()
        finally:plan.close()
