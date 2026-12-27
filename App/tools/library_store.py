"""User-initiated media management. Stable slots, scoped paths and verifiable local recovery copies."""
from contextlib import nullcontext
from pathlib import Path
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import shutil
import time
import zipfile

import drive_library as mirror
import line,voicebank
from studio_paths import base,test,trash as TRASH

MAX_BUNDLE=2*1024**3
ID=r'[0-9a-f]{24}'
JOB=r'take-\d{8}-\d{6}-[a-f0-9]{8}'
COMMON={'mix/Take.cuvoice','mix/Dialogue.txt','job/settings.json','job/lines.json','job/render.log',
        'job/speech.log','job/review.json'}
ESSENTIAL={'mix/Take.cuvoice','job/settings.json','job/lines.json'}
KINDS=('recording','sample','drive','draft','working')
MESSAGE='This item changed. Refresh the library and select it again.'


def require(value,why=MESSAGE):
    if not value:raise ValueError(why)


def encode(data):
    return json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf8')


def valid_id(value,pattern=ID):
    require(isinstance(value,str) and re.fullmatch(pattern,value))
    return value


def safe_name(value):
    require(mirror.component(value) and not Path(value).is_reserved() and not value.endswith((' ','.')),
            'Choose a valid Windows filename.')
    return value


def folder(directory,anchor,create=False):
    """Validate every parent before creating an optional missing subfolder."""
    require(directory.is_relative_to(anchor) and mirror.safe_dir(anchor))
    parent=anchor
    for segment in directory.relative_to(anchor).parts:
        safe_name(segment)
        parent=line.scope(parent/segment,parent)
        if not parent.exists() and create:parent.mkdir()
        require(mirror.safe_dir(parent),'The original folder is missing or has been moved.')
    return directory


def file_in(directory,filename):
    return line.scope(directory/safe_name(filename),directory)


def archive_path(ticket,create=False):
    folder(TRASH,base,create)
    return file_in(TRASH,valid_id(ticket)+'.culibrary')


def digest(p):
    if isinstance(p,bytes):return hashlib.sha256(p).hexdigest()
    require(p.is_file() and mirror.plain(p) and p.resolve()==p and p.stat().st_size<=MAX_BUNDLE)
    return line.sha(p)


def size(p):
    return len(p) if isinstance(p,bytes) else p.stat().st_size


def fingerprint(files):
    require(files and sum(size(p) for p in files.values())<=MAX_BUNDLE,'This set is too large to process. Select one recording at a time.')
    return {name:dict(size=size(p),sha=digest(p)) for name,p in files.items()}


def header(z,ticket):
    members=z.infolist()
    require(1<len(members)<180 and all(i.compress_type==zipfile.ZIP_STORED and i.compress_size==i.file_size for i in members))
    require(z.getinfo('index').file_size<=256*1024 and sum(i.file_size for i in members)<=MAX_BUNDLE+256*1024)
    data=json.loads(z.read('index'))
    require(data['id']==ticket and data['kind'] in KINDS and data.get('schema')==1)
    require(all(isinstance(data[k],str) for k in ('name','who','deleted')))
    require(len(members)==len(data['files'])+1 and set(z.namelist())=={'index',*data['files']})
    for name,info in data['files'].items():
        require(z.getinfo(name).file_size==info['size'] and re.fullmatch('[0-9a-f]{64}',info['sha']))
    require(isinstance(data['clips'],list) and len(data['clips'])<=24)
    for clip in data['clips']:
        require(clip['file'] in data['files'] and isinstance(clip['title'],str))
    return data


def verify(z,meta):
    for name,info in meta['files'].items():
        with z.open(name) as src:require(hashlib.file_digest(src,'sha256').hexdigest()==info['sha'],'Trash data has changed. No files were removed.')


def opened(path,verify_all=False):
    require(path.is_file() and path.stat().st_size<=MAX_BUNDLE+512*1024,'The recovery copy is unavailable.')
    with zipfile.ZipFile(path) as z:
        data=header(z,path.stem)
        if verify_all:verify(z,data)
        return data


def listing():
    entries=[];bad=[]
    if not TRASH.exists():return entries,bad
    folder(TRASH,base)
    for p in TRASH.glob('*.culibrary'):
        try:
            data=opened(archive_path(p.stem))
            item={k:data.get(k,'') for k in ('id','kind','name','who','deleted','job','key','filename','root','collection')}
            item['clips']=[dict(title=t['title'],seconds=t.get('seconds'),number=t.get('number'),playable=data['files'][t['file']]['size']<=line.MAX_WAV) for t in data['clips']]
            entries.append(item)
        except (OSError,ValueError,KeyError,TypeError,IndexError,RuntimeError,zipfile.BadZipFile,RecursionError,AttributeError):
            bad.append(p.name)
    return sorted(entries,key=lambda t:t['deleted'],reverse=True),bad


def preview(ticket,index):
    with zipfile.ZipFile(archive_path(ticket)) as z:
        meta=header(z,ticket)
        require(type(index)==int and 0<=index<len(meta['clips']))
        slot=meta['clips'][index]['file']
        require(meta['files'][slot]['size']<=line.MAX_WAV,'Restore this large file to play it.')
        audio=z.read(slot)
        require(digest(audio)==meta['files'][slot]['sha'])
        return audio,Path(meta.get('filename','audio.wav')).suffix.lower()


def store(meta,files):
    """Write, flush, reopen and verify everything before removing a single live file."""
    ticket=secrets.token_hex(12)
    dest=archive_path(ticket,True)
    tmp=dest.with_suffix('.partial')
    data=dict(meta,schema=1,id=ticket,deleted=dt.datetime.now().astimezone().isoformat(timespec='seconds'))
    try:
        with tmp.open('xb') as f:
            with zipfile.ZipFile(f,'w',compression=zipfile.ZIP_STORED) as z:
                z.writestr('index',encode(data))
                for name,p in files.items():
                    if isinstance(p,bytes):z.writestr(name,p)
                    else:z.write(p,name)
            f.flush();os.fsync(f.fileno())
        require(opened(tmp,True)==data)
        require(not dest.exists())
        tmp.rename(dest)
        return dest,data
    finally:tmp.unlink(missing_ok=True)


def restore_file(z,slot,info,p):
    require(not p.exists() and file_in(p.parent,p.name)==p,'That name is already in use. No file was replaced.')
    temp=file_in(p.parent,'.voice-'+secrets.token_hex(12)+'.partial')
    try:
        with z.open(slot) as src,temp.open('xb') as dst:
            shutil.copyfileobj(src,dst,1024*1024)
            dst.flush();os.fsync(dst.fileno())
        require(digest(temp)==info['sha'])
        require(not p.exists() and file_in(p.parent,p.name)==p)
        temp.rename(p)
    finally:temp.unlink(missing_ok=True)


def recording_slots(label,index):
    require(type(index)==int and 0<=index<24)
    key=f'{index+1:02}-{line.ascii_id(label)}'
    line.ascii_id(key)
    return [side+'/'+key+suffix for side,endings in (('mix',('.mp3','.wav')),('job',('.json','.wav','.levels.json'))) for suffix in endings]


def recording_dirs(job,label,create=False):
    valid_id(job,JOB)
    line.ascii_id(label)
    out=line.output/(job[5:]+' - '+label)
    return dict(mix=folder(out,base,create),job=folder(line.runtime/job,base,create))


def slot_path(dirs,name):
    side,fn=name.split('/',1)
    return file_in(dirs[side],fn)


def safe_draft(parts):
    require(isinstance(parts,list) and 0<len(parts)<=40)
    for s in parts:safe_name(s)
    require(Path(parts[-1]).suffix.lower()=='.cuvoice' and Path(parts[-1]).stem.lower()!='take')
    parent=folder(line.drafts.joinpath(*parts[:-1]),base)
    return file_in(parent,parts[-1])


def session_key(o):
    if o['engine']=='Base':return 'Record'
    require(o['engine'] in ('VoiceDesign','CustomVoice'))
    return o['engine']


def drive_target(svc,meta):
    lib=svc.mirror
    root=lib.root_for(meta['who'])
    if test:require(root and root.is_relative_to(base),'The real mirror is read-only in a diagnostic run.')
    else:require(root in line.roots)
    require(mirror.safe_dir(root),'Reconnect the character location before making changes.')
    # Older tickets stored the parent of a second location. Require the same folder identity below.
    original=Path(meta['root'])
    require(original==root or ('locationSchema' not in meta and original in line.roots and original==root.parent),
            'Add the original character location in Settings before restoring this export.')
    owner=line.character_dir(meta['who'],base=root)
    require(meta['identity'] and line.folder_identity(owner)==meta['identity'],
            'The character folder changed. Refresh Exports and confirm the right folder.')
    group=mirror.subfolder(owner,'Voice')
    require(group,'The original voice folder is unavailable. Reconnect the character location and try again.')
    require(Path(meta['filename']).suffix.lower() in line.audio_types)
    if 'collection' in meta:
        require(meta['filename'].lower().endswith('.mp3') and meta.get('collection'))
        group=mirror.collection_dir(group,meta)
    return file_in(group,meta['filename'])


def title(svc,key,default):
    return svc.state.get('titles',{}).get(key) or default


def recording_view(svc,q):
    job=valid_id(q['job'],JOB)
    data=line.rec(job)
    src,s,rows=line.job_details(job)
    dirs=recording_dirs(job,s['label'])
    require(src==dirs['job'] and line.target(job)==dirs['mix'])
    require(s['options']==data['options'] and len(data['tracks'])==len(rows) and 1<=len(rows)<=24)
    live=line.active_indices(data,dirs['mix'])
    chosen=live if q.get('i') is None else [q['i']]
    if 'indices' in q:
        chosen=q['indices']
        require(q.get('i') is None and q.get('keep') is None and isinstance(chosen,list) and
                1<=len(chosen)<=24 and all(type(i)==int and i in live for i in chosen) and len(set(chosen))==len(chosen))
        chosen=sorted(chosen)
    keep=q.get('keep')
    if keep is not None:
        require(type(keep)==int and keep in live and len(live)>1 and q.get('i') is None and
                s['options'].get('variants',1)>1,'Select a reading from a set of alternatives.')
        chosen=[i for i in live if i!=keep]
    require(chosen and all(type(i)==int and i in live for i in chosen))
    meta=dict(kind='recording',who=s['options']['who'] if s['engine']=='Base' else '',job=job,label=s['label'],
              indices=chosen,whole=chosen==live,clips=[],count=len(live))
    if keep is not None:
        meta.update(keep=keep,keepLabel=title(svc,'track/'+job+'/'+str(keep),data['tracks'][keep]['title']))
    files={}
    for slot in sorted(COMMON):
        p=slot_path(dirs,slot)
        if p.exists():files[slot]=p
    require(ESSENTIAL<=files.keys())
    for i in chosen:
        row=data['tracks'][i]
        slots=recording_slots(s['label'],i)
        require(rows[i]['id']==row['key'] and slots[0]=='mix/'+row['key']+'.mp3')
        for ext in ('mp3','wav'):line.track_file(job,i,ext)
        for slot in slots:
            p=slot_path(dirs,slot)
            if p.exists():files[slot]=p
        label=title(svc,'track/'+job+'/'+str(i),row['title'])
        meta['clips'].append(dict(title=label,file=slots[1],seconds=row['seconds'],number=i+1))
    meta['name']=meta['clips'][0]['title'] if len(chosen)==1 else title(svc,'set/'+job,s['options']['title'] or s['options']['lines'][:52])
    return meta,files


def sample_paths(key,create=False):
    valid_id(key,r'clone-[a-f0-9]{16}')
    directory=folder(line.clones,base,create)
    return {k:file_in(directory,key+'.'+k) for k in ('json','wav')}


def sample_view(svc,q):
    key=q['key']
    files=sample_paths(key)
    a=line.clone_info(key)
    meta=dict(kind='sample',key=key,who=a.get('who',''),name=a['name'],
              clips=[dict(title=a['name'],file='wav',seconds=a['seconds'])])
    return meta,files


def drive_view(svc,q):
    lib=svc.mirror
    require(lib.state=='ready','Refresh the character locations before editing a published recording.')
    pair=lib.clips.get(valid_id(q['id']))
    require(pair)
    owner,track=pair
    meta=dict(kind='drive',who=owner['key'],filename=track['file'],identity=owner['identity'],root=str(lib.root_for(owner['key'])),locationSchema=2,
              name=track['title'],stamp=track['stamp'],clips=[dict(title=track['title'],file='audio',seconds=track['script'].get('seconds'))])
    if 'collection' in track:
        meta.update(collection=track['collection'],collectionIdentity=track['collectionIdentity'])
    p=drive_target(svc,meta)
    require(p.is_file() and mirror.stamp(p.stat())==track['stamp'])
    if track['hash']:require(digest(p)==track['hash'])
    if q.get('action')=='rename':
        new=q['name']
        require(isinstance(new,str) and 0<len(new.strip())<=130)
        stem=new.strip()
        if stem.lower().endswith(p.suffix.lower()):stem=stem[:-len(p.suffix)]
        filename=safe_name(safe_name(stem)+p.suffix)
        target=file_in(p.parent,filename)
        require(target!=p and not target.exists(),'That name is in use. Choose a different filename.')
        meta['newfile']=filename
    return meta,{'audio':p}


def draft_view(svc,q):
    key=q['id']
    kind=q['kind']
    meta=dict(kind=kind,clips=[])
    if kind=='draft':
        p=svc.docs.get(key)
        require(p and p.is_relative_to(line.drafts))
        meta['parts']=list(p.relative_to(line.drafts).parts)
        require(safe_draft(meta['parts'])==p and p.is_file() and p.stat().st_size<=2*1024**2)
        d=line.read(p)
        require(d.get('kind')=='draft' and d.get('schema')==2)
        o=d['options'];files={'draft':p}
    else:
        require(key in svc.memo and key==session_key(svc.memo[key]))
        require(svc.recovery.is_file() and line.read(svc.recovery)==svc.memo,'Your working drafts changed. Reopen Studio first.')
        meta['workspace']=key
        o=svc.memo[key];files={'draft':encode(o)}
    meta['who']=o['who'] if o['engine']=='Base' else ''
    meta['name']=o.get('title') or o.get('lines','')[:60] or ('Working draft' if kind=='working' else p.stem)
    return meta,files


def view(svc,q):
    kind=q['kind']
    require(kind in KINDS)
    if kind=='recording':meta,files=recording_view(svc,q)
    elif kind=='sample':meta,files=sample_view(svc,q)
    elif kind=='drive':meta,files=drive_view(svc,q)
    else:meta,files=draft_view(svc,q)
    meta['files']=fingerprint(files)
    return meta,files


def drop_working(svc,meta,files):
    current=dict(svc.memo)
    value=current.pop(meta['workspace'])
    require(encode(value)==files['draft'] and line.read(svc.recovery)==svc.memo)
    svc.dispatch('workspace',current)


def trash(svc,meta,files):
    path,stored=store(meta,files)
    done=[]
    try:
        if meta['kind']=='working':drop_working(svc,meta,files)
        else:
            for name,p in files.items():
                if name in COMMON and not meta['whole']:continue
                require(file_in(p.parent,p.name)==p and digest(p)==meta['files'][name]['sha'])
                if meta['kind']=='drive':
                    require(drive_target(svc,meta)==p and mirror.stamp(p.stat())==meta['stamp'])
                p.unlink();done.append((name,p))
    except Exception:
        try:
            with zipfile.ZipFile(path) as z:
                for name,p in reversed(done):restore_file(z,name,meta['files'][name],p)
            path.unlink()
        except Exception as exc:
            raise ValueError('The operation was interrupted. A verified recovery copy remains in Trash.') from exc
        raise
    if meta['kind']=='recording' and meta['whole']:
        for p in {p.parent for p in files.values()}:
            try:p.rmdir()  # Only remove now-empty job folders. Never remove a user-added file.
            except OSError:pass
    return stored


def destinations(svc,m,z):
    """Rebuild a closed set of allowed targets. Archive entry names are never extracted."""
    kind=m['kind']
    names=set(m['files'])
    if kind=='recording':
        require(ESSENTIAL<=names and 1<=len(m['indices'])<=24)
        for slot in ESSENTIAL:require(m['files'][slot]['size']<=(line.MAX_RECIPE if slot in ('mix/Take.cuvoice','job/lines.json') else 2*1024**2))
        rec=json.loads(z.read('mix/Take.cuvoice'))
        settings=json.loads(z.read('job/settings.json'))
        rows=json.loads(z.read('job/lines.json'))
        require(m['job']==rec['job'] and rec['schema']==2 and settings['label']==m['label'] and settings['options']==rec['options'])
        require(len(rec['tracks'])==len(rows) and 1<=len(rows)<=24)
        allowed=set(COMMON)
        for i in m['indices']:
            slots=recording_slots(m['label'],i)
            require(i<len(rows) and slots[0] in names and slots[1] in names)
            track=rec['tracks'][i]
            require(track['key']==rows[i]['id'] and slots[0]=='mix/'+track['key']+'.mp3')
            for slot,ext in zip(slots,('mp3','wav')):require(m['files'][slot]['sha']==track[ext])
            allowed.update(slots)
        require(names<=allowed)
        dirs=recording_dirs(m['job'],m['label'],True)
        return {n:slot_path(dirs,n) for n in names}
    if kind=='sample':
        require(names=={'json','wav'} and m['files']['json']['size']<=2*1024**2)
        a=json.loads(z.read('json'))
        require(a['key']==m['key'] and a['bank']=='clones' and a['wav']==m['files']['wav']['sha'] and a['name']==m['name'])
        require(not any(line.norm(c['name'])==line.norm(a['name']) for c in voicebank.listed()[0]),
                'A sample already has that name. Rename it first to restore this one.')
        return sample_paths(m['key'],True)
    if kind=='drive':
        require(names=={'audio'})
        require(svc.mirror.state=='ready','Refresh the character location before restoring a published recording.')
        return {'audio':drive_target(svc,m)}
    require(names=={'draft'} and kind=='draft' and m['files']['draft']['size']<=2*1024**2)
    saved=json.loads(z.read('draft'))
    require(saved['schema']==2 and saved['kind']=='draft' and isinstance(saved['options'],dict))
    return {'draft':safe_draft(m['parts'])}


def restore_folder(svc,meta):
    """Follow the original directory identity after a rename, never a recycled name."""
    require(mirror.collection_name(meta['collection']) and meta['filename'].lower().endswith('.mp3'))
    identity=meta.get('collectionIdentity')
    require(isinstance(identity,list) and len(identity)==3 and all(type(n)==int for n in identity))
    root_meta=dict(meta)
    del root_meta['collection']
    voice=drive_target(svc,root_meta).parent
    voice_id=line.folder_identity(voice)
    require(voice_id)
    matches=[p.name for p,ident in mirror.collection_folders(voice) if ident==identity]
    require(len(matches)<=1)
    return (voice_id,matches[0] if matches else '')


def restore(svc,ticket,approved=None):
    path=archive_path(ticket)
    restored=[]
    before=None
    try:
        with zipfile.ZipFile(path) as z:
            m=header(z,ticket);verify(z,m)
            if approved is not None:
                require(restore_folder(svc,m)==approved,'The export folder changed. Review the restore location again.')
                if approved[1]:m['collection']=approved[1]
                else:
                    del m['collection']
                    del m['collectionIdentity']
            if m['kind']=='working':
                key=m['workspace']
                require(set(m['files'])=={'draft'} and m['files']['draft']['size']<=8000000)
                draft=json.loads(z.read('draft'))
                require(key==session_key(draft))
                require(key not in svc.memo,'There is already a working draft here. Save it as a named draft before restoring.')
                if svc.recovery.exists():require(line.read(svc.recovery)==svc.memo)
                before=dict(svc.memo)
                svc.dispatch('workspace',{**before,key:draft})
            else:
                targets=destinations(svc,m,z)
                for n,p in targets.items():
                    if not p.exists():continue
                    if n in COMMON and p.is_file() and (n not in ESSENTIAL or digest(p)==m['files'][n]['sha']):continue
                    raise ValueError('An item is already using this location. No existing file was replaced.')
                for n,p in targets.items():
                    if n in COMMON and p.exists():continue
                    if m['kind']=='drive':require(drive_target(svc,m)==p)
                    restore_file(z,n,m['files'][n],p)
                    restored.append((p,m['files'][n]['sha']))
        path.unlink()
    except Exception:
        if before is not None and svc.memo!=before:svc.dispatch('workspace',before)
        for p,h in reversed(restored):
            if p.is_file() and digest(p)==h:p.unlink()
        raise
    return m


def batch_view(svc,q):
    """A selection is one domain. A set with several readings is archived once."""
    kind=q['kind']
    rows=q['items']
    require(kind in ('sample','recording','drive','draft') and isinstance(rows,list) and 1<=len(rows)<=4096)
    by_id={}
    for row in rows:
        require(type(row)==dict)
        field={'sample':'key','recording':'job'}.get(kind,'id')
        ident=row[field]
        require(isinstance(ident,str))
        if kind=='recording':
            item=by_id.setdefault(ident,dict(kind=kind,job=ident,indices=[]))
            item['indices'].append(row['i'])
        else:
            require(ident not in by_id)
            by_id[ident]={'kind':kind,field:ident}
    return [view(svc,row) for row in by_id.values()]


def batch_trash(svc,q,expected):
    confirmed=batch_view(svc,q)
    require([data for data,_ in confirmed]==expected)
    completed=[]
    try:
        for data,paths in confirmed:completed.append(trash(svc,data,paths))
    except Exception:
        interrupted=False
        for m in reversed(completed):
            try:restore(svc,m['id'])
            except Exception:interrupted=True
        if interrupted:raise ValueError('Deletion stopped. Check Trash to restore any items that could not be put back.')
        raise
    return dict(kind=q['kind'],count=len(q['items']),ids=[t['id'] for t in completed])


def public(meta):
    return {k:meta[k] for k in ('kind','id','ids','name','who','job','key','i','indices','count','whole','filename','newfile',
                               'root','workspace','keep','keepLabel') if k in meta}


class MediaActions:
    """Only a short-lived, single-use plan can delete, purge or change a mirrored file."""
    def __init__(self,svc):
        self.svc=svc
        self.plan=None

    def prepare(self,q):
        action=q.get('action','trash')
        require(action in ('trash','rename','purge','restore'))
        restore_to={}
        renamed=set()
        def check_restore(item):
            if action!='restore' or item['kind']!='drive' or 'collection' not in item:return
            try:
                with self.svc.mirror.lock:target=restore_folder(self.svc,item)
            except (ValueError,OSError):return  # Offline tickets still require the original folder.
            restore_to[item['id']]=target
            if target[1] and target[1]!=item['collection']:renamed.add(target[1])
        if 'ids' in q:
            require(action in ('restore','purge') and 'items' not in q)
            ids=q['ids']
            require(isinstance(ids,list) and 1<=len(ids)<=4096 and all(valid_id(x) for x in ids) and len(set(ids))==len(ids))
            marker={}
            touches_drive=False
            for ticket in ids:
                path=archive_path(ticket)
                item=opened(path,True)
                check_restore(item)
                marker[ticket]=digest(path)
                touches_drive=touches_drive or item['kind']=='drive'
            meta=dict(kind='drive' if touches_drive else 'trash',count=len(ids))
        elif 'items' in q:
            require(action=='trash')
            with self.svc.mirror.lock if q['kind']=='drive' else nullcontext():
                marker=[m for m,_ in batch_view(self.svc,q)]
            meta=dict(kind=q['kind'],count=len(q['items']),name=marker[0]['name'])
        elif action in ('purge','restore'):
            path=archive_path(q['id'])
            meta=opened(path,True)
            check_restore(meta)
            marker=digest(path)
        else:
            require(action!='rename' or q['kind']=='drive')
            with self.svc.mirror.lock if q['kind']=='drive' else nullcontext():
                meta,_=view(self.svc,q)
            marker=meta
        token=secrets.token_hex(16)
        self.plan=(token,time.monotonic(),action,dict(q),meta,marker,restore_to)
        return dict(public(meta),action=action,token=token,renamedFolders=sorted(renamed),
                    restoreToVoice=sum(not name for _,name in restore_to.values()))

    def confirm(self,token):
        plan,self.plan=self.plan,None
        require(plan and plan[0]==token and time.monotonic()-plan[1]<300,'Please open the confirmation again.')
        _,_,action,q,meta,marker,restore_to=plan
        svc=self.svc
        drive=meta['kind']=='drive' and action!='purge'
        result={}
        with svc.mirror.lock if drive else nullcontext():
            if 'ids' in q:
                require(all(digest(archive_path(k))==h for k,h in marker.items()))
                failed=[]
                for ticket,h in marker.items():
                    try:
                        path=archive_path(ticket)
                        require(digest(path)==h)
                        if action=='purge':path.unlink()
                        else:restore(svc,ticket,restore_to.get(ticket))
                    except (OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile) as error:
                        failed.append(str(error)[:200])
                result['failures']=failed
                meta['count']-=len(failed)
            elif 'items' in q:meta=batch_trash(svc,q,marker)
            elif action in ('purge','restore'):
                path=archive_path(q['id'])
                require(digest(path)==marker)
                if action=='purge':path.unlink()
                else:meta=restore(svc,q['id'],restore_to.get(q['id']))
            else:
                now,files=view(svc,q)
                require(now==marker)
                if action=='rename':
                    p=drive_target(svc,meta)
                    dest=file_in(p.parent,meta['newfile'])
                    require(not dest.exists() and mirror.stamp(p.stat())==meta['stamp'])
                    p.rename(dest)
                else:meta=trash(svc,meta,files)
            if drive:
                try:svc.mirror._scan(False,allow_empty=action=='trash' and len(svc.mirror.clips)==len(q.get('items',[q])))
                except (ValueError,OSError,KeyError,TypeError,OverflowError):
                    svc.mirror.state='cached'
                    svc.mirror.message='The file changed. Reconnect the location and refresh Exports for the latest list.'
                result['drive']=svc.mirror.listing()
        return dict(result,change=dict(public(meta),action=action),memo=svc.memo,**svc.library())
