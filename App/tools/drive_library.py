"""Read-only index of configured character locations and exported audio."""
from pathlib import Path
import datetime as dt
import hashlib
import io
import json
import os
import re
import secrets
import threading

import line
from line import path_key
import mp3_notes
from studio_paths import base

MAX_AUDIO=16*1024**2
MAX_INDEX=32*1024**2
HEX=r'[0-9a-f]{64}'
SCHEMA=6
LEGACY_SCHEMA=5


def encode(data):
    return json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':'),sort_keys=True).encode('utf8')


def digest(b):
    return hashlib.sha256(b).hexdigest()


def cache_for(source,*,legacy=False):
    # Keep old snapshots intact, even if another location shared their folded path.
    address=[LEGACY_SCHEMA,str(source).casefold()] if legacy else [SCHEMA,path_key(source)]
    key=digest(encode(address))[:24]
    return base/'.cache'/'Catalog'/key


def stamp(st):
    return [st.st_size,st.st_mtime_ns,st.st_ino]


def plain(p):
    return not (p.is_symlink() or p.is_junction())


def safe_dir(p):
    return plain(p) and p.is_dir() and p.resolve()==p


def component(s):
    return isinstance(s,str) and s not in ('','.','..') and not re.search(r'[\x00-\x1f\\/:*?"<>|]',s)


def subfolder(parent,name):
    """Mirror names are case insensitive. Reject links and ambiguous locations."""
    found=[p for p in parent.iterdir() if line.norm(p.name)==line.norm(name)]
    if len(found)>1 or (found and not safe_dir(found[0])):raise ValueError('Ambiguous or inaccessible folder')
    return found[0] if found else None


def collection_name(name):
    return (component(name) and name[0].isalnum() and not name.endswith(('.', ' '))
            and not Path(name).is_reserved())


def visible(path):
    return not (getattr(path.stat(), 'st_file_attributes', 0) & 6)  # Hidden or system.


def collection_folders(voice, skip=None):
    """Only offer folders the export index can read, including empty ones."""
    if skip is None:
        skip={path_key(p) for p in (*line.roots,*line.excluded)}
    for folder in sorted(voice.iterdir(),key=lambda p:p.name.casefold()):
        if not collection_name(folder.name) or path_key(folder) in skip or not safe_dir(folder):continue
        try:
            if not visible(folder):continue
            identity=line.folder_identity(folder)
            if identity:yield folder,identity
        except OSError:
            continue


def collection_files(voice, skip=None, *,folders=None):
    """Recognize Studio's tagged MP3s one folder below Voice. Never walk a tree."""
    if folders is None:folders=collection_folders(voice,skip)
    for folder,identity in folders:
        try:
            items=sorted(folder.iterdir(),key=lambda p:p.name.casefold())
        except OSError:
            continue
        for f in items:
            if (f.suffix.lower()!='.mp3' or f.name.startswith('.') or not component(f.name)
                    or not plain(f) or not f.is_file() or f.resolve()!=f):continue
            try:
                if visible(f) and 30<f.stat().st_size<=MAX_AUDIO:
                    yield f,identity
            except OSError:
                continue


def read_audio(path,collection=False):
    with path.open('rb') as src:
        if collection:
            # Other audio in a subfolder stays out of the catalog.
            if src.read(30)[20:30]!=b'\3CUVOICE1\0':return None
            src.seek(0)
        return src.read(MAX_AUDIO+1)


def collection_dir(voice,record):
    name=record.get('collection')
    if name is None:return voice
    if collection_name(name):
        folder=voice/name
        if (not line.reserved_folder(folder) and safe_dir(folder) and visible(folder)
                and record.get('collectionIdentity') and line.folder_identity(folder)==record['collectionIdentity']):
            return folder
    raise ValueError('The export subfolder changed. Refresh Exports and check the folder.')


def save_bytes(path,data):
    if not safe_dir(path.parent) or not plain(path):raise ValueError('Unsafe cache location')
    temp=path.with_name('.cache-'+secrets.token_hex(12)+'.partial')
    try:
        with temp.open('xb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(path)
    finally:temp.unlink(missing_ok=True)


def _legacy_key(root,folder):
    # Pre-fix snapshots used full Unicode folding. Only use it to recover saved IDs.
    return 'local-'+digest(encode([str(root).casefold(),folder.casefold()]))[:16]


def new_key(root,folder):
    return 'local-'+digest(encode([path_key(root),path_key(folder)]))[:16]


def label_for(file):
    name=Path(file).stem
    prefix=r'^\d+[ ._-]+'
    return re.sub(prefix,'',name).strip() or name


def portrait_files(folder):
    # Only immediate icon files. Gallery, archived and other nested images stay out.
    return sorted((f for f in folder.iterdir() if f.suffix.lower() in {'.png','.jpg','.jpeg','.webp'}
                   and not f.name.startswith('.') and plain(f) and f.is_file()),
                  key=lambda f:(f.stat().st_mtime_ns,f.name.casefold()),reverse=True)


def portrait_bytes(names):
    from PIL import Image
    for f in names:
        try:
            if f.stat().st_size>40_000_000:continue
            with Image.open(f,formats=['PNG','JPEG','WEBP']) as im:
                if im.width!=im.height or im.width>6000:continue
                im=im.convert('RGB').resize((360,360),Image.Resampling.LANCZOS)
                buf=io.BytesIO()
                im.save(buf,format='JPEG',quality=91)
        except (ValueError,OSError,Image.DecompressionBombError):continue
        return buf.getvalue()
    return None


def aliases(normalize=line.norm):
    result={}
    for person in line.cast:
        for folder in (person['folder'],Path(person.get('dir',person['folder'])).name):
            result.setdefault(normalize(folder),set()).add(person['key'])
    return result


def character_ids(locations,*,legacy=False,absent=()):
    """Resolve the whole set before publishing any IDs. Never let traversal order choose an owner."""
    normalize=line.norm if legacy else path_key
    local_key=_legacy_key if legacy else new_key
    known=aliases(normalize)
    groups={}
    for root,rows in locations.items():
        for row in rows:
            choices=known.get(normalize(row['origin']),set())
            saved=row.get('key') or row.get('link')
            key=saved or (next(iter(choices)) if len(choices)==1 else local_key(root,row['origin']))
            groups.setdefault(key,[]).append((root,row))
    result={}
    reserved=set(groups).union(absent)
    for key in sorted(groups):
        group=groups[key]
        if len(group)==1 and key not in absent:
            root,row=group[0]
            result[root,row['folder']]=key
            continue
        # An existing binding takes precedence over a newly discovered namesake.
        # With no unique owner, leave a shared cast alias unassigned.
        owners=[r for _,r in group if r.get('key')] or [r for _,r in group if r.get('link')]
        for root,row in sorted(group,key=lambda pair:(str(pair[0]),pair[1]['folder'])):
            if len(owners)==1 and row is owners[0]:
                result[root,row['folder']]=key
                continue
            candidate=local_key(root,row['folder'])
            if candidate in reserved:
                # Exact spelling also disambiguates names on a case-sensitive volume.
                seed=digest(encode(['distinct',str(root),row['origin'],row['folder']]))
                number=int(seed[:16],16)
                while candidate in reserved:
                    candidate=f'local-{number:016x}'
                    number=(number+1)%(1<<64)
            reserved.add(candidate)
            result[root,row['folder']]=candidate
    return result


def check_snapshot(data,source):
    if data['schema'] not in (SCHEMA,LEGACY_SCHEMA) or path_key(data['root'])!=path_key(source):raise ValueError()
    dt.datetime.fromisoformat(data['time'])
    if not isinstance(data['folders'],list) or not isinstance(data['warnings'],list):raise ValueError()
    for key,identity in data.get('absent',{}).items():
        line.ascii_id(key)
        if len(identity)!=3 or any(type(n)!=int for n in identity):raise ValueError()
    seen=set()
    for row in data['folders']:
        for field in ('folder','origin'):
            line.valid_folder(row[field])
        if row['folder'] in seen:raise ValueError()
        if data['schema']==SCHEMA:line.ascii_id(row['key'])
        elif 'key' in row:raise ValueError()
        if 'link' in row and not re.fullmatch('local-[0-9a-f]{16}',row['link']):raise ValueError()
        seen.add(row['folder'])
        if len(row['identity']) not in (0,3) or any(type(n)!=int for n in row['identity']):raise ValueError()
        if row.get('photo') and not re.fullmatch(HEX,row['photo']):raise ValueError()
        if 'subfolders' in row:
            if not isinstance(row['subfolders'],dict):raise ValueError()
            for name,ident in row['subfolders'].items():
                if not collection_name(name) or len(ident)!=3 or any(type(n)!=int for n in ident):raise ValueError()
            ident=row['voiceIdentity']
            if len(ident) not in (0,3) or any(type(n)!=int for n in ident):raise ValueError()
        for f in row['clips']:
            if not component(f['file']) or Path(f['file']).suffix.lower() not in line.audio_types:raise ValueError()
            if 'collection' in f:
                ident=f['collectionIdentity']
                if (not collection_name(f['collection']) or not f['file'].lower().endswith('.mp3')
                        or len(ident)!=3 or any(type(n)!=int for n in ident) or not f.get('script')):raise ValueError()
            if f.get('hash') and not re.fullmatch(HEX,f['hash']):raise ValueError()
            if not re.fullmatch('[0-9a-f]{24}',f['id']):raise ValueError()
            if not isinstance(f['title'],str) or type(f.get('script'))!=dict or not isinstance(f.get('stamp'),list):raise ValueError()
    return data

class DirectoryIndex:
    """Each configured location has its own offline snapshot and failure state."""
    def __init__(self,source,skip,cache=None):
        self.source=source
        self.skip={path_key(p) for p in skip}
        self.cache=cache or cache_for(source)
        self.head=self.cache/'library.json'
        self.backup=self.cache/'previous.json'
        self.data={}
        self.connected=False
        self.checked=''
        self.fallback=False
        self.previous_cache=cache_for(source,legacy=True) if cache is None else self.cache
        paths=[self.head,self.backup]
        if self.previous_cache!=self.cache:
            paths.extend(self.previous_cache/name for name in ('library.json','previous.json'))
        for path in paths:
            try:
                if not safe_dir(path.parent) or not plain(path) or path.stat().st_size>MAX_INDEX:continue
                env=line.read(path)
                if digest(encode(env['data']))!=env['checksum']:continue
                self.data=check_snapshot(env['data'],source)
                self.checked=dt.datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec='seconds')
                self.fallback=path!=self.head or self.data['schema']!=SCHEMA
                break
            except (ValueError,OSError,KeyError,TypeError,AttributeError,OverflowError,RecursionError):continue

    def rows(self):
        return [r for r in self.data.get('folders',[]) if path_key(self.source/r['folder']) not in self.skip]

    def photo(self,h):
        if h and re.fullmatch(HEX,h):
            for cache in dict.fromkeys((self.cache,self.previous_cache)):
                f=cache/'portraits'/(h+'.jpg')
                if safe_dir(f.parent) and plain(f) and f.is_file() and f.stat().st_size<=1024**2:
                    b=f.read_bytes()
                    if digest(b)==h:return b
        return None

    def portrait(self,p,old):
        names=portrait_files(p)
        signature=digest(encode([[f.name,stamp(f.stat())] for f in names]))
        if signature==old.get('pictures'):
            v=old.get('photo','')
            if not v or (self.cache/'portraits'/(v+'.jpg')).is_file():return signature,v
            cached=self.photo(v)
            if cached:
                save_bytes(self.cache/'portraits'/(v+'.jpg'),cached)
                return signature,v
        data=portrait_bytes(names)
        if data:
            h=digest(data)
            save_bytes(self.cache/'portraits'/(h+'.jpg'),data)
            return signature,h
        return signature,''

    def read_clip(self,p,old,key,force,collection_id=None):
        mark=stamp(p.stat())
        if collection_id and old.get('collectionIdentity')!=collection_id:old={}
        if mark[0]<=0:raise OSError('File is still arriving')
        if not force and mark==old.get('stamp'):return old
        h=''
        script={}
        if mark[0]<=MAX_AUDIO:
            b=read_audio(p,bool(collection_id))
            if b is None:return None
            if len(b)!=mark[0] or stamp(p.stat())!=mark:raise OSError('Recording changed during scan')
            h=digest(b)
            if h in line.scripts and not collection_id:script=line.scripts[h]
            elif p.suffix.lower()=='.mp3':script=mp3_notes.read_script(b)
        fields={}
        address=[str(self.source),key,p.name,h]
        if collection_id:
            if not script:return None
            fields=dict(collection=p.parent.name,collectionIdentity=collection_id)
            address.extend((p.parent.name,collection_id))
        return dict(id=digest(encode(address))[:24],file=p.name,title=label_for(p.name),
                    stamp=mark,hash=h,script=script,**fields)

    def prepare(self,keys,force=False):
        root=self.source
        if not safe_dir(root):raise FileNotFoundError()
        for path in (self.cache,self.cache/'portraits'):
            path.mkdir(parents=True,exist_ok=True)
            if not safe_dir(path):raise ValueError('Unsafe cache folder')
        previous=self.data.get('folders',[])
        by_identity={tuple(r['identity']):r for r in previous if r['identity']}
        by_name={r['folder']:r for r in previous if not r['identity']}
        # A legacy or disambiguated ID may equal another folder's natural ID.
        # Keep only its disk identity while excluded or absent, never a hidden folder's media.
        absent=dict(self.data.get('absent',{}))
        for row in by_identity.values():
            key=keys.get((root,row['folder']),row.get('key'))
            if key and key!=new_key(root,row['folder']):absent[key]=row['identity']
        # Reserve renamed characters' old names. Reusing a name must never redirect a pairing.
        reserved={path_key(r['origin']):tuple(r['identity']) for r in by_identity.values() if 'link' not in r}
        entries=[]
        warnings=[]
        for p in sorted(root.iterdir(),key=lambda d:(d.name.casefold(),d.name)):
            if path_key(p) in self.skip or not p.is_dir():continue
            try:name,_=line.valid_folder(p.name)
            except ValueError:continue
            if not safe_dir(p):
                warnings.append('Skipped a linked folder · '+p.name)
                continue
            identity=line.folder_identity(p)
            old=by_identity.get(tuple(identity)) or by_name.get(p.name,{})
            origin=old.get('origin',p.name)
            link=old.get('link')
            if not old and identity and reserved.get(path_key(origin),tuple(identity))!=tuple(identity):
                link=new_key(root,origin+'|'+str(identity))
            prev={(item.get('collection'),item['file']):item for item in old.get('clips',[])}
            clips=[]
            voice=subfolder(p,'Voice')
            voice_id=line.folder_identity(voice) if voice else []
            children=list(collection_folders(voice,self.skip)) if voice else []
            if voice:
                for f in sorted(voice.iterdir(),key=lambda f:f.name.casefold()):
                    if f.name.startswith('.') or f.suffix.lower() not in line.audio_types or not f.is_file():continue
                    if not plain(f) or not component(f.name):
                        warnings.append('Skipped a linked file · '+name)
                        continue
                    clips.append(self.read_clip(f,prev.get((None,f.name),{}),link or origin,force))
                for f,identity_in_voice in collection_files(voice,folders=children):
                    try:
                        clip=self.read_clip(f,prev.get((f.parent.name,f.name),{}),link or origin,force,identity_in_voice)
                        if clip:clips.append(clip)
                    except OSError:
                        warnings.append('Skipped an unavailable export · '+name)
            pictures,photo=self.portrait(p,old)
            if line.folder_identity(p)!=identity:raise OSError('Folder changed during scan')
            if voice and line.folder_identity(voice)!=voice_id:raise OSError('Voice folder changed during scan')
            entries.append(dict(folder=p.name,origin=origin,identity=identity,pictures=pictures,photo=photo,clips=clips,
                                voiceIdentity=voice_id,subfolders={f.name:ident for f,ident in children}))
            if link:entries[-1]['link']=link
            if old and (root,old['folder']) in keys:
                entries[-1]['key']=keys[root,old['folder']]
        if not safe_dir(root):raise FileNotFoundError()
        return entries,warnings,absent

    def commit(self,entries,warnings,absent,force):
        root=self.source
        now=dt.datetime.now().astimezone().isoformat(timespec='seconds')
        data=dict(schema=SCHEMA,root=str(root),time=now,folders=entries,warnings=warnings,absent=absent)
        if (self.fallback or force or not self.head.exists() or self.data.get('folders')!=entries
                or self.data.get('warnings')!=warnings or self.data.get('absent')!=absent):
            check_snapshot(data,root)
            def packed(d):return encode(dict(data=d,checksum=digest(encode(d))))
            b=packed(data)
            if len(b)>MAX_INDEX:raise ValueError('The folder index is too large.')
            if self.data and self.data.get('folders')!=entries:save_bytes(self.backup,packed(self.data))
            elif not self.backup.exists():save_bytes(self.backup,b)
            save_bytes(self.head,b)
            self.fallback=False
            self.data=data
        elif plain(self.head):os.utime(self.head,None)
        self.connected=True
        self.checked=now

class Mirror:
    """Combine locations for the UI, keeping export and recovery paths tied to one owner."""
    def __init__(self,source=None,cache=None,*,roots=None,excluded=None,activate=True):
        self.roots=tuple(roots if roots is not None else ((Path(source),) if source else line.roots))
        self.excluded=tuple(line.excluded if excluded is None else excluded)
        self.source=self.roots[0] if self.roots else None
        self.lock=threading.Lock()
        self.indexes={p:DirectoryIndex(p,self.excluded+self.roots,cache if len(self.roots)==1 else None) for p in self.roots}
        self._active=activate
        self._collect()

    def _collect(self):
        locations={root:index.rows() for root,index in self.indexes.items()}
        # Rows without a saved key came from the previous version.
        keys=character_ids(locations,legacy=True)
        counts={}
        warnings=[]
        folders={}
        clips={}
        for root,index in self.indexes.items():
            warnings.extend(index.data.get('warnings',[]))
            for raw in locations[root]:
                name,jp=line.valid_folder(raw['folder'])
                key=keys[root,raw['folder']]
                row=dict(raw,key=key,root=root,name=name,jp=jp,connected=index.connected)
                # Earlier snapshots knew only folders that already contained recordings.
                row.setdefault('subfolders',{t['collection']:t['collectionIdentity'] for t in row['clips'] if t.get('collection')})
                row['folderRevision']=digest(encode([str(root),key,row['folder'],row['identity'],
                                                     row.get('voiceIdentity'),row['subfolders']]))[:24]
                counts[line.norm(name)]=counts.get(line.norm(name),0)+1
                folders[key]=row
                for clip in row['clips']:clips[clip['id']]=(row,clip)
        for row in folders.values():row['duplicate']=counts[line.norm(row['name'])]>1
        self.folders,self.clips=folders,clips
        self.warnings=warnings
        self.checked=max((idx.checked for idx in self.indexes.values()),default='')
        self.offline=sum(not i.connected for i in self.indexes.values())
        self.state='ready' if self.offline<len(self.indexes) else 'cached' if folders else 'local'
        if not self.roots:self.message='Add a location to see files in character folders.'
        elif self.offline:self.message=f'{self.offline} of {len(self.roots)} locations unavailable. Cached entries are read-only.'
        else:self.message=''
        if self._active:self.activate()

    def activate(self):
        self._active=True
        line.discovered={k:dict(key=k,name=r['name'],jp=r['jp'],short=r['name'],folder=r['folder'],dir=r['folder'])
                         for k,r in self.folders.items()}
        line.mirror_names={k:dict(base=r['root'],folder=r['folder'],identity=r['identity'],name=r['name'])
                           for k,r in self.folders.items()}

    def listing(self):
        folders=[]
        for key,row in self.folders.items():
            folders.append(dict(key=key,name=row['name'],jp=row['jp'],folder=row['folder'],
                            photo=row['photo'],connected=row['connected'],
                            subfolders=list(row['subfolders']),folderRevision=row['folderRevision'],
                            location=str(row['root']) if row['duplicate'] else ''))
        tracks=[dict(id=t['id'],who=r['key'],file=t['file'],title=t['title'],collection=t.get('collection',''),connected=r['connected'],
                     available=r['connected'] and bool(t['hash']),**t['script']) for r,t in self.clips.values()]
        return dict(state=self.state,message=self.message,checked=self.checked,folders=folders,tracks=tracks,
                    warnings=self.warnings,offline=self.offline,
                    locations=[dict(path=str(p),connected=idx.connected,count=len(idx.rows())) for p,idx in self.indexes.items()])

    def root_for(self,who):
        row=self.folders.get(who)
        if not row or not row['connected'] or self.state!='ready':
            raise ValueError('Reconnect this character location and refresh Exports.')
        return row['root']

    def photo(self,key):
        row=self.folders.get(key)
        if row:return self.indexes[row['root']].photo(row['photo'])

    def location(self,ident):
        pair=self.clips.get(ident)
        if not pair:raise ValueError('This item changed. Refresh Exports and select it again.')
        folder,track=pair
        fingerprint=track['hash']
        if not fingerprint:raise ValueError('Open the voice folder for this file. The preview limit is 16 MiB.')
        try:
            parent=line.character_dir(folder['key'],base=self.root_for(folder['key']))
            voice=subfolder(parent,'Voice')
            p=collection_dir(voice,track)/track['file'] if voice else None
            if p and plain(p) and p.is_file() and p.resolve()==p and p.stat().st_size<=MAX_AUDIO and line.sha(p)==fingerprint:
                return p
        except (ValueError,OSError):pass
        raise ValueError('Refresh Exports. The file is unavailable or has changed.')

    def scan(self,force=False):
        if not self.lock.acquire(blocking=False):raise ValueError('Already checking the character folders.')
        try:self._scan(force)
        finally:self.lock.release()

    def _reconnect(self,pending):
        # Look across connected locations. A move can preserve the same disk identity.
        owners={}
        for rows,_,absent in pending.values():
            for key,identity in absent.items():
                owners.setdefault(tuple(identity),set()).add(key)
        for key,row in self.folders.items():
            if row['root'] in pending and row['identity']:
                owners.setdefault(tuple(row['identity']),set()).add(key)
        active=set()
        for rows,_,_missing in pending.values():
            for row in rows:
                matches=owners.get(tuple(row['identity']),set())
                if len(matches)==1:row.setdefault('key',next(iter(matches)))
                if 'key' in row:active.add(row['key'])
        for _,_,absent in pending.values():
            for key in absent.keys() & active:del absent[key]

    def _scan(self,force,*,allow_empty=False,required=()):
        previous={(r['root'],r['folder']):key for key,r in self.folders.items()}
        pending={}
        errors=(OSError,ValueError,KeyError,TypeError,OverflowError)
        def failed(p):
            self.indexes[p].connected=False
            if p in required:raise ValueError('Could not read the character folders in '+str(p)) from None
        for p,index in self.indexes.items():
            try:pending[p]=index.prepare(previous,force)
            except errors:failed(p)
        self._reconnect(pending)
        # Offline locations still own their cached IDs. Resolve before saving each snapshot.
        locations={p:pending[p][0] if p in pending else
                   [dict(row,key=previous[p,row['folder']]) for row in index.rows()]
                   for p,index in self.indexes.items()}
        absent={key for p,index in self.indexes.items()
                for key in (pending[p][2] if p in pending else index.data.get('absent',{}))}
        keys=character_ids(locations,absent=absent)
        for p,(rows,warnings,missing) in pending.items():
            for row in rows:row['key']=keys[p,row['folder']]
            try:self.indexes[p].commit(rows,warnings,missing,force)
            except errors:failed(p)
        self._collect()
