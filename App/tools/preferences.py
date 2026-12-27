"""Per-installation choices. Paths are never baked into the public distribution."""
import os
from pathlib import Path
import json
import secrets
from studio_paths import base,root,test

SETTINGS=base/'settings.json'

def overlaps(p):
    if test and p.is_relative_to(base):return False
    return p.is_relative_to(root.parent) or root.parent.is_relative_to(p)

def parse_path(value):
    if not isinstance(value,str) or not value.strip():raise ValueError('Choose a folder.')
    p=Path(value.strip().strip('"'))
    if (not p.is_absolute() or p.parent==p or '..' in p.parts or '\0' in str(p) or overlaps(p)
            or str(p).startswith(('\\\\?\\','\\\\.\\'))):
        raise ValueError('Choose an absolute folder outside the Studio installation.')
    if test and not p.is_relative_to(base):raise ValueError('Use the private test folder.')
    return p

def parse(roots,excluded):
    if not isinstance(roots,list) or not isinstance(excluded,list):raise ValueError('Choose a list of folders.')
    roots=tuple(map(parse_path,roots))
    excluded=tuple(map(parse_path,excluded))
    if len(set(roots))!=len(roots) or len(set(excluded))!=len(excluded):
        raise ValueError('Each folder can only be added once.')
    for p in excluded:
        if p.parent not in roots or p in roots:raise ValueError('Exclude a character folder directly inside one of the listed locations.')
    return roots,excluded

def config():
    if not SETTINGS.is_file():return {}
    try:
        data=json.loads(SETTINGS.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict):raise ValueError()
        if 'characterRoots' not in data and data.get('characterRoot'):
            data['characterRoots']=[data['characterRoot']]
        parse(data['characterRoots'],data.get('excludedFolders',[]))
        return data
    except (OSError,ValueError,KeyError,TypeError):
        return {'invalid':True}

def paths(data):
    return parse(data.get('characterRoots',[]),data.get('excludedFolders',[]))

def validate(roots,excluded,current=None):
    paths_,skips=parse(roots,excluded)
    old,old_skips=paths(current or {})
    for p in (*paths_,*skips):
        try:
            if p.is_symlink() or p.is_junction() or p.resolve()!=p:raise ValueError('Choose a physical folder instead of a link.')
            if p.is_dir():continue
        except OSError:pass
        # Keeping a disconnected location must not prevent editing another location.
        if (p in paths_ and p in old) or (p in skips and p in old_skips):continue
        raise ValueError('Folder unavailable. Check this path and try again. '+str(p))
    return paths_,skips

def contains(p,roots):
    return any(p.resolve().is_relative_to(location.resolve()) for location in roots)

def save(data):
    tmp=base/('.preferences-'+secrets.token_hex(8)+'.partial')
    try:
        with tmp.open('x',encoding='utf8') as f:
            json.dump(data,f,ensure_ascii=False,indent=2)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(SETTINGS)
    finally:tmp.unlink(missing_ok=True)
