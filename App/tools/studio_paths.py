"""Only the diagnostic launcher sets this. All workers share its isolated take folders."""
from pathlib import Path
import os,re
root = Path(__file__).resolve().parents[1]
test = os.environ.get('CU_STUDIO_CHECK','')
if test and not re.fullmatch('session-[0-9a-f]{16}',test):
    raise ValueError('Invalid test session')
base = root/'logs'/test if test else root
if test and (not base.is_dir() or base.resolve()!=base):
    raise ValueError('Missing private test folder')
resources = root/'Resources'
works = base/'Works'
runtime = works/'Jobs'
clones = base/'Assets'/'Samples'
trash = works/'Trash'
