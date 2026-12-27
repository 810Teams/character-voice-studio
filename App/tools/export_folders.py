"""Manage one level below Voice. No arbitrary paths, recursive operations or cross-character moves."""
from dataclasses import dataclass,field
from pathlib import Path
import copy
import secrets
import time

import drive_library as library
import line
import mp3_notes
from library_store import file_in,require,valid_id
from studio_paths import base,test

STALE='The folders or recordings changed. Refresh Exports and try again.'
INVALID='Start the folder name with a letter or number. Use a valid Windows folder name.'
OCCUPIED='That folder name is already in use. Choose another name.'
EXTRA='This folder contains other files or subfolders. Move them out in File Explorer before deleting it.'


def checked_name(value):
    require(library.collection_name(value) and len(value.encode('utf-16-le'))<=510,INVALID)
    return value


def protected(path):
    return any(parent.is_relative_to(path) for parent in (*line.roots,*line.excluded))


def verify_directory(path,identity):
    require(identity and library.safe_dir(path) and line.folder_identity(path)==identity,STALE)


def checked_voice(svc,who,revision):
    root=svc.mirror.root_for(who)
    require(root in line.roots and (not test or root.is_relative_to(base)))
    owner=svc.mirror.folders[who]
    require(revision==owner['folderRevision'],STALE)
    voice=line.voice_dir(who,base=root)
    verify_directory(voice.parent,owner['identity'])
    require(not line.reserved_folder(voice),STALE)
    if voice.exists():
        verify_directory(voice,owner['voiceIdentity'])
        require({p.name:i for p,i in library.collection_folders(voice)}==owner['subfolders'],STALE)
    else:require(not owner['voiceIdentity'] and not owner['subfolders'],STALE)
    return owner,voice


def get_folder(owner,voice,name):
    if name=='':return voice
    identity=owner['subfolders'].get(checked_name(name))
    require(identity,STALE)
    return library.collection_dir(voice,dict(collection=name,collectionIdentity=identity))


def open_folder(svc,q):
    owner,voice=checked_voice(svc,q['who'],q.get('revision'))
    return get_folder(owner,voice,q['subfolder'])


@dataclass
class Plan:
    directories:dict=field(default_factory=dict)
    create:list=field(default_factory=list)
    moves:list=field(default_factory=list)
    skipped:int=0
    collisions:int=0
    source:Path|None=None
    rename:Path|None=None
    contents:list=field(default_factory=list)
    extra:int=0

    def summary(self):
        return dict(count=len(self.moves),skipped=self.skipped,collisions=self.collisions,
                    created=len(self.create),other=self.extra,
                    examples=[dict(before=p.name,after=q.name) for p,q,_,_ in self.moves if p.name!=q.name][:3])


def next_filename(directory,name,taken):
    filename=name
    stem,suffix=Path(name).stem,Path(name).suffix
    n=2
    while (directory/filename) in taken or (directory/filename).exists() or not library.plain(directory/filename):
        filename=f'{stem} ({n}){suffix}'
        require(len(filename.encode('utf-16-le'))<=510,'Shorten the recording name before moving it.')
        n+=1
    dest=directory/filename
    taken.add(dest)
    return dest


def selected(svc,q):
    ids=q.get('items')
    require(isinstance(ids,list) and 1<=len(ids)<=4096,'Select recordings to move.')
    result={}
    seen=set()
    for ident in ids:
        pair=svc.mirror.clips.get(valid_id(ident))
        require(ident not in seen and pair,STALE)
        seen.add(ident)
        owner,clip=pair
        result.setdefault(owner['key'],[]).append(clip)
    return result


def plan_moves(plan,owner,voice,clips,dest,taken):
    for clip in clips:
        parent=get_folder(owner,voice,clip.get('collection',''))
        if parent==dest:
            plan.skipped+=1
            continue
        p=file_in(parent,clip['file'])
        require(p.is_file() and library.stamp(p.stat())==clip['stamp'] and clip['hash'],STALE)
        if parent==voice and dest!=voice:
            # A folder scan must still recognize every file after the move.
            data=library.read_audio(p,True) if p.suffix.lower()=='.mp3' and library.visible(p) else None
            require(data and library.digest(data)==clip['hash'] and mp3_notes.read_script(data),
                    'Only Studio MP3s with embedded recording details can be listed in a subfolder. Deselect '+p.name+' and try again.')
        else:require(line.sha(p)==clip['hash'],STALE)
        target=next_filename(dest,p.name,taken)
        if target.name!=p.name:plan.collisions+=1
        plan.moves.append((p,target,clip['stamp'],clip['hash']))


def build(svc,q):
    action=q.get('action')
    require(action in ('create','rename','delete','move'),'Choose a folder action.')
    owners=selected(svc,q) if action=='move' else {q['who']:[]}
    revisions=q.get('revisions')
    require(isinstance(revisions,dict) and set(revisions)==set(owners),STALE)
    plan=Plan()
    taken=set()
    for who,clips in owners.items():
        owner,voice=checked_voice(svc,who,revisions[who])
        plan.directories[voice.parent]=owner['identity']
        if voice.exists():plan.directories[voice]=owner['voiceIdentity']
        else:
            require(action=='create',STALE)
            plan.create.append(voice)
        for name,identity in owner['subfolders'].items():plan.directories[voice/name]=identity

        if action in ('rename','delete'):
            old=checked_name(q.get('folder'))
            src=plan.source=get_folder(owner,voice,old)
            require(not protected(src),'A configured character location is inside that folder.')
            clips=[t for t in owner['clips'] if t.get('collection')==old]
            plan.contents=sorted((p.name,library.stamp(p.stat(follow_symlinks=False))) for p in src.iterdir())
            known={t['file']:t['stamp'] for t in clips}
            current=dict(plan.contents)
            require(all(current.get(name)==mark for name,mark in known.items()),STALE)
            plan.extra=len(current)-len(known)
            if action=='delete':require(not plan.extra,EXTRA)

        if action in ('create','rename'):
            name=checked_name(q.get('name'))
            new=voice/name
            require(not protected(new) and library.plain(new),OCCUPIED)
            if action=='create':
                require(not new.exists(),OCCUPIED)
                plan.create.append(new)
            else:
                require(name!=old,'Enter a different folder name.')
                # A change only in capitalization is safe on a case-insensitive disk.
                require(not new.exists() or (new==src and new.samefile(src)),OCCUPIED)
                plan.rename=new
            continue

        destination=q.get('to')
        if action=='delete':require(destination!=old,'Choose another folder for the recordings.')
        if destination=='' or checked_name(destination) in owner['subfolders']:
            dest=get_folder(owner,voice,destination)
        else:
            require(action=='move' and q.get('allowCreate') is True,STALE)
            dest=voice/destination
            require(not protected(dest) and library.plain(dest) and not dest.exists(),OCCUPIED)
            plan.create.append(dest)
        plan_moves(plan,owner,voice,clips,dest,taken)
    if action=='move':require(plan.moves,'The selected recordings are already in this folder.')
    return plan


def relocate(src,dest,stamp,digest,directories):
    verify_directory(src.parent,directories[src.parent])
    verify_directory(dest.parent,directories[dest.parent])
    require(file_in(src.parent,src.name)==src and library.stamp(src.stat())==stamp,STALE)
    require(file_in(dest.parent,dest.name)==dest and not dest.exists(),STALE)
    require(line.sha(src)==digest,STALE)
    src.rename(dest)  # Windows never replaces an existing destination.


def apply(plan):
    directories=dict(plan.directories)
    made=[]
    moved=[]
    if plan.rename:
        verify_directory(plan.source,directories[plan.source])
        verify_directory(plan.source.parent,directories[plan.source.parent])
        require(not plan.rename.exists() or (plan.rename==plan.source and plan.rename.samefile(plan.source)),OCCUPIED)
        plan.source.rename(plan.rename)
        return
    try:
        for dest in plan.create:
            verify_directory(dest.parent,directories[dest.parent])
            require(line.scope(dest,dest.parent)==dest and not dest.exists(),OCCUPIED)
            dest.mkdir()
            directories[dest]=line.export_identity(dest)
            made.append(dest)
        for src,dest,stamp,digest in plan.moves:
            relocate(src,dest,stamp,digest,directories)
            moved.append((dest,src,stamp,digest))
        if plan.source:
            verify_directory(plan.source,directories[plan.source])
            plan.source.rmdir()  # Never delete an unlisted item or a file that arrived during the move.
    except Exception:
        interrupted=False
        for entry in reversed(moved):
            try:relocate(*entry,directories)
            except (ValueError,OSError):interrupted=True
        for dest in reversed(made):
            try:
                verify_directory(dest,directories[dest])
                dest.rmdir()
            except (ValueError,OSError):interrupted=True
        if interrupted:
            raise ValueError('The move was interrupted. Refresh Exports and check both folders before retrying.')
        raise


def dispatch(svc,op,q):
    with svc.scan_lock,svc.mirror.lock:
        pending,svc.folder_plan=svc.folder_plan,None
        if op=='folderPlan':
            plan=build(svc,q)
            token=secrets.token_hex(16)
            svc.folder_plan=(token,time.monotonic(),copy.deepcopy(q),plan)
            return dict(token=token,**plan.summary())
        require(op=='folderConfirm' and pending and q.get('token')==pending[0] and time.monotonic()-pending[1]<300,
                'Open the folder action again to confirm.')
        _,_,request,expected=pending
        plan=build(svc,request)
        require(plan==expected,STALE)
        try:apply(plan)
        except OSError as exc:
            raise ValueError('Close any files in use, check folder permissions and refresh Exports.') from exc
        svc.export_plan=None
        svc.export_choices.clear()
        svc.media.plan=None
        try:svc.mirror._scan(False)
        except (ValueError,OSError,KeyError,TypeError,OverflowError):
            svc.mirror.state='cached'
            svc.mirror.message='The folder changed. Refresh Exports to see the latest files.'
        return dict(drive=svc.mirror.listing(),**plan.summary())
