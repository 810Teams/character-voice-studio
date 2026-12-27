"""Exercise multi-file imports and long samples with an isolated throwaway library."""
from pathlib import Path
import os,sys,shutil,secrets,subprocess,threading

ROOT=Path(__file__).resolve().parents[1]
def check():
    from studio_paths import base,test
    if not test or base.parent!=ROOT/'logs' or not (base/'combine-check').exists():
        raise RuntimeError('Missing diagnostic folder')
    import line,voicebank as bank,work_transfer,library_fixture,studio_api
    import wave,io
    studio=studio_api.Studio(lambda msg:None)
    one,two=library_fixture.tone(),library_fixture.tone(378)
    def store(obj,name,text=''):
        return obj.store(dict(id=obj.id,name=name,mode='full' if text else 'vector',text=text,start=0,end=len(obj.raw)/48000))
    def reject(fn):
        try:fn()
        except ValueError:return
        raise AssertionError('Invalid selection accepted.')
    va=store(bank.Import(one),'Clip A','前半。')
    vb=store(bank.Import(two),'Clip B','後半。')
    entries=[dict(id=v['key'],wav=v['wav']) for v in (va,vb)]
    obj=bank.combine(entries[::-1],180)
    assert obj.words=='後半。\n前半。'
    assert obj.raw==bank.decode(two,0,5)+bytes(8640)+bank.decode(one,0,5)
    joined=store(obj,'Pair',obj.words)
    assert line.clone_info(joined['key'])==joined and joined['seconds']==10.18
    assert store(bank.combine(entries[::-1],180),'Pair 2')['duplicate']
    assert bank.combine([*entries,entries[0]],0).skipped==1
    assert not bank.combine([dict(entries[0],start=1),entries[1]]).words
    reject(lambda:bank.combine([entries[0],entries[0]]))
    reject(lambda:bank.combine([dict(entries[0],wav='0'*64),entries[1]]))
    reject(lambda:bank.combine([dict(entries[0],start=-1),entries[1]]))
    reject(lambda:bank.combine(entries,2001))
    reject(lambda:bank.combine([dict(entries[0],end=.6),dict(entries[1],end=.6)]))
    for v in (va,vb):assert v==line.clone_info(v['key'])
    print('PASS exact audio, ordered transcripts, trims, pauses, duplicates and source protection')
    mixed='[Chinese]你好！ [Japanese]こんにちは。'
    opts=dict(engine='Base',who='',voice=joined['key'],lang='Japanese',style='',lines='你好！ こんにちは。',seed=2147483647)
    for invalid in ('[Japanese]はい','[English]Hi.[unknown]Hi.', '[English][Japanese]はい', '[Japanese]ね。'*6):
        reject(lambda:line.settings_for(**opts,pronunciation=invalid))
    assert not line.language_parts('こんにちは。',123)
    j=line.request(**opts,pronunciation=mixed,testing=True,variants=2)
    folder,settings,commands=line.job_details(j)
    assert commands[0]['text']=='你好！こんにちは。' and settings['options']['pronunciation']==mixed
    assert commands[0]['parts']==[dict(lang='Chinese',text='你好！',seed=2147483647),dict(lang='Japanese',text='こんにちは。',seed=0)]
    assert [x['seed'] for x in commands[1]['parts']]==[0,1]
    import master, numpy as np
    raw=np.frombuffer(bank.decode(one,0,5),dtype='<i2').astype(float)/32768.
    audio,edges=master.join_speech([raw,raw*.2],24000)
    assert len(edges)==1 and abs(edges[0]-len(audio)//2)<24000//5
    v=[master.volume(x,24000)[0] for x in np.split(audio,edges)]
    assert all(abs(l+19)<.4 for l in v)
    print('PASS explicit language changes, settings, seed wraparound, breaks and matched levels')
    def tone_file(name,seconds,p=one):
        f=base/name
        data=bank.decode(p,0,5)
        with wave.open(str(f),'wb') as w:
            w.setparams((1,2,24000,0,'NONE',''))
            for _ in range(int(seconds//5)):w.writeframesraw(data)
            if seconds%5:w.writeframesraw(data[:round(48000*(seconds%5))])
        return f
    s1=tone_file('short.wav',1.6)
    s2=tone_file('short2.wav',1.8,two)
    many=[s1,s2,one,one,s2]
    def batch(paths):
        return studio.dispatch('import',{},[str(p) for p in paths])
    b=batch(many)
    assert len(b['parts'])==3 and not b['normal']['count']
    assert studio.dispatch('partAudio',dict(token=b['token'],item=b['parts'][1])).startswith('data:audio/wav')
    reject(lambda:studio.dispatch('combine',dict(token='stale',parts=b['parts'])))
    res=studio.dispatch('combine',dict(token=b['token'],parts=b['parts'][:2],pause=0))
    assert res['seconds']==3.4 and studio.batch and not res['text']
    assert not any(r['name']=='small pair' for r in bank.listed()[0])
    again=studio.dispatch('combine',dict(token=b['token'],parts=b['parts'][:2][::-1],pause=100))
    assert again['seconds']==3.5
    studio.dispatch('clone',dict(id=again['id'],mode='vector',start=0,end=3.5,name='small pair'))
    assert not studio.batch and not studio.source
    print('PASS sub-three-second inputs, duplicate filtering, preview and explicit save')
    files=[tone_file(f'{n}.wav',n) for n in (25,30,45,60,61,205)]
    b=batch(files);assert b['normal']['count']==6 and not b['long']
    r=studio.dispatch('importBatch',dict(token=b['token'],mode='vector'))
    assert r['saved']==6 and not r['trimmed']
    for v in bank.listed(True)[0]:
        assert bank.digest(bank.sample_audio(v['key'],v['wav']))==v['wav']
    obj=bank.Import(tone_file('max.wav',1800))
    assert not obj.more and len(obj.raw)==1800*48000
    full=store(obj,'30 minutes','あ'*2200)
    assert line.clone_info(full['key'])==full
    reject(lambda:bank.combine([dict(id=full['key'],wav=full['wav']),entries[1]]))
    assert bank.Import(tone_file('long.wav',1800.25)).more
    assert not bank.listed(True)[1]
    assert bank.Import(files[-1]).info()['audio'].startswith('data:audio/mpeg')
    # A 24-line job saves the reference words for each track. Exercise the
    # metadata size of a lengthy Japanese transcript without running Qwen.
    text='声の長いテスト。'*6000
    studio.edit_sample(dict(key=va['key'],name=va['name'],voiceText=text))
    many=library_fixture.fake_take('Base',1,'\n'.join(['おはよう。']*24),voice=va['key'])
    recipe=line.target(many)/'Take.cuvoice'
    assert 2*1024**2<recipe.stat().st_size<=line.MAX_RECIPE
    docs=[d for d in studio.library()['docs'] if d.get('job')==many]
    assert len(docs)==1 and docs[0]['count']==24 and not docs[0]['missingVoice']
    assert studio.dispatch('load',dict(id=docs[0]['id']))['options']['ref_text']==text
    assert line.recipe(recipe)['ref_text']==text
    print('PASS 24-line recording with a large Japanese transcript, library listing and replay settings')
    zip_path=base/'combine-test.zip'
    work_transfer.export_work(studio,zip_path)
    plan=studio.dispatch('inspectWork',{},str(zip_path))
    assert plan['skipped']==11+24 and not any(plan['counts'].values()) and not plan['conflicts']
    studio.dispatch('dropWork',dict(token=plan['token']))
    print('PASS 25/30/45/60/61/205 seconds, 30 minutes, over-limit handling and verified archive')

def main():
    if sys.argv[1:]==['isolated']:
        check()
        return
    logs=ROOT/'logs'
    logs.mkdir(exist_ok=True)
    if logs.resolve()!=logs:raise RuntimeError('Unsafe log directory')
    folder=logs/('session-'+secrets.token_hex(8))
    folder.mkdir()
    try:
        (folder/'combine-check').touch()
        subprocess.run([sys.executable,'-s','-B','-X','utf8',str(Path(__file__).resolve()),'isolated'],
                       env=dict(os.environ,CU_STUDIO_CHECK=folder.name),check=True)
    finally:
        if folder.parent==logs and folder.resolve()==folder and (folder/'combine-check').is_file():shutil.rmtree(folder)

if __name__=='__main__':main()
