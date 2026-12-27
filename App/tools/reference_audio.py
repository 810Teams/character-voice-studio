"""Reference duration policy and bounded Qwen conditioning for very long samples."""
from pathlib import Path
import math
import wave

RATE=24000
MAX_SECONDS=30*60
MAX_WAV=MAX_SECONDS*RATE*2+4096
DIRECT_SECONDS=60
MAX_TEXT=60000
# A take stores its exact conditioning text on up to 24 tracks.
MAX_RECIPE=12*1024**2


def focus_for(path,words):
    """Align a short lead-in with the supplied transcript. Never guess words by duration."""
    import difflib
    import numpy as np
    import voicebank
    with wave.open(str(path),'rb') as f:
        if f.getnframes()<=RATE*DIRECT_SECONDS:return None
        if f.getnframes()>RATE*MAX_SECONDS or (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(1,2,RATE):
            raise ValueError('Use a mono Studio sample of 30 minutes or less.')
        raw=f.readframes(f.getnframes())
    audio=np.frombuffer(raw,dtype='<i2')
    # Find the first active phrase, then a pause near 24 seconds.
    peaks=np.max(np.abs(audio[:len(audio)//240*240].reshape(-1,240).astype('int32')),axis=1)
    active=peaks>max(90,.018*peaks.max())
    nonzero=np.flatnonzero(active)
    if not len(nonzero):raise ValueError('No clear speech detected. Trim this sample.')
    begin=max(0,int(nonzero[0])-15)
    lo,hi=begin+1300,min(begin+2950,len(active))
    end=hi
    if hi>lo+16:
        runs=np.flatnonzero(np.convolve(active[lo:hi].astype('int32'),np.ones(16,dtype='int32'),mode='valid')==0)+lo+8
        if len(runs):end=int(runs[np.argmin(abs(runs-begin-2400))])
    a,b=begin*240,end*240
    if b-a<2*RATE:raise ValueError('Too little clear speech. Trim this clip or choose Audio only.')
    clip=voicebank.wav_bytes(raw[a*2:b*2])
    heard=voicebank.ClipTranscriber().run(clip,'Auto').get('text','')
    def normalized(s):
        return ''.join(c.casefold() for c in s if c.isalnum())
    heard=normalized(heard)
    prefix=words[:2400]
    # Compare only to a prefix. Matching a later repeated sentence would pair
    # the wrong words with the lead-in. Retain user corrections and punctuation.
    target=normalized(prefix)
    match=difflib.SequenceMatcher(None,heard,target,autojunk=False)
    chunks=[block for block in match.get_matching_blocks() if block.size]
    covered=sum(x.size for x in chunks)
    if (len(heard)<2 or covered<.55*len(heard) or chunks[0].b>max(6,.23*len(heard))
            or chunks[-1].b+chunks[-1].size>1.55*len(heard)+5):
        raise ValueError('The opening words could not be aligned. Check the transcript, trim a shorter copy or choose Audio only.')
    n=chunks[-1].b+chunks[-1].size
    for i,ch in enumerate(prefix):
        if ch.isalnum():n-=len(ch.casefold())
        if n<=0:break
    stop=i+1
    while stop<len(prefix) and not prefix[stop].isalnum():stop+=1
    return [a,b,stop]


def make_prompt(tts,wav,rate,words,vector,short_tail=True,focus=None):
    """Keep the native path for <=60 s. Longer clips contribute speaker information throughout."""
    import numpy as np
    import torch
    if rate!=RATE or wav.ndim!=1 or not 0<len(wav)<=MAX_SECONDS*rate:
        raise ValueError('Invalid Studio reference audio.')
    def trim(x):
        if not short_tail:return x
        active=np.flatnonzero(np.abs(x)>max(.002,np.max(np.abs(x))*.012))
        if not len(active):raise ValueError('The reference has no speech.')
        return x[:active[-1]+int(rate*.075)]
    if len(wav)<=DIRECT_SECONDS*rate:
        return tts.create_voice_clone_prompt(ref_audio=(trim(wav),rate),ref_text=None if vector else words,x_vector_only_mode=vector)
    if not vector:
        if not isinstance(focus,list) or len(focus)!=3 or not all(type(v)==int for v in focus):
            raise ValueError('Missing text alignment for this long reference.')
        a,b,n=focus
        if not (0<=a<b<=len(wav) and b-a<=DIRECT_SECONDS*rate and 0<n<=min(len(words),2400)):
            raise ValueError('Invalid long sample alignment.')
        ref=tts.create_voice_clone_prompt(ref_audio=(trim(wav[a:b]),rate),ref_text=words[:n].strip(),x_vector_only_mode=False)
    # Equal-sized windows avoid a tiny final chunk getting disproportionate weight.
    # Use Qwen's own speaker encoder. The codec never processes the entire file at once.
    threshold=max(.002,float(np.max(np.abs(wav)))*.012)
    pooled=None
    weight=0
    windows=np.array_split(wav,math.ceil(len(wav)/(rate*25)))
    with torch.inference_mode():
        for i,x in enumerate(windows):
            active=np.flatnonzero(np.abs(x)>threshold)
            if len(active)<rate*.015:continue
            excerpt=x[max(0,active[0]-rate//10):active[-1]+rate//10]
            if len(excerpt)<rate*.4:continue
            if vector and not weight:
                ref=tts.create_voice_clone_prompt(ref_audio=(excerpt,rate),ref_text=None,x_vector_only_mode=True)
                emb=ref[0].ref_spk_embedding
            else:
                emb=tts.model.extract_speaker_embedding(audio=excerpt,sr=rate)
            w=min(1.,len(active)/(.06*len(x)))
            if pooled is None:pooled=torch.zeros_like(emb,dtype=torch.float32)
            pooled.add_(emb.float(),alpha=w)
            weight+=w
        if not weight:raise ValueError('There is too little clear speech in this sample.')
        item=ref[0]
        item.ref_spk_embedding=(pooled/weight).to(item.ref_spk_embedding.dtype)
    return ref
