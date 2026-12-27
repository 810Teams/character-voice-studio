"""Offline integration checks with disposable folders, generated tones and private ZIPs."""
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
LOGS=ROOT/'logs'


def expect_error(fn):
    try:fn()
    except (ValueError,OSError):return
    raise AssertionError('An invalid operation succeeded')


def check_folders(svc):
    import drive_library
    import line
    import library_fixture
    from studio_paths import base
    root=base/'Characters'
    extra=root/'(Other)'
    for name in ('日向','12','A (あ)','-skip','!skip','_skip','🌟 skip','(Misc)','(Other)/Hidden','(Other)/Only','(Other)/日向'):
        (root/name).mkdir(parents=True,exist_ok=True)
    roots=[str(root),str(extra)]
    skip=[str(extra/'Hidden')]
    first=svc.change_locations([roots[0]],[])
    assert {r['name'] for r in first['drive']['folders']}=={'12','日向','A'}
    svc.change_locations(roots,skip)
    assert not svc.settings()['firstRun']
    expect_error(lambda:svc.change_locations(roots*2,skip))
    expect_error(lambda:svc.change_locations(roots,[str(extra/'Hidden'/'Other')]))
    expect_error(lambda:svc.change_locations(roots+[str(base/'Missing')],skip))
    expect_error(lambda:svc.change_locations([str(root/'..'/'Output')],[]))
    assert svc.settings()['characterRoots']==roots
    assert [i['count'] for i in svc.mirror.listing()['locations']]==[3,2]
    twins=[c for c in svc.mirror.listing()['folders'] if c['name']=='日向']
    assert len({c['key'] for c in twins})==len({c['location'] for c in twins})==2
    for r in twins:
        assert line.voice_dir(r['key']).parent==Path(r['location'])/'日向'
    key=next(k for k,r in svc.mirror.folders.items() if r['folder']=='Only')
    folder=extra/'Only'
    (folder/'Voice').mkdir()
    shutil.copyfile(library_fixture.tone(),folder/'Voice'/'01.wav')
    svc.mirror.scan()
    ident=next(iter(svc.mirror.clips))
    assert svc.mirror.location(ident)==folder/'Voice'/'01.wav'
    folder.rename(extra/'Renamed')
    svc.mirror.scan()
    assert line.character_dir(key)==extra/'Renamed'
    (folder/'Voice').mkdir(parents=True)
    shutil.copyfile(library_fixture.tone(),folder/'Voice'/'01.wav')
    svc.mirror.scan()
    assert len(svc.mirror.clips)==2 and len(svc.mirror.folders)==6
    assert line.character_dir(key)==extra/'Renamed' and svc.mirror.location(ident).parent.parent==extra/'Renamed'
    extra.rename(root/'(Disconnected)')
    svc.mirror.scan()
    assert svc.mirror.offline==1 and svc.mirror.state=='ready' and len(svc.mirror.folders)==6
    assert not any(t['available'] for t in svc.mirror.listing()['tracks'])
    expect_error(lambda:svc.mirror.location(ident))
    expect_error(lambda:svc.mirror.root_for(key))
    from preferences import config
    assert config()['characterRoots']==roots and config()['excludedFolders']==skip
    cached=drive_library.Mirror(activate=False)
    assert len(cached.folders)==6 and cached.state=='cached'
    (root/'(Disconnected)').rename(extra)
    svc.mirror.scan()
    assert not svc.mirror.offline and svc.mirror.location(ident).is_file()
    print('PASS multi-location discovery, Unicode, exclusions, collisions, rename, offline and reconnect')


def check_collisions(svc):
    """Keep an old pairing when a new folder would have shared its Unicode-folded ID."""
    import drive_library as drive
    import library_fixture as fixture
    import line,voicebank,work_transfer
    from studio_paths import base
    root,other=base/'Strasse',base/'Straße'
    original=root/'Straße'
    def add(p):
        (p/'Voice').mkdir(parents=True)
        shutil.copyfile(fixture.tone(),p/'Voice'/'01.wav')
    add(original)
    # Seed a genuine v5 layout, without persisted IDs, before either new scan.
    legacy=drive.cache_for(root,legacy=True)
    legacy.mkdir(parents=True)
    old=dict(schema=5,root=str(root),time='2026-01-01T00:00:00',warnings=[],folders=[
        dict(folder=original.name,origin=original.name,identity=line.folder_identity(original),photo='',clips=[])])
    (legacy/'library.json').write_bytes(drive.encode(dict(data=old,checksum=drive.digest(drive.encode(old)))))
    who='local-'+drive.digest(drive.encode([str(root).casefold(),original.name.casefold()]))[:16]
    assert drive.new_key(root,'Strasse')==who!=drive.new_key(root,original.name)
    assert drive.Mirror(root,activate=False).folders[who]['folder']==original.name
    svc.change_locations([str(root)],[])
    assert line.character_dir(who)==original
    clip=next(iter(svc.mirror.clips))
    audio=fixture.tone().read_bytes()
    sample=voicebank.SampleIndex().save(audio,voicebank.analyze(audio[44:]),'cloned','Saved','おはよう。')
    svc.edit_sample(dict(key=sample['key'],name='Saved',who=who))
    job=fixture.fake_take('Base',1,'おはよう。',who=who,voice=sample['key'])
    protected={p:line.sha(p) for folder in (line.clones,line.output,line.runtime) for p in folder.rglob('*') if p.is_file()}

    # Excluding the original before its namesake arrives must not free the old ID.
    svc.change_locations([str(root)],[str(original)])
    for p in (root/'Strasse',root/'ﬂower',root/'flower',root/'日向',other/'日向'):add(p)
    svc.mirror.scan()
    assert who not in svc.mirror.folders
    expect_error(lambda:line.character_dir(who))
    svc.change_locations([str(other),str(root)],[])
    m=svc.mirror
    def bindings(mirror):
        return {key:(str(r['root']),r['folder']) for key,r in mirror.folders.items()}
    saved=bindings(m)
    assert len(saved)==len(set(saved.values()))==len(m.clips)==6 and not m.offline
    assert m.location(clip).parent.parent==original and line.character_dir(who)==original
    for ident,(r,track) in m.clips.items():
        assert m.location(ident)==r['root']/r['folder']/'Voice'/'01.wav'
    assert drive.cache_for(root)!=drive.cache_for(other)
    assert bindings(drive.Mirror(roots=[root,other],activate=False))==saved
    m.scan(force=True)
    assert bindings(m)==saved
    # Transfers must never substitute the folded namesake, even on an ID match.
    plan=work_transfer.Preview.__new__(work_transfer.Preview)
    plan.unmatched=set()
    plan.character_map={k:r['folder'] for k,r in m.folders.items()}
    twin=plan.pairing(who,'Strasse')
    assert twin and twin!=who and plan.pairing(twin,'Straße')==who
    assert plan.pairing('unknown','日向')==''
    del plan.character_map[who]
    assert plan.pairing(who,'Straße')==''
    assert plan.pairing('unknown','STRASSE')==twin

    renamed=root/'New spelling'
    original.rename(renamed)
    m.scan()
    assert m.location(clip).parent.parent==renamed and line.character_dir(who)==renamed
    assert line.character_dir(twin)==root/'Strasse'
    renamed.rename(other/renamed.name)
    m.scan()
    assert line.character_dir(who)==other/renamed.name
    (other/renamed.name).rename(renamed)
    m.scan()
    assert line.character_dir(who)==renamed
    add(original)
    m.scan()
    assert len(m.folders)==len(m.clips)==7 and line.character_dir(who)==renamed
    assert line.clone_info(sample['key'])['who']==line.rec(job)['options']['who']==who
    assert Path(svc.dispatch('destination',dict(job=job,who=who,indices=[0])))==renamed/'Voice'
    assert all(line.sha(p)==h for p,h in protected.items())
    print('PASS legacy ID migration, Unicode collisions, independent caches, exact export and transfer owners, preserved sample and take')


def check_collections(svc,path,command):
    import drive_library, line, library_fixture
    top=path.parent
    album=top/'01 - Morning'
    album.mkdir()
    nested=path.rename(album/path.name)
    # An untagged MP3, a hidden folder and a deeper copy must stay out.
    library_fixture.make_mp3(album/'Other.mp3')
    for parent in (top/'_Archive',album/'Archive'):
        parent.mkdir()
        shutil.copyfile(nested,parent/nested.name)
    svc.mirror.scan()
    def tracks():
        return {k:t for k,(owner,t) in svc.mirror.clips.items()
                if owner['key']==command['who'] and t['file'].lower().endswith('.mp3')}
    scoped=tracks()
    assert len(scoped)==1
    item=next(iter(scoped))
    assert scoped[item]['collection']==album.name and svc.mirror.location(item)==nested
    cached=drive_library.Mirror(activate=False)
    assert item in cached.clips and cached.state=='cached'
    expect_error(lambda:cached.location(item))
    assert Path(svc.dispatch('destination',command))==top
    assert svc.dispatch('publish',command)['skipped']==1 and not path.exists()
    shutil.copyfile(nested,path)
    svc.mirror.scan()
    assert len(tracks())==2 and svc.mirror.location(item)==nested
    root_item=next(k for k,t in tracks().items() if not t.get('collection'))
    assert svc.mirror.location(root_item)==path
    for name in ('..','../Other','_Other','Other/Child','D:',''):
        expect_error(lambda:drive_library.collection_dir(top,dict(scoped[item],collection=name)))
    rename=svc.dispatch('mediaPlan',dict(kind='drive',id=item,action='rename',name='New title'))
    svc.dispatch('mediaConfirm',dict(token=rename['token']))
    moved=album/'New title.mp3'
    assert moved.is_file() and not nested.exists() and path.is_file()
    old_id=next(k for k in tracks() if k!=root_item)
    remove=svc.dispatch('mediaPlan',dict(kind='drive',items=[dict(id=old_id)]))
    svc.dispatch('mediaConfirm',dict(token=remove['token']))
    assert not moved.exists() and path.is_file()
    ticket=next(t['id'] for t in svc.library()['mediaTrash'] if t['kind']=='drive')
    restore=svc.dispatch('mediaPlan',dict(action='restore',id=ticket))
    other=album.rename(top/'Elsewhere')
    album.mkdir()
    expect_error(lambda:svc.dispatch('mediaConfirm',dict(token=restore['token'])))
    assert not moved.exists() and not list(album.iterdir())
    album.rmdir()
    other.rename(album)
    restore=svc.dispatch('mediaPlan',dict(action='restore',id=ticket))
    svc.dispatch('mediaConfirm',dict(token=restore['token']))
    assert moved.read_bytes()==path.read_bytes() and svc.mirror.location(root_item)==path
    print('PASS tagged export subfolders, distinct duplicate names, offline cache, exact rename, trash, folder replacement and restore')


def check_export_destinations(svc,command):
    import line
    from studio_paths import base
    who=command['who']
    top=line.voice_dir(who)
    group=top/'02 - 朝'
    group.mkdir()
    (group/'05 - Kept.mp3').write_bytes(b'Untouched')
    other=base/'Characters'/'(Other)'/'Renamed Two'/'Voice'
    outside=base/'Characters backup'/'Copies'
    deep=group/'Subfolder'
    for p in (other,outside,deep):p.mkdir(parents=True)
    svc.mirror.scan()
    no_voice=next(k for k,r in svc.mirror.folders.items() if r['folder']=='12')
    preview=svc.dispatch('exportFolders',dict(who=no_voice))
    assert preview['selected']=='' and Path(preview['start'])==line.character_dir(no_voice)
    assert not line.voice_dir(no_voice).exists()
    info=svc.dispatch('exportFolders',command)
    assert info['options'][0]['kind']=='default' and Path(info['options'][0]['path'])==top
    assert {o['name'] for o in info['options'][1:]}=={'01 - Morning',group.name}
    key=next(item['key'] for item in info['options'] if item['name']==group.name)
    for invalid in ('../escape',str(outside),'not-offered'):
        expect_error(lambda:svc.dispatch('destination',dict(command,choice=invalid)))
    expect_error(lambda:svc.dispatch('destination',dict(command,who=no_voice,choice=key)))
    pick=dict(command,choice=key)
    pick['confirmed']=svc.dispatch('destination',pick)
    assert Path(pick['confirmed'])==group
    expect_error(lambda:svc.dispatch('publish',dict(pick,confirmed=str(outside))))
    assert len(list(group.iterdir()))==2 and not list(outside.iterdir())
    pick['confirmed']=svc.dispatch('destination',pick)
    added=svc.dispatch('publish',pick)['added']
    assert len(added)==1 and added[0].startswith('06 - ')
    fingerprint=line.rec(command['job'])['tracks'][0]['mp3']
    assert line.sha(group/added[0])==fingerprint and (group/'05 - Kept.mp3').read_bytes()==b'Untouched'
    expect_error(lambda:svc.dispatch('destination',pick))
    def choose(path,kind):
        picked=svc.dispatch('pickExportFolder',command,str(path))
        option=next(o for o in picked['options'] if o['key']==picked['selected'])
        assert option['kind']==kind and Path(option['path'])==path
        q=dict(command,choice=option['key'])
        q['confirmed']=svc.dispatch('destination',q)
        assert Path(q['confirmed'])==path
        return q
    assert svc.dispatch('publish',choose(group,'group'))['skipped']==1
    choose(top,'default')
    choose(deep,'unlisted')
    assert not list(deep.iterdir())
    expect_error(lambda:svc.dispatch('pickExportFolder',command,str(base.parent)))
    expect_error(lambda:svc.dispatch('pickExportFolder',command,str(base/'Missing destination')))
    stale=choose(group,'group')
    moved=group.rename(top/'Old')
    group.mkdir()
    expect_error(lambda:svc.dispatch('publish',stale))
    assert not list(group.iterdir()) and line.sha(moved/added[0])==fingerprint
    for path,kind in ((other,'other'),(base/'Characters'/'日向','other'),(outside,'external')):
        request=choose(path,kind)
        expect_error(lambda:svc.dispatch('publish',request))
        assert not list(path.iterdir())
        request=choose(path,kind)
        result=svc.dispatch('publish',dict(request,outsideConfirmed=True))
        assert len(result['added'])==1 and line.sha(path/result['added'][0])==fingerprint
        assert svc.dispatch('publish',dict(choose(path,kind),outsideConfirmed=True))['skipped']==1
    svc.mirror.scan()
    assert any(svc.mirror.location(k).parent==other for k in svc.mirror.clips)
    assert not any(svc.mirror.location(k).parent==outside for k in svc.mirror.clips)
    assert line.rec(command['job'])['options']['who']==who
    print('PASS Voice default, group numbering, per-folder duplicates, outside warnings, one-time choices, replacement and no reassignment')


def build(svc):
    import library_fixture as fixture
    import line,voicebank
    from studio_paths import base
    import studio_api
    assert svc.settings()['firstRun']
    check_folders(svc)
    who=next(k for k,r in svc.mirror.folders.items() if r['folder']=='Renamed')
    data=fixture.tone().read_bytes()
    a=voicebank.SampleIndex().save(data,voicebank.analyze(data[44:]),'cloned','Bright','テストです。')
    svc.edit_sample(dict(key=a['key'],name=a['name'],who=who,voiceText='おはよう。'))
    data=fixture.tone(378).read_bytes()
    voicebank.SampleIndex().save(data,voicebank.analyze(data[44:]),'designed','Warm','')
    job=fixture.fake_take('Base',1,'おはよう。',who=who,voice=a['key'],tagged=True)
    # Confirm and publish only to the second location, then verify independent restore.
    command=dict(job=job,who=who,indices=[0])
    dest=svc.dispatch('destination',command)
    assert Path(dest)==base/'Characters'/'(Other)'/'Renamed'/'Voice'
    expect_error(lambda:svc.dispatch('publish',dict(command,confirmed=str(base/'Characters'))))
    command['confirmed']=svc.dispatch('destination',command)
    result=svc.dispatch('publish',command)
    path=Path(dest)/result['added'][0]
    assert line.sha(path)==line.rec(job)['tracks'][0]['mp3']
    command['confirmed']=svc.dispatch('destination',command)
    assert svc.dispatch('publish',command)['skipped']==1
    svc.mirror.scan()
    item=next(k for k,(c,f) in svc.mirror.clips.items() if c['key']==who and f['file']==path.name)
    remove=svc.dispatch('mediaPlan',dict(kind='drive',id=item,action='trash'))
    svc.dispatch('mediaConfirm',dict(token=remove['token']))
    assert not path.exists()
    ticket=next(t['id'] for t in svc.library()['mediaTrash'] if t['kind']=='drive')
    restore=svc.dispatch('mediaPlan',dict(action='restore',ids=[ticket]))
    svc.dispatch('mediaConfirm',dict(token=restore['token']))
    assert path.exists() and line.sha(path)==line.rec(job)['tracks'][0]['mp3']
    print('PASS second-location confirmation, publish, duplicate prevention, delete and restore')
    check_collections(svc,path,command)
    check_export_destinations(svc,command)
    options=line.rec(job)['options']
    draft=line.drafts/'New scenes'/'朝.cuvoice'
    draft.parent.mkdir()
    line.save(draft,studio_api.draft_payload(options))
    svc.dispatch('workspace',dict(Record=dict(options,title='Work in progress')))
    svc.dispatch('state',dict(device='cpu',lastSample=a['key'],titles={'track/'+job+'/0':'First greeting'}))
    second=fixture.fake_take()
    # Retain two numbered readings so restoring cannot resurrect a deleted alternative.
    plan=svc.dispatch('mediaPlan',dict(action='trash',kind='recording',job=second,i=1))
    svc.dispatch('mediaConfirm',dict(token=plan['token']))
    assert line.active_indices(line.rec(second),line.target(second))==[0,2]
    outside=base/'Independent MP3s'
    outside.mkdir()
    choice=svc.dispatch('pickExportFolder',dict(who=who),str(outside))['selected']
    batch=dict(job=second,indices=[0,1,2],who=who,choice=choice,outsideConfirmed=True)
    batch['confirmed']=svc.dispatch('destination',batch)
    expect_error(lambda:svc.dispatch('publish',batch))
    assert not list(outside.iterdir())
    batch.update(indices=[0,2],choice=svc.dispatch('pickExportFolder',dict(who=who),str(outside))['selected'])
    batch['confirmed']=svc.dispatch('destination',batch)
    result=svc.dispatch('publish',batch)
    assert svc.saved_folder==outside and len(result['added'])==2 and not line.rec(second)['options']['who']
    assert [line.sha(outside/file) for file in result['added']]==[line.sha(line.track_file(second,i)) for i in (0,2)]
    print('PASS custom batch destination, removed reading protection, exact copies and no new pairing')
    dest=base/'work.zip'
    result=svc.dispatch('exportWork',{},dest)
    assert result['counts']==dict(samples=2,recordings=3,drafts=2)
    expect_error(lambda:svc.dispatch('exportWork',{},dest))
    with zipfile.ZipFile(dest) as z:
        assert z.testzip() is None
        for name in z.namelist():
            assert not name.endswith(('.log','.culibrary','.exe','.dll'))
            if name.endswith(('.cuvoice','.json','/draft','/json')):
                assert str(base).encode() not in z.read(name) and b'characterRoots' not in z.read(name)
    print('PASS private work export, two voice types, reference history, titles, partial takes and both draft types')


def damage(path,other,mode):
    with zipfile.ZipFile(path) as src,zipfile.ZipFile(other,'x') as dst:
        for name in src.namelist():
            data=src.read(name)
            if mode=='checksum' and name.endswith('/wav'):data=b'X'+data[1:]
            if name=='manifest.json' and mode in ('path','device','ads','slot'):
                m=json.loads(data)
                doc=next(i for i in m['items'] if i['kind']=='draft')
                if mode=='slot':doc['files']['../other']=doc['files'].pop('draft')
                else:doc['parts']={'path':['..','escape.cuvoice'],'device':['CON.cuvoice'],'ads':['other:part.cuvoice']}[mode]
                data=json.dumps(m).encode()
            dst.writestr(name,data)
        if mode=='extra':dst.writestr('../other','NO')


def restore(svc):
    from studio_paths import base
    import line,studio_api
    folder=base/'Different location'/'Renamed'
    folder.mkdir(parents=True)
    svc.change_locations([str(folder.parent)],[])
    who=next(iter(svc.mirror.folders))
    assert not studio_api.Studio(lambda msg:None).settings()['firstRun']
    local=dict(engine='VoiceDesign',lines='今日も。',who='',voice='',style='Warm',seed='45',
               lang='Japanese',title='Existing draft',translation='',caption='')
    svc.dispatch('workspace',dict(VoiceDesign=local))
    svc.dispatch('state',dict(device='cpu'))
    path=base/'work.zip'
    preview=lambda:svc.dispatch('inspectWork',{},path)
    commit=lambda token:svc.dispatch('importWork',dict(token=token))
    for mode in ('checksum','extra','path','device','ads','slot'):
        bad=base/(mode+'.zip')
        damage(path,bad,mode)
        expect_error(lambda:svc.dispatch('inspectWork',{},bad))
    assert not (base/'other').exists() and not list(line.clones.iterdir()) and not list(line.drafts.iterdir())
    plan=preview()
    expect_error(lambda:commit('expired'))
    svc.dispatch('dropWork',dict(token=plan['token']))
    assert not list(line.runtime.iterdir()) and not list(line.clones.iterdir())
    print('PASS corrupt, traversal, reserved filename, stream, unexpected member and stale preview checks')
    plan=preview()
    last=next(reversed(svc.transfer.files))
    last.parent.mkdir(parents=True,exist_ok=True)
    last.write_bytes(b'concurrent edit')
    expect_error(lambda:commit(plan['token']))
    assert last.read_bytes()==b'concurrent edit' and not list(line.clones.iterdir()) and not list(line.runtime.iterdir())
    last.unlink()
    assert not list((base/'.cache').glob('transfer-*'))
    print('PASS preview cancel, concurrent edit and import rollback')
    plan=preview()
    assert plan['counts']==dict(samples=2,recordings=3,drafts=2) and not plan['skipped'] and not plan['unmatched']
    result=commit(plan['token'])
    assert result['counts']==plan['counts']
    assert svc.memo==dict(VoiceDesign=local) and svc.state['device']=='cpu' and not svc.state.get('lastSample')
    assert not list(folder.iterdir())
    assert not result['library']['issues'] and len(result['library']['docs'])==4
    assert not result['library']['mediaTrash']
    assert set(a['kind'] for a in result['library']['clones'])=={'cloned','designed'}
    voice=next(c for c in result['library']['clones'] if c['kind']=='cloned')
    assert voice['who']==who and voice['voiceText']=='おはよう。' and voice['priorTextHashes']
    for d in result['library']['docs']:
        opened=svc.dispatch('load',dict(id=d['id']))
        if d['job']:
            take=opened['take']
            for track in take['tracks']:
                for ext in ('mp3','wav'):line.track_file(d['job'],track['index'],ext)
            if d['engine']=='Base':
                assert d['who']==who and not take['missingVoice'] and take['options']['seed']==72105
                assert svc.state['titles']['track/'+d['job']+'/0']=='First greeting'
            else:assert [r['index'] for r in take['tracks']]==[0,2]
        else:assert opened['options']['who']==who
    plan=preview()
    assert not any(plan['counts'].values()) and plan['skipped']==7 and not plan['conflicts']
    svc.edit_sample(dict(key=voice['key'],name='Edited',voiceText='Edited words',who=who))
    plan=preview()
    assert plan['conflicts'] and not any(plan['counts'].values()) and line.clone_info(voice['key'])['voiceText']=='Edited words'
    svc.dispatch('dropWork',dict(token=plan['token']))
    print('PASS restore in a new location, character mapping, playback, preserved current draft, repeated import and changed transcript')


def main():
    # Only private, freshly created check sessions may run the worker.
    if len(sys.argv)==2:
        from studio_paths import base,test
        if not test or base.parent!=LOGS or not (base/'check-work').is_file():raise RuntimeError('Missing diagnostic folder')
        import studio_api
        svc=studio_api.Studio(lambda msg:None)
        {'build':build,'restore':restore,'collisions':check_collisions}[sys.argv[1]](svc)
        return
    if len(sys.argv)!=1:raise ValueError('No arguments required')
    LOGS.mkdir(exist_ok=True)
    if LOGS.resolve()!=LOGS:raise RuntimeError('Unsafe log folder')
    folders=[]
    try:
        for mode in ('build','restore','collisions'):
            session='session-'+secrets.token_hex(8)
            folder=LOGS/session
            folder.mkdir()
            folders.append(folder)
            (folder/'check-work').touch()
            if mode=='restore':shutil.copyfile(folders[0]/'work.zip',folder/'work.zip')
            subprocess.run([sys.executable,'-s','-B','-X','utf8',str(Path(__file__).resolve()),mode],
                           env=dict(os.environ,CU_STUDIO_CHECK=session),check=True)
    finally:
        for folder in folders:
            if folder.parent==LOGS and folder.resolve()==folder and (folder/'check-work').is_file():shutil.rmtree(folder)


if __name__=='__main__':main()
