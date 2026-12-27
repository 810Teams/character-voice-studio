"""Store Studio's text in a UTF-8 ID3v2.4 frame in the MP3. No extra files in the character folder."""
import hashlib, json, os, secrets
from pathlib import Path

def syncsize(i):
    if not 0 <= i < (1<<28):
        raise ValueError('Invalid frame size.')
    return bytes((i>>shift)&0x7f for shift in (21,14,7,0))

def audio_bytes(data):
    """Discard only the initial tag on a fresh FFmpeg export."""
    if data[:3]!=b'ID3':
        return data
    if len(data)<10 or data[3] not in (3,4) or data[5]!=0 or max(data[6:10])>127:
        raise ValueError('Unexpected export header.')
    n=0
    for b in data[6:10]:
        n=(n<<7)|b
    if n+10>=len(data):
        raise ValueError('Invalid ID3 length.')
    return data[n+10:]

def frame(kind,data):
    return kind+syncsize(len(data))+b'\0\0'+data

def title_frame(kind,s):
    return frame(kind,b'\3'+s.encode('utf8')+b'\0')

def tagged(data,*,who,title,text,translation,level,caption='',lang='Japanese',album='Voice Studio'):
    """Only called on new files produced by the local renderer."""
    sound=audio_bytes(data)
    if len(sound)<32 or sound[0]!=255 or sound[1]&224!=224:
        raise ValueError('Missing MP3 frames.')
    words=text.strip()[:1200]
    en=translation.strip()[:1200]
    first,second=(words,en) if lang!='English' else ('',words)
    if lang=='English' and en and en!=words:
        second+='\n'+en
    row=dict(ja=first,en=second,caption=caption.strip()[:260],bars=level['bars'],seconds=level['seconds'],
             audio=hashlib.sha256(sound).hexdigest())
    if len(row['bars'])!=108 or not all(type(x) is int and 0<=x<=100 for x in row['bars']):
        raise ValueError('Incomplete waveform.')
    payload=json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf8')
    if len(payload)>16000:
        raise ValueError('Shorten this caption.')
    tag=frame(b'TXXX',b'\3CUVOICE1\0'+payload+b'\0')
    tag+=title_frame(b'TIT2',title)
    if who:tag+=title_frame(b'TPE1',who)
    tag+=title_frame(b'TALB',album)
    langcode={'Japanese':b'jpn','English':b'eng','Chinese':b'zho','Spanish':b'spa','French':b'fra','Italian':b'ita','German':b'deu','Portuguese':b'por','Russian':b'rus','Korean':b'kor'}.get(lang,b'und')
    tag+=frame(b'USLT',b'\3'+langcode+b'\0'+words.encode('utf8')+b'\0')
    if en and langcode!=b'eng':
        tag+=frame(b'USLT',b'\3engTranslation\0'+en.encode('utf8')+b'\0')
    return b'ID3\4\0\0'+syncsize(len(tag))+tag+sound

def embed_export(mp3,**fields):
    p=Path(mp3)
    src=p.read_bytes()
    data=tagged(src,**fields)
    if audio_bytes(data)!=audio_bytes(src):
        raise ValueError('The audio changed when saving captions.')
    tmp=p.with_name('.'+p.stem+'-'+secrets.token_hex(5)+'.temp')
    with tmp.open('xb') as f:
        f.write(data)
    try:
        if src!=p.read_bytes():
            raise ValueError('Another program edited the export. Please make a new take.')
        os.replace(tmp,p)
    finally:
        tmp.unlink(missing_ok=True)
    return hashlib.sha256(data).hexdigest()


def read_script(data):
    """Read only the small, verified CUVOICE1 payload emitted by this studio."""
    if not data.startswith(b'ID3\x04\x00\x00') or len(data)<20:return {}
    def size(b):
        if len(b)!=4 or max(b)>127:raise ValueError()
        return (b[0]<<21)|(b[1]<<14)|(b[2]<<7)|b[3]
    try:
        end=10+size(data[6:10])
        if not 20<=end<=min(len(data)-1,65536):return {}
        pos=10
        row=None
        languages=dict(jpn='Japanese',eng='English',zho='Chinese',spa='Spanish',fra='French',
                       deu='German',ita='Italian',kor='Korean',por='Portuguese',rus='Russian',und='Auto')
        lang='Japanese'
        while pos+10<=end:
            kind=data[pos:pos+4]
            n=size(data[pos+4:pos+8])
            if pos+10+n>end or data[pos+8:pos+10]!=b'\0\0':return {}
            frame=data[pos+10:pos+10+n]
            pos+=10+n
            if kind==b'TXXX' and frame.startswith(b'\3CUVOICE1\0') and n<=16016:
                row=json.loads(frame[10:].rstrip(b'\0').decode('utf-8'))
            if kind==b'USLT' and len(frame)>=5 and frame[4]==0:
                lang=languages.get(frame[1:4].decode('ascii'),'Auto')
        if not isinstance(row,dict) or row.get('audio')!=hashlib.sha256(data[end:]).hexdigest():return {}
        def field(key,limit):
            v=row.get(key,'')
            if not isinstance(v,str) or len(v)>limit or '\0' in v:raise ValueError()
            return v.encode('utf8').decode('utf8')
        seconds=float(row['seconds'])
        if not 0<seconds<=43200:return {}
        ja,en=field('ja',1200),field('en',2401)
        words,translation=ja,en
        if lang=='English':
            words,_,translation=en.partition('\n')
        return dict(text=words,translation=translation,lang=lang,caption=field('caption',260),seconds=round(seconds,3))
    except (KeyError,ValueError,TypeError,OverflowError,RecursionError):
        return {}
