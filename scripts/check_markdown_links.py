import collections
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote

ROOT=Path(__file__).resolve().parents[1]
SKIP={'.git','node_modules','.venv','venv','target','.mypy_cache','.pytest_cache','.ruff_cache','__pycache__','.next','.turbo'}
ARCHIVE={'archive','backups','.tmp','scratchpad','temp_audit'}
md=[]
for base,dirs,names in os.walk(ROOT):
 dirs[:]=[d for d in dirs if d not in SKIP]
 for n in names:
  if n.lower().endswith('.md'): md.append(Path(base)/n)

def active(p):
 rel=p.relative_to(ROOT); parts=set(rel.parts)
 return not (parts & ARCHIVE) and 'archive' not in rel.parts and 'backups' not in rel.parts and rel.parts[0] not in {'guardian_issues','logs','data','results'}

def strip_code(s):
 s=re.sub(r'```.*?```|~~~.*?~~~','',s,flags=re.S)
 s=re.sub(r'`[^`]*`','',s)
 return s
broken=[]; checked=0; docs=0
pat=re.compile(r'!?\[[^\]]*\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+[^)]*)?\)')
for p in md:
 if not active(p): continue
 docs+=1
 try: s=strip_code(p.read_text(encoding='utf-8-sig',errors='replace'))
 except Exception: continue
 for m in pat.finditer(s):
  raw=m.group(1).strip('<>')
  if not raw or raw.startswith(('#','/','http://','https://','mailto:','tel:','data:')): continue
  checked+=1
  path=unquote(raw.split('#',1)[0].split('?',1)[0])
  if not path: continue
  target=(p.parent/Path(path.replace('/',os.sep))).resolve()
  if not target.exists(): broken.append((p.relative_to(ROOT).as_posix(),raw))
print('ACTIVE_MARKDOWN',docs,'LOCAL_LINKS_CHECKED',checked,'BROKEN_LOCAL_LINKS',len(broken))
for f,u in broken[:300]: print('BROKEN',f,'=>',u)

