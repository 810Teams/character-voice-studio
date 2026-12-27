"""Local imports. Originals stay untouched. A saved WAV can gain a missing transcript."""
import base64, hashlib, io, os, re, tempfile, secrets, subprocess, threading, wave, json
from pathlib import Path
import line
from studio_paths import clones

from reference_audio import RATE, MAX_SECONDS, MAX_WAV, MAX_TEXT, DIRECT_SECONDS
WINDOW=MAX_SECONDS
MEDIA=line.audio_types|{'.mp4','.mkv','.mov','.wma','.aif','.aiff','.m4v'}
def wav_bytes(samples):
    b=io.BytesIO()
    with wave.open(b,'wb') as f:
        f.setparams((1,2,RATE,0,'NONE',''))
        f.writeframes(samples)
    return b.getvalue()

def audio_url(data,mime='audio/wav'):
    return 'data:'+mime+';base64,'+base64.b64encode(data).decode('ascii')

def analyze(raw):
    import numpy as np
    a=np.frombuffer(raw,dtype='<i2').astype(np.float32)/32768.
    if not len(a):raise ValueError('No audio in this selection.')
    peak=float(np.max(abs(a)))
    cuts=np.abs(a)>=0.998
    rms=np.sqrt(np.mean(a[:len(a)//240*240].reshape(-1,240)**2,axis=1))
    voiced=float(np.sum(rms>max(.001,peak*.025))*.01)
    errors=[]
    if peak<.002 or voiced<.4:errors.append('Almost no sound. Select a section with clear speech.')
    if len(a)<3*RATE or len(a)>MAX_SECONDS*RATE:errors.append('Select between 3 seconds and 30 minutes.')
    warnings=[]
    if len(a)>DIRECT_SECONDS*RATE:warnings.append('Long sample. Studio uses the voice throughout and matches the opening words for delivery.')
    if peak<.06:warnings.append('The recording is very quiet.')
    if float(np.mean(cuts))>.0005:warnings.append('Some peaks may be clipped.')
    if voiced<.25*len(a)/RATE:warnings.append('Long quiet passages. Try a tighter selection.')
    bars=np.maximum.reduceat(np.abs(a),np.linspace(0,len(a),108,endpoint=False).astype(int))
    return dict(seconds=round(len(a)/RATE,3),peak=float(round(20*np.log10(max(peak,.00001)),1)),
                bars=np.rint(100*(bars/max(peak,1e-6))**.7).astype(int).tolist(),
                errors=errors,warnings=warnings)


def decode(p,offset,limit):
    # Studio-format WAVs already contain the exact PCM needed by the model.
    if p.suffix.lower()=='.wav' and not offset:
        try:
            with wave.open(str(p),'rb') as f:
                if (f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getcomptype())==(1,2,RATE,'NONE'):
                    return f.readframes((limit+1)*RATE)
        except (wave.Error,EOFError):pass
    args=[line.ffmpeg(),'-v','error','-nostdin','-protocol_whitelist','file,pipe',
          '-format_whitelist','wav,mp3,ogg,flac,aac,asf,aiff,mov,matroska,webm,mov,mp4,m4a,3gp,3g2,mj2',
          '-ss',str(float(offset)),'-i',str(p.resolve()),'-map','0:a:0','-vn','-sn','-dn',
          '-t',str(limit+1),'-ar',str(RATE),'-ac','1','-f','s16le','pipe:1']
    proc=subprocess.run(args,capture_output=True,timeout=45,env=line.environment(),
                        creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode or not proc.stdout:
        raise ValueError('Could not decode this section. Try another starting point or an audio file with a clear speaker.')
    return proc.stdout


def long_preview(data):
    # Keep the UI message small. The saved WAV and all Whisper/Qwen paths remain lossless.
    if len(data)<=180*RATE*2+44:return audio_url(data)
    proc=subprocess.run([line.ffmpeg(),'-v','error','-nostdin','-f','wav','-i','pipe:0',
                         '-b:a','64k','-c:a','libmp3lame','-f','mp3','pipe:1'],input=data,
                        capture_output=True,timeout=120,env=line.environment(),creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode or not proc.stdout:raise ValueError('Could not prepare the long audio preview.')
    return audio_url(proc.stdout,'audio/mpeg')


def source_file(path):
    p=Path(path)
    if not p.is_file() or p.suffix.lower() not in MEDIA or p.is_symlink() or p.is_junction():
        raise ValueError('Choose a local audio or video file, such as a WAV, MP3 or MP4.')
    return p


def read_external(path,index,limit=WINDOW,*,part=False):
    """Return an Import or the verified match. Original-file hashes only index complete, uncut clips."""
    p=source_file(path)
    before=p.stat()
    # Never require a full read of a large video for this shortcut.
    raw_key=line.sha(p) if before.st_size<=16*1024**2 else ''
    key=index.sources.get(raw_key,raw_key)
    if key:
        match=index.match(key)
        if match:return None,key,match
    source=Import(p,limit=limit,minimum=.15 if part else 3)
    after=p.stat()
    if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
        raise ValueError('This file changed during import. Select it again.')
    if not source.more and len(source.raw)<=MAX_SECONDS*RATE*2:
        source.file_hash=raw_key
        if limit==WINDOW:
            key=digest(wav_bytes(source.raw))
            match=index.match(key)
            if match:return None,key,match
    return source,None,None

def transcription_command(lang):
    if lang not in line.languages:raise ValueError('Choose the language spoken in the sample.')
    return [str(line.review_python),'-s','-B','-X','utf8',str(Path(__file__).with_name('transcribe.py')),lang]


def reference_text(mode,text,*,manual=False):
    if mode=='vector':return ''
    if mode!='full':raise ValueError('Choose how to clone this voice.')
    text=text.strip() if manual else ' '.join(text.split())
    if len(text)>MAX_TEXT or '\0' in text:raise ValueError('Use a shorter transcript.')
    if not any(c.isalnum() for c in text):raise ValueError('Enter the words in the clip or choose Audio only.')
    return text


def sample_audio(key,expected):
    """Read the exact stored waveform that the user selected, without decoding it again."""
    path=line.scope(clones/(key+'.wav'),clones,False)
    if not 1000<path.stat().st_size<=MAX_WAV:raise ValueError('Invalid sample length.')
    data=path.read_bytes()
    if digest(data)!=expected:raise ValueError('The saved audio changed. Reopen this sample.')
    return data


class ClipTranscriber:
    """One offline draft. Interrupting it leaves the sample and all editor fields alone."""
    def __init__(self):
        self.process=None
        self.cancelled=False

    def cancel(self):
        self.cancelled=True
        p=self.process
        if p is not None and p.poll() is None:p.kill()

    def run(self,data,language):
        cmd=transcription_command(language)
        if self.cancelled:return dict(cancelled=True)
        try:
            with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                    env=line.environment(),creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS) as p:
                self.process=p
                try:
                    if self.cancelled:p.kill()
                    output,_=p.communicate(input=data,timeout=max(240,len(data)//12000))
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.communicate()
                    raise RuntimeError('Whisper timed out. Try again or enter the words yourself.') from None
                finally:
                    self.process=None
            if self.cancelled:return dict(cancelled=True)
            if p.returncode:raise ValueError()
            result=json.loads(output)
            if not isinstance(result,dict) or not isinstance(result.get('text'),str):raise ValueError()
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            if self.cancelled:return dict(cancelled=True)
            raise RuntimeError('Whisper could not transcribe this clip. Try again or enter the words yourself.') from exc
        text=result['text'].strip()
        if not any(c.isalnum() for c in text):text=''
        if len(text)>MAX_TEXT or '\0' in text:raise ValueError('Whisper returned too much text. Check the reference language.')
        return dict(text=text,language=str(result.get('language') or language))


class BatchTranscriber:
    """One lazy, local Whisper process. Only confirmed, unique clips reach it."""
    def __init__(self,language):
        self.cmd=transcription_command(language)+['--batch']
        self.process=None

    def transcribe(self,data):
        try:
            if self.process is None:
                self.process=subprocess.Popen(self.cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                    env=line.environment(),creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
            p=self.process
            timer=threading.Timer(max(240,len(data)//12000),p.kill)
            timer.daemon=True
            timer.start()
            try:
                p.stdin.write(len(data).to_bytes(4,'little'))
                p.stdin.write(data)
                p.stdin.flush()
                result=json.loads(p.stdout.readline(MAX_TEXT*12+1024))
            finally:
                timer.cancel()
            if not isinstance(result,dict) or not isinstance(result.get('text',''),str):raise ValueError()
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            raise RuntimeError('Local Whisper stopped or could not start. Retry the unfinished samples.') from exc
        if result.get('error'):raise ValueError(result['error'])
        text=result.get('text','')
        if not any(c.isalnum() for c in text):
            raise ValueError('No words detected. Check the reference language or try a clearer section.')
        return reference_text('full',text)

    def close(self):
        p=self.process
        if p is None:return
        try:
            try:p.stdin.close()
            except OSError:pass
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        finally:
            p.stdout.close()
            self.process=None


class Import:
    def __init__(self,path,offset=0,limit=WINDOW,minimum=3):
        p=source_file(path)
        if not 0<=float(offset)<=43200:raise ValueError('Enter a valid start in seconds.')
        raw=decode(p,offset,limit)
        self.more=len(raw)>limit*2*RATE
        self.raw=raw[:limit*2*RATE]
        self.file_hash=''
        if len(self.raw)<minimum*2*RATE:raise ValueError('Choose a clip at least three seconds long.' if minimum==3 else 'Too little audio to combine.')
        self.path=p
        self.kind='cloned'
        self.external=True
        self.suggested=''
        self.offset=offset
        self.id=secrets.token_hex(8)

    def info(self):
        import numpy as np
        a=np.abs(np.frombuffer(self.raw,dtype='<i2').astype(np.float32))
        bars=np.maximum.reduceat(a,np.linspace(0,len(a),720,endpoint=False).astype(int))
        return dict(name=self.path.name,id=self.id,seconds=len(a)/RATE,more=self.more,offset=self.offset,
                    audio=long_preview(wav_bytes(self.raw)),bars=np.rint(100*(bars/max(1,float(bars.max())))**.7).astype(int).tolist())

    def clip(self,params):
        if params['id']!=self.id:raise ValueError('Please choose the reference again.')
        a=round(float(params['start'])*RATE)
        b=round(float(params['end'])*RATE)
        if not 0<=a<b<=len(self.raw)//2+12 or b-a<2400:
            raise ValueError('Select the part you want to keep.')
        return self.raw[a*2:b*2]

    def selected(self,params):
        data=self.clip(params)
        status=analyze(data)
        if status['errors']:raise ValueError(' '.join(status['errors']))
        return wav_bytes(data),status

    def transcribe(self,params):
        data,_=self.selected(params)
        return ClipTranscriber().run(data,params.get('language','Auto'))

    def store(self,params):
        data,status=self.selected(params)
        index=SampleIndex()
        if self.external:
            match=index.match(digest(data))
            if match:return dict(duplicate=True,name=self.path.name,match=match)
        name=' '.join(params['name'].split())
        text=reference_text(params['mode'],params.get('text',''))
        if not name or len(name)>64 or '\0' in name:raise ValueError('Name this voice in 64 characters or less.')
        complete=self.external and not self.offset and not self.more and len(self.clip(params))==len(self.raw)
        return index.save(data,status,self.kind,name,text,self.file_hash if complete else '')

def listed(verify=False):
    # Read the small catalogs only. Playback, render, delete and the full check verify audio digests.
    rows=[];bad=[]
    for p in clones.glob('clone-*.json'):
        try:
            if not re.fullmatch(r'clone-[a-f0-9]{16}',p.stem):raise ValueError()
            info=line.clone_info(p.stem) if verify else line.read(line.scope(p,clones,False))
            audio=line.scope(p.with_suffix('.wav'),clones,False)
            if (info['key']!=p.stem or info['bank']!='clones' or not info['name'].strip()
                or not re.fullmatch(r'[0-9a-f]{64}',info['wav']) or not isinstance(info['voiceText'],str)
                or info['kind'] not in ('cloned','designed') or not 2.99<=info['seconds']<=MAX_SECONDS
                or not audio.is_file() or not 1000<audio.stat().st_size<=MAX_WAV):raise ValueError()
            rows.append(info)
        except (KeyError,ValueError,TypeError,AttributeError,OSError):bad.append(p.name)
    return sorted(rows,key=lambda x:(x.get('created',''),x['name']),reverse=True),bad


def digest(data):
    return hashlib.sha256(data).hexdigest()


class SampleIndex:
    """Match the normalized audio, including samples renamed in Studio."""
    def __init__(self):
        self.names=set()
        self.audio={}
        self.sources={}
        for item in listed()[0]:
            self.names.add(line.norm(item['name']))
            source=item.get('sourceSha256')
            if isinstance(source,str) and re.fullmatch(r'[0-9a-f]{64}',source):self.sources[source]=item['wav']
            self.audio.setdefault(item['wav'],[]).append(item['key'])

    def match(self,fingerprint):
        for key in self.audio.get(fingerprint,()):
            try:
                item=line.clone_info(key)
                if item['wav']==fingerprint:return item['name']
            except (OSError,ValueError,KeyError):continue
        return None

    def available(self,stem):
        stem=' '.join(stem.split())[:64].strip() or 'Voice'
        name=stem
        j=1
        while line.norm(name) in self.names:
            j+=1
            suffix=f' ({j})'
            name=stem[:64-len(suffix)].rstrip()+suffix
        return name

    def save(self,data,status,kind,name,text,source_key=''):
        if line.norm(name) in self.names:
            raise ValueError('That voice name is taken. Add a detail such as “soft” or “bright”.')
        clones.mkdir(parents=True,exist_ok=True)
        key='clone-'+secrets.token_hex(8)
        dst=line.scope(clones/(key+'.wav'),clones)
        with dst.open('xb') as f:f.write(data)
        try:
            fingerprint=digest(data)
            if line.sha(dst)!=fingerprint:raise OSError('Could not verify the saved audio.')
            meta=dict(key=key,bank='clones',kind=kind,name=name,who='',wav=fingerprint,voiceText=text,
                      seconds=status['seconds'],bars=status['bars'],created=line.dt.datetime.now().isoformat(timespec='seconds'))
            if source_key:meta['sourceSha256']=source_key
            line.save(clones/(key+'.json'),meta)
        except Exception:
            dst.unlink(missing_ok=True)
            raise
        self.names.add(line.norm(name))
        self.audio.setdefault(fingerprint,[]).append(key)
        return meta


def load_part(row,batch=None):
    key=row.get('id')
    if batch:return batch.part(key)
    v=line.clone_info(key)
    if v['wav']!=row.get('wav') or v['voiceText']!=row.get('text',v['voiceText']):
        raise ValueError('One of the samples changed. Reopen Combine.')
    return sample_audio(key,v['wav']),v['voiceText']


def combine(parts,gap_ms=180,batch=None):
    """Join only authorized, confirmed PCM. Never depend on source paths after saving."""
    if not isinstance(parts,list) or not 2<=len(parts)<=4096:
        raise ValueError('Select at least two different clips to combine.')
    if type(gap_ms)!=int or not 0<=gap_ms<=2000:raise ValueError('Use a pause of 0 to 2 seconds.')
    pause=bytes(round(RATE*gap_ms/1000)*2)
    buf=io.BytesIO()
    texts=[];seen=set();skipped=0
    for row in parts:
        data,text=load_part(row,batch)
        with wave.open(io.BytesIO(data),'rb') as w:
            if (w.getframerate(),w.getnchannels(),w.getsampwidth())!=(RATE,1,2):raise ValueError('Invalid reference format.')
            frames=w.getnframes()
            a=round(float(row.get('start',0))*RATE)
            b=frames if row.get('end') is None else round(float(row['end'])*RATE)
            if abs(b-frames)<=12:b=frames
            if not 0<=a<b<=frames or b-a<round(RATE*.15):raise ValueError('Keep at least 0.15 seconds of each clip.')
            w.setpos(a)
            raw=w.readframes(b-a)
            if len(raw)!=(b-a)*2:raise ValueError('An audio clip is incomplete.')
        fingerprint=digest(raw)
        if fingerprint in seen:
            skipped+=1
            continue
        if buf.tell()+len(raw)+(len(pause) if seen else 0)>MAX_SECONDS*RATE*2:
            raise ValueError('The combined duration exceeds 30 minutes. Trim or remove a clip.')
        if seen:buf.write(pause)
        seen.add(fingerprint)
        buf.write(raw)
        texts.append(text.strip() if not a and b==frames else '')
    if len(seen)<2:raise ValueError('Duplicate audio was skipped. Select two different clips.')
    if buf.tell()<3*RATE*2:raise ValueError('Use at least 3 seconds of combined audio.')
    obj=Import.__new__(Import)
    obj.path=Path('Combined sample.wav')
    obj.raw=buf.getvalue()
    obj.id=secrets.token_hex(8);obj.kind='cloned'
    obj.external=True;obj.file_hash='';obj.offset=0;obj.more=False
    obj.suggested=SampleIndex().available('Combined sample')
    obj.count=len(seen)
    obj.skipped=skipped
    obj.words='\n'.join(texts) if all(texts) else ''
    if len(obj.words)>MAX_TEXT:obj.words=''
    return obj


class ImportBatch:
    """Decode once, before confirmation. Keep only unique candidates in a bounded temporary buffer."""
    def __init__(self):
        self.token=secrets.token_hex(12)
        self.rows=[]
        self.audio={}
        self.buffer=tempfile.SpooledTemporaryFile(max_size=8*1024**2,dir=line.base)
        self.existing={}
        self.parts={}
        self.stored={}

    def close(self):
        self.buffer.close()

    def check(self,paths,notify,cancel):
        index=SampleIndex()
        for n,p in enumerate(paths,1):
            if cancel.is_set():return None
            notify(dict(progress=f'Checking {n} of {len(paths)} · {p.name}'))
            row={'name':p.name}
            self.rows.append(row)
            try:
                source,prior,match=read_external(p,index,limit=MAX_SECONDS,part=True)
                if match:
                    self.existing[prior]=match
                    existing=next((v for v in index.audio[prior] if line.clone_info(v)['wav']==prior),None)
                    if not existing:raise ValueError('A matching sample changed. Please choose the files again.')
                    info=line.clone_info(existing)
                    row.update(key=prior,long=False)
                    self.stored[prior]=existing
                    self.parts.setdefault(prior,dict(id=prior,name=p.name,seconds=info['seconds'],hasText=bool(info['voiceText'])))
                    continue
                data=wav_bytes(source.raw)
                status=analyze(source.raw)
                if status['errors']:
                    if len(source.raw)<3*RATE*2 and status['peak']>-54:
                        row['issue']='Shorter than 3 seconds. Combine it with other clips.'
                    else:raise ValueError(' '.join(status['errors']))
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                row['issue']=str(exc)[:240]
                continue
            key=digest(data)
            row.update(key=key,long=source.more)
            if key in self.audio or key in self.existing:continue
            match=index.match(key)
            if match:
                self.existing[key]=match
                continue
            if not source.more:
                self.parts.setdefault(key,dict(id=key,name=p.name,seconds=len(source.raw)/(2*RATE),hasText=False))
            pos=self.buffer.tell()
            self.buffer.write(data)
            self.audio[key]=(pos,len(data),status,source.file_hash)
        if cancel.is_set():return None
        report=dict(batch=True,token=self.token,total=len(paths),long=sum(bool(r.get('long')) for r in self.rows),
                    normal=self.plan(False)[1],parts=list(self.parts.values()))
        if report['long']:report['trim']=self.plan(True)[1]
        return report

    def part(self,key):
        if key not in self.parts:raise ValueError('Choose a clip from this import.')
        if key in self.stored:
            info=line.clone_info(self.stored[key])
            return sample_audio(info['key'],key),info['voiceText']
        pos,length,_,_=self.audio[key]
        self.buffer.seek(pos)
        data=self.buffer.read(length)
        if len(data)!=length or digest(data)!=key:raise ValueError('The prepared audio changed. Import the files again.')
        return data,''

    def plan(self,trim):
        ready=[];duplicates=[];skipped=[];seen={}
        for row in self.rows:
            title=row['name']
            if 'issue' in row:
                skipped.append([title,row['issue']])
                continue
            if row['long'] and not trim:
                skipped.append([title,'Longer than 30 minutes. Import separately to choose a section.'])
                continue
            key=row['key']
            if key in self.existing:
                duplicates.append([title,'Already saved as “'+self.existing[key]+'”'])
            elif key in seen:
                reason='Same audio as an earlier file in this selection' if title==seen[key] else 'Same audio as “'+seen[key]+'” in this selection'
                duplicates.append([title,reason])
            else:
                seen[key]=title
                ready.append(row)
        return ready,dict(count=len(ready),duplicates=duplicates,skipped=skipped)

    def save(self,trim,notify,cancel,mode='vector',language='Japanese'):
        if mode not in ('full','vector'):raise ValueError('Choose how to clone these voices.')
        ready,report=self.plan(trim)
        index=SampleIndex()
        worker=BatchTranscriber(language) if mode=='full' else None
        saved=0;trimmed=[];remaining=0;issue=''
        action='Transcribing' if worker else 'Importing'
        try:
            for i,row in enumerate(ready):
                if cancel.is_set():
                    remaining=len(ready)-i
                    break
                title=row['name']
                try:
                    key=row['key']
                    match=index.match(key)
                    if match:
                        report['duplicates'].append([title,'Already saved as “'+match+'”'])
                        continue
                    notify(dict(progress=f'{action} {i+1} of {len(ready)} · {title}'))
                    pos,length,status,source_key=self.audio[key]
                    self.buffer.seek(pos)
                    data=self.buffer.read(length)
                    if digest(data)!=key:raise OSError('Could not verify the prepared sample.')
                    text=worker.transcribe(data) if worker else ''
                    index.save(data,status,'cloned',index.available(Path(title).stem),text,source_key)
                    if row['long']:trimmed.append(title)
                    saved+=1
                except RuntimeError as exc:
                    issue=str(exc)[:240]
                    remaining=len(ready)-i
                    break
                except (OSError,ValueError) as exc:
                    report['skipped'].append([title,str(exc)[:240]])
        finally:
            if worker:worker.close()
        return dict(saved=saved,trimmed=trimmed,duplicates=report['duplicates'],skipped=report['skipped'],
                    remaining=remaining,issue=issue)
