"""Local reference transcription. A batch reuses one CPU model for independent WAV clips."""
import io,sys,json,os
os.environ.update(HF_HUB_OFFLINE='1',OMP_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1')
from pathlib import Path
from faster_whisper import WhisperModel
import soundfile as sf
from scipy.signal import resample_poly
from reference_audio import MAX_WAV

languages=dict(Japanese='ja',English='en',Chinese='zh',Korean='ko',French='fr',
               Spanish='es',German='de',Italian='it',Portuguese='pt',Russian='ru')

def transcribe(model,data,language):
    samples,sr=sf.read(io.BytesIO(data),dtype='float32')
    segments,info=model.transcribe(resample_poly(samples,16000,sr).astype('float32'),language=language,
                                    beam_size=5,temperature=0,condition_on_previous_text=False)
    return dict(text=''.join(s.text for s in segments).strip(),language=info.language)

def batch(model,language,stream):
    # The desktop sends a 4-byte length followed by a single prepared WAV.
    while header:=stream.read(4):
        size=int.from_bytes(header,'little')
        if len(header)!=4 or not 0<size<=MAX_WAV:raise ValueError('Invalid clip length.')
        data=stream.read(size)
        if len(data)!=size:raise EOFError('Incomplete clip.')
        try:
            result=transcribe(model,data,language)
        except (RuntimeError,ValueError,OSError):
            result=dict(error='Whisper could not read this clip. Try trimming it separately.')
        print(json.dumps(result),flush=True)

if __name__=='__main__':
    language=languages.get(sys.argv[1])
    model=WhisperModel(str(Path(__file__).resolve().parents[1]/'models/faster-whisper-medium'),
                       device='cpu',compute_type='int8',cpu_threads=5,local_files_only=True)
    if '--batch' in sys.argv:
        batch(model,language,sys.stdin.buffer)
    else:
        print(json.dumps(transcribe(model,sys.stdin.buffer.read(),language)))
