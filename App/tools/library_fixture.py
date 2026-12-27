"""Disposable diagnostic media. No speech generation, external writes or user workspaces."""
import shutil,subprocess
import voicebank
import line
from studio_paths import base,test

def tone(frequency=290):
    """A plain test tone. Checks do not depend on a user's samples or export files."""
    if not test or base==line.root:raise ValueError('Isolated checks only.')
    if frequency not in (290,378):raise ValueError('Use a diagnostic frequency.')
    path=base/('test.wav' if frequency==290 else 'second.wav')
    if not path.exists():
        import numpy as np
        x=np.arange(24000*5)/24000
        path.write_bytes(voicebank.wav_bytes((np.sin(2*np.pi*frequency*x)*3400).astype('<i2').tobytes()))
    return path


def make_mp3(path,number=0):
    subprocess.run([line.ffmpeg(),'-nostdin','-loglevel','error','-i',str(tone()),'-metadata','title=Fixture '+str(number),
                    '-codec:a','libmp3lame','-b:a','96k','-n',str(path)],check=True,env=line.environment(),
                    creationflags=subprocess.CREATE_NO_WINDOW)


def fake_take(engine='VoiceDesign',variants=3,lines='おかえり。',who='',voice='',title='At the door',tagged=False):
    if not test or base==line.root or not all(p.is_relative_to(base) for p in (line.runtime,line.output)):
        raise ValueError('Only available in the isolated studio check.')
    options=line.settings_for(engine,who if engine=='Base' else '',voice if engine=='Base' else '',
        'Japanese','A gentle conversational voice' if engine=='VoiceDesign' else '',lines,seed=72105,title=title,variants=variants)
    job=line.request(**options,testing=True)
    src,s,rows=line.job_details(job)
    output=line.target(job)
    output.mkdir(exist_ok=False,parents=True)
    tracks=[]
    for i,row in enumerate(rows):
        key=row['id']
        seconds=5
        shutil.copyfile(tone(),output/(key+'.wav'))
        make_mp3(output/(key+'.mp3'),i)
        if tagged:
            line.embed_export(output/(key+'.mp3'),who=who,title=title,text=lines,translation='',
                              level=dict(seconds=seconds,bars=[60]*108))
        shutil.copyfile(output/(key+'.wav'),src/(key+'.wav'))
        line.save(src/(key+'.json'),dict(engine=engine,input=row,seconds=seconds))
        line.save(src/(key+'.levels.json'),dict(seconds=seconds,bars=[60]*108))
        tracks.append(dict(key=key,mp3=line.sha(output/(key+'.mp3')),wav=line.sha(output/(key+'.wav')),
            seconds=seconds,seed=row['seed'],title=s['titles'][i],reference=row.get('ref_sha256',''),settings=row))
    line.save(output/'Take.cuvoice',dict(schema=2,job=job,options=options,revision=s['revision'],tracks=tracks))
    (output/'Dialogue.txt').write_text(lines,encoding='utf-8')
    (src/'render.log').write_text('Isolated UI test',encoding='utf8')
    return job

def test_mirror(empty=False):
    if not test or base==line.root:raise ValueError('Isolated checks only.')
    source=base/('empty' if empty else 'media-test-mirror')
    if not source.exists():
        source.mkdir()
        if not empty:
            parent=source/line.character('demo')['folder']/'Voice'
            parent.mkdir(parents=True)
            from PIL import Image
            Image.new('RGB',(64,64),(87,62,149)).save(parent.parent/'icon.png')
            (source/'(More)'/'Sample').mkdir(parents=True)
            make_mp3(parent/'01 - Morning.mp3',8)
            (parent/'01 - Scenes').mkdir()
            (parent/'10 - Evening').mkdir()
            evening=parent/'02 - Dialogue'/'02 - Evening.mp3'
            evening.parent.mkdir()
            make_mp3(evening,9)
            line.embed_export(evening,who='Demo',title='Evening',text='おかえり。',translation='Welcome back.',
                              level=dict(seconds=5,bars=[60]*108))
    return source
