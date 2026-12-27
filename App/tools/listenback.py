"""Read back a local Studio take using offline Whisper. No accounts or network."""
import json, os, re, sys, unicodedata
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1',OMP_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1')
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
from faster_whisper import WhisperModel
from rapidfuzz.distance.Levenshtein import normalized_similarity
from pykakasi import kakasi
import line

language={'Japanese':'ja','English':'en','Chinese':'zh','Korean':'ko','French':'fr','Spanish':'es',
          'German':'de','Italian':'it','Portuguese':'pt','Russian':'ru'}
kana=kakasi()
# Normalise an integer before kana conversion so counters get the same reading
# in both transcriptions, e.g. 3分 and 三分. Keep serials and decimals literal.
def japanese_counts(s):
    digits='零一二三四五六七八九'
    def group(n):
        result=''
        for unit,word in ((1000,'千'),(100,'百'),(10,'十'),(1,'')):
            digit,n=divmod(n,unit)
            if digit:
                result+=('' if digit==1 and unit>1 else digits[digit])+word
        return result
    def replace(m):
        text=m[0]
        if len(text)>1 and text.startswith('0'):return text
        high,low=divmod(int(text),10000)
        return (group(high)+'万' if high else '')+group(low) or digits[0]
    return re.sub(r'(?<![a-z0-9])(?<![0-9][.,])[0-9]{1,8}(?![a-z0-9]|[.,][0-9])',replace,s)
def norm(s,lang):
    s=unicodedata.normalize('NFKC',s).casefold()
    if lang=='Japanese':
        s=japanese_counts(s)
        s=''.join(x['hira'] for x in kana.convert(s))
    return ''.join(c for c in s if c.isalnum() or c=='ー')
def main(job):
    src,settings,rows=line.job_details(job)
    live=set(line.active_indices(line.rec(job),line.target(job)))
    result=[]
    model=WhisperModel(str(line.root/'models/faster-whisper-medium'),device='cpu',compute_type='int8',cpu_threads=5,local_files_only=True)
    for i,row in enumerate(rows):
        if i not in live:
            result.append(None)
            continue
        print('Review',i+1,'of',len(rows),flush=True)
        samples,rate=sf.read(line.track_file(job,i,'wav'),dtype='float32')
        parts=row.get('parts') or [row]
        cuts=[]
        if len(parts)>1:
            levels=line.read(src/(line.ascii_id(row['id'])+'.levels.json'))
            cuts=levels.get('boundaries',[])
            if not (len(parts)<=5 and len(cuts)==len(parts)-1 and all(type(c)==int and 0<c<len(samples) for c in cuts)
                    and sorted(set(cuts))==cuts):
                raise ValueError('The language breaks do not match this recording.')
        texts=[];want=[];got=[]
        for part,clip in zip(parts,np.split(samples,cuts)):
            lang=part['lang']
            segments,_=model.transcribe(resample_poly(clip,16000,rate).astype(np.float32),language=language.get(lang),beam_size=5,
                                        temperature=0,condition_on_previous_text=False)
            text=''.join(seg.text for seg in segments).strip()
            texts.append(text)
            want.append(norm(part['text'],lang))
            got.append(norm(text,lang))
        heard=' '.join(texts)
        expected=row['text']
        match=round(100*normalized_similarity(''.join(want),''.join(got)))
        result.append(dict(title=settings['titles'][i],expected=expected,heard=heard,match=match))
    (src/'review.json').write_text(json.dumps(result,ensure_ascii=False,indent=1),encoding='utf8')
    print('Speech check ready.',flush=True)
if __name__=='__main__':main(sys.argv[1])
