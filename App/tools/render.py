"""Offline Qwen3-TTS renderer for original character voices. Run from this install's private environment."""
import os, pathlib, json, argparse, re, time, random, sys, hashlib
from studio_paths import runtime,clones
from line import reference_text_matches
from devices import verify_target
from reference_audio import make_prompt,MAX_WAV
root=pathlib.Path(__file__).resolve().parents[1]
os.chdir(root)
if '--cpu' in sys.argv:
    import psutil,threading
    os.environ['CUDA_VISIBLE_DEVICES']=''
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    def watch_memory():
        while True:
            time.sleep(.45)
            if psutil.virtual_memory().available<1800*1024**2:
                print('CPU memory reserve reached. Stop before the computer runs out of memory.',flush=True)
                os._exit(10)
    threading.Thread(target=watch_memory,daemon=True).start()
os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', HF_HOME=str(root/'.cache/huggingface'),TORCH_HOME=str(root/'.cache/torch'),TORCHINDUCTOR_CACHE_DIR=str(root/'.cache/torch-inductor'),NUMBA_CACHE_DIR=str(root/'.cache/numba'),CUDA_CACHE_PATH=str(root/'.cache/cuda'),GRADIO_ANALYTICS_ENABLED='False',PATH=str(root/'bin')+os.pathsep+os.environ['PATH'])
import numpy as np, torch, soundfile as sf
from qwen_tts import Qwen3TTSModel
def ident(s):
    if not re.fullmatch('[a-zA-Z0-9_-]{1,80}',s):raise ValueError('Expected a short ASCII id')
    return s
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('jobs',type=pathlib.Path)
    ap.add_argument('--engine',choices=['VoiceDesign','Base','CustomVoice'],default='VoiceDesign')
    ap.add_argument('--only',nargs='+')
    target=ap.add_mutually_exclusive_group()
    target.add_argument('--cpu',action='store_true',help='Use a lower-priority CPU worker')
    target.add_argument('--gpu-key',help='Verify the selected GPU before loading the model')
    ap.add_argument('--folder',type=ident,required=True)
    a=ap.parse_args()
    dest=runtime/a.folder
    dest.mkdir(exist_ok=True,parents=True)
    batch=json.loads(a.jobs.read_text(encoding='utf-8-sig'))
    if len(set(ident(row['id']) for row in batch))!=len(batch):raise ValueError('Duplicate take id')
    if a.only:
        batch=[row for row in batch if row['id'] in a.only]
        if not batch:raise ValueError('No matching lines')
    jobs=[]
    for row in batch:
        key=row['id']
        if (dest/(key+'.wav')).exists():
            meta=json.loads((dest/(key+'.json')).read_text(encoding='utf-8'))
            if meta['input']!=row or meta['engine']!=a.engine:raise ValueError('Keep existing take and specify a new id for '+key)
            continue
        jobs.append(row)
    print('New takes:',len(jobs),flush=True)
    if not jobs:return
    if not a.cpu:
        verify_target(torch.cuda,a.gpu_key)
        print(torch.cuda.get_device_name(),torch.__version__,flush=True)
        free,_=torch.cuda.mem_get_info()
        if free<6*1024**3:
            raise RuntimeError('Less than 6 GB of GPU memory is free. Try again after other GPU work finishes.')
    else:print('CPU · low priority',torch.__version__,flush=True)
    model=root/'models'/('Qwen3-TTS-12Hz-1.7B-'+a.engine)
    if not (model.parent/(model.name+'.revision.json')).is_file():raise FileNotFoundError('Model not verified')
    torch.set_num_threads(3 if a.cpu else 6)
    tts=Qwen3TTSModel.from_pretrained(str(model),device_map='cpu' if a.cpu else 'cuda:0',dtype=torch.bfloat16,attn_implementation='sdpa',local_files_only=True)
    refs={}
    for row in jobs:
        t=time.time(); key=ident(row['id'])
        print('Rendering',key,flush=True)
        arg=dict(text=row['text'],language=row.get('lang','Japanese'),max_new_tokens=row.get('limit',220),temperature=row.get('temp',.79),top_p=row.get('top_p',.96),top_k=45,subtalker_temperature=.83,subtalker_top_p=.97,repetition_penalty=1.055)
        if row.get('steady'):
            arg.update(temperature=.61,top_p=.91,top_k=36,subtalker_temperature=.68,subtalker_top_p=.93)
        seed=int(row['seed'])
        random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
        boundaries=[]
        if a.engine=='VoiceDesign':
            waves,sr=tts.generate_voice_design(instruct=row['style'],**arg)
        elif a.engine=='CustomVoice':
            waves,sr=tts.generate_custom_voice(speaker=row['speaker'],instruct=row.get('style',''),**arg)
        else:
            ref=ident(row['ref'])
            vector=bool(row.get('vector',False))
            bank=ident(row['bank'])
            if bank!='clones':raise ValueError('Invalid voice reference source')
            reference=(ref,bank,vector,bool(row.get('short_tail')),row.get('ref_sha256'),row.get('ref_text'),tuple(row.get('focus',[])))
            refdir=clones
            if reference not in refs:
                if not re.fullmatch('clone-[a-f0-9]{16}',ref):raise ValueError('Invalid sample name')
                meta=json.loads((refdir/(ref+'.json')).read_text(encoding='utf-8'))
                if meta['key']!=ref or meta['bank']!=bank or meta['wav']!=row['ref_sha256']:
                    raise ValueError('The selected sample changed.')
                if not vector and not row.get('ref_text'):raise ValueError('Missing reference transcript')
                source=refdir/(ref+'.wav')
                if (source.resolve()!=source or source.stat().st_size>MAX_WAV or hashlib.sha256(source.read_bytes()).hexdigest()!=row['ref_sha256']
                        or not reference_text_matches(row,meta)):
                    raise RuntimeError('The selected reference has changed. Restore the original reference before regenerating.')
                wav,rate=sf.read(source,dtype='float32')
                refs[reference]=make_prompt(tts,wav,rate,row.get('ref_text',''),vector,
                                            bool(row.get('short_tail')),row.get('focus'))
            # Apply each line's seed after speaker encoding, even if this is a
            # repeated reference. A saved line is independent of queue order.
            if row.get('steady'):
                random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
            def clone(options):
                return tts.generate_voice_clone(voice_clone_prompt=refs[reference],non_streaming_mode=row.get('full',True),**options)
            if row.get('parts'):
                from master import join_speech
                clips=[]
                for part in row['parts']:
                    value=part['seed']
                    random.seed(value);np.random.seed(value);torch.manual_seed(value)
                    words=part['text']
                    sound,sr=clone(dict(arg,text=words,language=part['lang'],max_new_tokens=min(1100,max(220,7*len(words)+64))))
                    if sr!=24000:raise ValueError('Expected 24 kHz audio for each language.')
                    clips.append(sound[0])
                combined,boundaries=join_speech(clips,sr)
                waves=[combined]
            else:
                waves,sr=clone(arg)
        wav=np.asarray(waves[0],dtype='float32').reshape(-1)
        if not np.all(np.isfinite(wav)) or np.max(np.abs(wav))<1e-4:raise ValueError('Invalid waveform')
        data=dict(input=row,engine=a.engine,device='cpu' if a.cpu else 'cuda',sample_rate=sr,seconds=round(len(wav)/sr,3),peak=round(float(np.abs(wav).max()),4),renderTime=round(time.time()-t,1),maxGB=0 if a.cpu else round(torch.cuda.max_memory_allocated()/1e9,2))
        if boundaries:data['boundaries']=boundaries
        (dest/(key+'.json')).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
        with (dest/(key+'.wav')).open('xb') as destfile:sf.write(destfile,wav,sr,subtype='FLOAT',format='WAV')
        print('OK',key,data['seconds'],'s, peak',data['peak'],'in',data['renderTime'],'s, peak GPU',data['maxGB'],'GB',flush=True)
if __name__=='__main__':main()
