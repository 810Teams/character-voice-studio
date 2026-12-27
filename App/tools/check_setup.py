"""Read-only offline installation and cast verification. Run with the studio Python."""
from pathlib import Path
import argparse,collections,hashlib,json,os,shutil,sys,subprocess
import line
root=line.root
def require(cond,msg):
    if not cond:raise RuntimeError(str(msg))
def check_models():
    from fetch_models import REVISIONS, PINS, details, APP
    for entry in PINS:
        _, marker, expected = details(APP, entry)
        require(line.read(marker)==expected,'Model manifest changed. Open Voice Studio to check your files.')
    count=0
    for repo,revision in REVISIONS.items():
        name=repo.split('/')[-1]
        manifest=line.read(root/'models'/(name+'.revision.json'))
        require(manifest['revision']==revision and manifest['repo']==repo and manifest['files'],'Model revision mismatch for '+name)
        folder=root/'models'/name
        for filename,expected in manifest['files'].items():
            p=line.scope(folder/filename,folder,False)
            if len(expected)==64:actual=line.sha(p)
            else:actual=hashlib.sha1(f'blob {p.stat().st_size}\0'.encode()+p.read_bytes()).hexdigest()
            require(actual==expected,'Changed model file '+str(p))
            count+=1
        print('Verified',name,manifest['revision'],flush=True)
    print('Model files checked',count,flush=True)

def check_library(check_drive):
    import drive_library
    require(len({c['key'] for c in line.cast})==len(line.cast),'Duplicate character keys')
    for c in line.cast:line.valid_folder(c['folder'])
    print('Local recordings',sum(len(line.active_indices(line.read(p),p.parent)) for p in line.output.glob('*/Take.cuvoice')))
    if check_drive:
        from mp3_notes import read_script
        hashes=collections.Counter()
        embedded=0
        people=0
        for directory in line.roots:
            require(drive_library.safe_dir(directory),'Location unavailable: '+str(directory))
            count=0
            for folder in directory.iterdir():
                if line.reserved_folder(folder) or not drive_library.safe_dir(folder):continue
                try:line.valid_folder(folder.name)
                except ValueError:continue
                count+=1
                voice=drive_library.subfolder(folder,'Voice')
                if not voice:continue
                for f in voice.iterdir():
                    if f.is_file() and not f.name.startswith('.') and drive_library.plain(f) and f.suffix.lower() in line.audio_types:
                        if f.suffix.lower()=='.mp3' and f.stat().st_size<=16*1024**2:
                            data=f.read_bytes()
                            embedded+=bool(read_script(data))
                            hashes[hashlib.sha256(data).hexdigest()]+=1
                        else:hashes[line.sha(f)]+=1
                for f,_ in drive_library.collection_files(voice):
                    data=drive_library.read_audio(f,collection=True)
                    if data and read_script(data):
                        embedded+=1
                        hashes[hashlib.sha256(data).hexdigest()]+=1
            people+=count
            print(directory, count, 'characters')
        print('Locations',len(line.roots),'character folders',people,'exports',sum(hashes.values()))
        print('Verified embedded captions (MP3 files up to 16 MiB)',embedded)
        if line.scripts:print('Matches to the separate legacy caption index',len(set(hashes)&set(line.scripts)))
        print('Local check only. No external sync or sharing check.')

def check_input():
    for sample in ('','\n  ','。','\n'.join(['い']*25),'あ'*221):
        try:line.normalize(sample)
        except ValueError:continue
        raise AssertionError('Accepted invalid lines')
    for bad in ('../outside','C:/other','take-123/../../x'):
        try:line.target(bad)
        except ValueError:continue
        raise AssertionError('Accepted invalid path')
    for args in (dict(voice='Z'),dict(lang='Invalid'),dict(seed=-1),dict(translation='one\ntwo')):
        q=dict(engine='Base',who='',lang='Japanese',style='',lines='おはよう。',voice='missing',seed=42)
        try:line.settings_for(**{**q,**args})
        except ValueError:continue
        raise AssertionError('Invalid options '+str(args))
    print('Voice selection, library paths, text and translation checks passed.')

def check_studio():
    import voicebank,wave
    for name in ('downloads.py','resource_setup.py','engine_setup.py','models.lock.json','runtime.lock.json',
                 'ui/resources.html','ui/resources.js','ui/resources.css','studio.pyw','preferences.py','work_transfer.py','check_work.py','ui/settings.js','ui/settings.css','ui/transfer.js','studio_api.py','transcribe.py','voicebank.py',
                 'drive_library.py','ui/drive.js','ui/samples.js','ui/samples.css','ui/combine.js','reference_audio.py','check_combine.py',
                 'devices.py','check_devices.py','library_store.py','library_fixture.py','ui/media.js','ui/media.css',
                 'desktop/VoiceStudio.exe','desktop/WebView2Loader.dll',
                 'desktop/Microsoft.Web.WebView2.Core.dll','desktop/Microsoft.Web.WebView2.WinForms.dll',
                 'ui/index.html','ui/studio.js','ui/studio.css','ui/checks.js'):
        require((Path(__file__).parent/name).is_file(),'Missing Studio component '+name)
    saved,bad=voicebank.listed(verify=True)
    require(not bad,'Damaged clone references '+str(bad))
    for row in saved:
        p=line.clones/(row['key']+'.wav')
        with wave.open(str(p),'rb') as f:
            require(f.getnchannels()==1 and f.getframerate()==24000 and f.getsampwidth()==2,'Wrong clone format '+row['key'])
            require(abs(f.getnframes()/24000-row['seconds'])<.001,'Wrong clone duration '+row['key'])
    print('Desktop files present. Local samples checked',len(saved))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--drive',action='store_true',help='Check configured character locations, exclusions and exports')
    parser.add_argument('--quick',action='store_true',help='Skip the large model checksums')
    args=parser.parse_args()
    require(Path(sys.executable)==line.local_python,'Run with the Voice Studio Python environment')
    require(line.review_python.is_file(),'Cannot find the speech review environment')
    require(shutil.which('sox',path=line.environment()['PATH']) and shutil.which('ffmpeg',path=line.environment()['PATH']),'Cannot find SoX or FFmpeg')
    if not args.quick:check_models()
    check_library(args.drive)
    check_studio()
    check_input()
    print('Offline checks completed.')
