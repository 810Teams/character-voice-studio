"""Create level-matched mono masters and browser previews from locally generated audio."""
import line
import numpy as np, soundfile as sf, json, subprocess, re, hashlib

def volume(w,sr):
    proc=subprocess.run([line.ffmpeg(),'-nostdin','-hide_banner','-f','f32le','-ar',str(sr),'-ac','1','-i','pipe:0','-af','ebur128=peak=true:framelog=verbose','-f','null','-'],input=w.astype('float32').tobytes(),capture_output=True,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    msg=proc.stderr.decode('utf8',errors='replace')
    return float(re.findall(r'I:\s*(-?[0-9.]+) LUFS',msg)[-1]),float(re.findall(r'Peak:\s*(-?[0-9.]+) dBFS',msg)[-1])
def trim_speech(x,sr,lead,tail):
    if x.ndim!=1 or not np.all(np.isfinite(x)):raise ValueError('Invalid speech waveform.')
    # Truncate long external dead air only. Keep breaths, phrasing and punctuation.
    h=sr//100
    blocks=x[:len(x)//h*h].reshape(-1,h)
    if not len(blocks):raise ValueError('The generated clip was too short to process.')
    rms=np.sqrt(np.mean(blocks**2,axis=1))
    good=np.flatnonzero(rms>max(.001,rms.max()*.004))
    if not len(good):raise ValueError('The clip was silent. Try changing the text or seed.')
    a=max(0,good[0]*h-h*8);b=min(len(x),good[-1]*h+h*12)
    w=x[a:b].copy()
    n=int(sr*.003)
    w[:n]*=np.linspace(0,1,n);w[-n:]*=np.linspace(1,0,n)
    left=max(0,int(sr*lead)-(good[0]*h-a))
    w=np.pad(w,(left,max(0,int(sr*tail)-(b-good[-1]*h))))
    return w,int(left-a)

def join_speech(clips,sr):
    """Balance changes of language and remember where to split the speech check."""
    waves=[];boundaries=[];frames=0
    for i,clip in enumerate(clips):
        w,_=trim_speech(np.asarray(clip,dtype='float64').reshape(-1),sr,.11,.24 if i==len(clips)-1 else .13)
        lufs,peak=volume(w,sr)
        gain=min(-19-lufs,-2.1-peak)
        waves.append(w*10**(gain/20))
        frames+=len(w)
        boundaries.append(frames)
    return np.concatenate(waves),boundaries[:-1]

def prepare(key,src,out):
    assert re.fullmatch('[A-Za-z0-9_-]+',key)
    x,sr=sf.read(src/(key+'.wav'))
    assert sr==24000 and x.ndim==1
    w,shift=trim_speech(x,sr,.11,.24)
    lufs,peak=volume(w,sr)
    gain=min(-19-lufs,-2.1-peak)
    w*=10**(gain/20)
    assert np.all(np.isfinite(w)) and np.max(np.abs(w))<.85
    dst=out/(key+'.wav')
    mp3=out/(key+'.mp3')
    sf.write(dst,w,sr,subtype='PCM_24')
    def encode(*filters):
        subprocess.run([line.ffmpeg(),'-loglevel','error','-nostdin','-y','-i',str(dst),*filters,
                        '-map_metadata','-1','-ar',str(sr),'-ac','1','-codec:a','libmp3lame','-b:a','128k',str(mp3)],
                       check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return sf.read(mp3)
    decoded,rate=encode()
    # Some FFmpeg 9.1 builds leave exactly 529 samples of decoder delay.
    # Compensate only with our own zero padding, re-encoding from the lossless master.
    if sr==rate and len(decoded)-len(w)==529 and not np.any(w[:529]) and np.max(np.abs(decoded[:529]))<.0001:
        decoded,rate=encode('-af','atrim=start_sample=529')
        if len(decoded)!=len(w) or not np.corrcoef(w,decoded)[0,1]>.97:
            raise ValueError('The MP3 did not align with the recorded audio.')
    if sr!=rate or abs(len(decoded)-len(w))>=sr*.02 or not np.max(np.abs(decoded))<.999:
        raise ValueError('The MP3 did not pass the duration and peak checks.')
    final,db=volume(w,sr)
    assert -24<final<-15 and db<-1.5,(key,final,db)
    # Downsample the displayed envelope from the actual mastered waveform.
    env=[float(np.max(np.abs(p))) for p in np.array_split(w,108)]
    result=dict(id=key,seconds=round(len(w)/sr,3),gain=round(gain,1),lufs=final,truePeak=db,mp3Peak=round(20*np.log10(np.max(np.abs(decoded))),1),bars=[int(100*(e/max(env))**.65) for e in env],checksum=hashlib.sha256(dst.read_bytes()).hexdigest())
    meta=src/(key+'.json')
    if meta.is_file():
        cuts=json.loads(meta.read_text(encoding='utf-8')).get('boundaries')
        if cuts:result['boundaries']=[p+shift for p in cuts]
    (out/(key+'.json')).write_text(json.dumps(result,indent=2))
    return result
