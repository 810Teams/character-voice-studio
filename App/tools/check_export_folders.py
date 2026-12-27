"""Exercise real Windows folder operations only in a fresh, disposable Studio check session."""
from pathlib import Path
import os
import secrets
import shutil
from unittest.mock import patch


def reject(operation,reason=''):
    try:operation()
    except (ValueError,OSError) as exc:
        assert reason in str(exc),str(exc)
        return
    raise AssertionError('Expected the operation to stop safely')


def check(work):
    import drive_library
    import export_folders
    import library_fixture
    import line
    from studio_api import Studio
    from studio_paths import base,test
    assert test and base==work and base!=line.root
    svc=Studio(lambda msg:None)
    root=base/'Cast'
    a=root/'Kai'/'Voice'
    b=root/'Kai Two'/'Voice'
    fresh=root/'No exports'/'Voice'
    for d in (a,b,fresh.parent):d.mkdir(parents=True)
    raw=a/'Other.mp3'
    library_fixture.make_mp3(raw)
    material={}
    def sample(path,text):
        path.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(raw,path)
        line.embed_export(path,who='Test',title=path.stem,text=text,translation='',
                          level=dict(seconds=5,bars=[55]*108))
        material[text]=line.sha(path)
    sample(a/'01 - Scenes'/'Hello.mp3','Morning')
    sample(a/'02 - Other'/'Hello.mp3','Evening')
    sample(a/'Main.mp3','Today')
    sample(b/'Main.mp3','Tomorrow')
    svc.change_locations([str(root)],[])
    mirror=svc.mirror
    def person(dir):
        return next(k for k,r in mirror.folders.items() if r['folder']==dir.parent.name)
    kai,other,empty=map(person,(a,b,fresh))
    def ident(path):
        return next(i for i in mirror.clips if mirror.location(i)==path)
    def plan(action,who=kai,**params):
        q=dict(action=action,who=who,**params)
        owners={mirror.clips[i][0]['key'] for i in params['items']} if action=='move' else {who}
        q['revisions']={key:mirror.folders[key]['folderRevision'] for key in owners}
        return svc.dispatch('folderPlan',q)
    def done(p):
        return svc.dispatch('folderConfirm',dict(token=p['token']))
    def move(paths,dest,allow=False):
        return plan('move',items=[ident(p) for p in paths],to=dest,allowCreate=allow)
    def media(action,**params):
        return svc.dispatch('mediaPlan',dict(action=action,**params))
    def confirm(p):
        return svc.dispatch('mediaConfirm',dict(token=p['token']))
    def files():
        return {p:line.sha(p) for p in root.rglob('*.mp3')}

    for n in ('','..','C:','\\server','A/Other','B\\Other','file:stream','_private','-other',
              ' Bad','Name.','Name ','COM1','NUL.txt','A?B','A<B','01 - scenes','x'*256):
        reject(lambda:plan('create',name=n))
    for bad in ('../..','Voice','_hidden',''):
        reject(lambda:plan('delete',folder=bad,to=''))
    pending=plan('create',empty,name='01 - 夜')
    assert not fresh.exists()
    result=done(pending)
    assert (fresh/'01 - 夜').is_dir() and not result['count']
    reject(lambda:done(pending))
    assert '01 - 夜' in drive_library.Mirror(activate=False).folders[empty]['subfolders']
    done(plan('rename',empty,folder='01 - 夜',name='夜の会話'))
    assert not (fresh/'01 - 夜').exists() and (fresh/'夜の会話').is_dir()
    done(plan('delete',empty,folder='夜の会話',to=''))
    assert fresh.is_dir() and not list(fresh.iterdir())
    print('PASS new Voice, empty folders, Unicode, cached folders, single-use plans and unsafe names')

    first=a/'01 - Scenes'/'Hello.mp3'
    second=a/'02 - Other'/'Hello.mp3'
    done(plan('create',name='Favorites'))
    rejected=move([first],'Favorites')
    with patch.object(export_folders.time,'monotonic',return_value=10**18):
        reject(lambda:done(rejected))
    reject(lambda:move([first,first],'Favorites'))
    reject(lambda:move([first],'../wrong',True))
    reject(lambda:move([first],str(b),True))
    reject(lambda:move([first,raw],'Favorites'),'Only Studio MP3s')
    reject(lambda:move([first],'01 - Scenes'),'already')
    assert first.is_file() and not list((a/'Favorites').iterdir())
    stale=move([first,second],'Favorites')
    (a/'Favorites'/'Hello.mp3').write_bytes(b'Unrelated')
    reject(lambda:done(stale))
    assert first.is_file() and second.is_file()
    result=done(move([first,second],'Favorites'))
    assert result['count']==2 and result['collisions']==2
    assert (a/'Favorites'/'Hello.mp3').read_bytes()==b'Unrelated'
    one=a/'Favorites'/'Hello (2).mp3'
    two=a/'Favorites'/'Hello (3).mp3'
    assert line.sha(one)==material['Morning'] and line.sha(two)==material['Evening']
    reject(lambda:plan('delete',folder='Favorites',to=''),'other files')
    (a/'Favorites'/'Hello.mp3').unlink()
    (a/'Favorites'/'Nested').mkdir()
    reject(lambda:plan('delete',folder='Favorites',to=''),'other files')
    (a/'Favorites'/'Nested').rmdir()
    print('PASS preflight cancellation, collisions within a batch and on disk, hidden audio and nested data protection')

    combined=move([a/'Main.mp3',b/'Main.mp3'],'Common',True)
    assert combined['created']==2 and not (a/'Common').exists()
    done(combined)
    assert line.sha(a/'Common'/'Main.mp3')==material['Today']
    assert line.sha(b/'Common'/'Main.mp3')==material['Tomorrow']
    assert mirror.clips[ident(b/'Common'/'Main.mp3')][0]['key']==other
    result=done(move([one,a/'Common'/'Main.mp3'],'Common'))
    assert result['skipped']==1 and result['count']==1
    moved=a/'Common'/one.name
    done(move([moved],'Favorites'))
    reject(lambda:plan('rename',folder='Favorites',name='Common'))
    done(plan('rename',folder='Favorites',name='FAVORITES'))
    assert 'FAVORITES' in mirror.folders[kai]['subfolders']
    done(plan('rename',folder='FAVORITES',name='Favorites'))
    print('PASS one destination per character, partial no-op, exact audio, captions and case-only rename')

    before=files()
    pending=move([one,two],'Temporary',True)
    real=export_folders.relocate
    def interrupt(src,*args):
        if src==two:raise PermissionError('Simulated busy file')
        real(src,*args)
    with patch.object(export_folders,'relocate',side_effect=interrupt):
        reject(lambda:done(pending))
    assert before==files() and not (a/'Temporary').exists()
    reject(lambda:done(pending))
    pending=plan('delete',folder='Favorites',to='')
    existing=a/'Favorites'
    extra=existing/'New work.txt'
    def arrive(src,*args):
        real(src,*args)
        if src==two:extra.write_text('Keep this')
    with patch.object(export_folders,'relocate',side_effect=arrive):
        reject(lambda:done(pending))
    assert files()==before and extra.read_text()=='Keep this'
    extra.unlink()
    print('PASS move rollback, removal rollback and protection for files added during the operation')

    pending=move([one],'Common')
    saved=(a/'Common').rename(a/'Parked')
    (a/'Common').mkdir()
    reject(lambda:done(pending))
    assert one.exists() and not list((a/'Common').iterdir())
    (a/'Common').rmdir()
    saved.rename(a/'Common')
    pending=plan('rename',folder='Favorites',name='Different')
    saved=existing.rename(a/'Parked')
    existing.mkdir()
    reject(lambda:done(pending))
    existing.rmdir()
    saved.rename(existing)
    pending=plan('delete',folder='Favorites',to='')
    changed=two.read_bytes()
    two.write_bytes(changed+b'!')
    reject(lambda:done(pending))
    assert one.exists() and two.read_bytes()==changed+b'!'
    two.write_bytes(changed)
    mirror.scan()
    print('PASS destination and source replacement, external edits and stale confirmation protection')

    ticket=confirm(media('trash',kind='drive',id=ident(one)))['change']['id']
    done(plan('rename',folder='Favorites',name='Renamed'))
    done(plan('create',name='Favorites'))
    restoration=media('restore',id=ticket)
    assert restoration['renamedFolders']==['Renamed'] and not restoration['restoreToVoice']
    confirm(restoration)
    assert line.sha(a/'Renamed'/one.name)==material['Morning'] and not list(existing.iterdir())
    ticket=confirm(media('trash',kind='drive',id=ident(a/'Renamed'/one.name)))['change']['id']
    done(plan('delete',folder='Renamed',to='01 - Scenes'))
    assert not (a/'Renamed').exists() and line.sha(a/'01 - Scenes'/two.name)==material['Evening']
    done(plan('create',name='Renamed'))
    restoration=media('restore',ids=[ticket])
    assert restoration['restoreToVoice']==1
    confirm(restoration)
    assert line.sha(a/one.name)==material['Morning'] and not list((a/'Renamed').iterdir())
    print('PASS Trash follows renamed folders and falls back to Voice only after a fresh plan')

    previous=files()
    done(plan('create',name='Large'))
    for i in range(105):shutil.copyfile(a/one.name,a/'Large'/f'{i:03} - Take.mp3')
    mirror.scan()
    tracks=sorted((a/'Large').glob('*.mp3'))
    ids=[k for k,(owner,t) in mirror.clips.items() if t.get('collection')=='Large']
    assert len(ids)==105
    result=done(plan('move',items=ids,to='Sorted',allowCreate=True))
    assert result['count']==105 and not list((a/'Large').iterdir())
    assert all(line.sha(a/'Sorted'/p.name)==material['Morning'] for p in tracks)
    assert all(line.sha(p)==h for p,h in previous.items())
    pending=plan('delete',folder='Large',to='')
    disconnected=root.rename(base/'Unavailable')
    mirror.scan()
    assert not mirror.folders[kai]['connected']
    reject(lambda:done(pending))
    reject(lambda:plan('create',name='Blocked'))
    assert not root.exists()
    disconnected.rename(root)
    mirror.scan()
    assert (a/'Large').is_dir() and not (a/'Blocked').exists()
    print('PASS 105 recordings, multiple pages, disconnect, offline cache and reconnect')


if __name__=='__main__':
    logs=Path(__file__).resolve().parents[1]/'logs'
    logs.mkdir(exist_ok=True)
    if logs.resolve()!=logs:raise RuntimeError('Expected a local log folder')
    session='session-'+secrets.token_hex(8)
    work=logs/session
    work.mkdir()
    os.environ['CU_STUDIO_CHECK']=session
    try:check(work)
    finally:
        if work.resolve()==work and work.parent==logs and work.name==session:shutil.rmtree(work)
