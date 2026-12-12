import ast
import subprocess
import sys
from pathlib import Path

R=Path(__file__).resolve().parents[1]
r=subprocess.run([sys.executable,str(R/'scripts/find_orphans.py'),'--orphans'],cwd=R,text=True,capture_output=True,check=True)
rows=[]
for line in r.stdout.splitlines():
 rel=line.strip().replace('\\','/')
 p=R/rel
 if not rel.endswith('.py') or not p.is_file(): continue
 src=p.read_text(encoding='utf-8',errors='replace'); lines=src.splitlines()
 try: tree=ast.parse(src); doc=ast.get_docstring(tree); defs=[n.name for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
 except SyntaxError: doc=None; defs=[]
 rows.append((rel,len(lines),defs,doc))
out=['# Python Orphan Candidate Triage — 2026-12-10','',f'**Current result: {len(rows)} candidates.** Generated from `python scripts/find_orphans.py --orphans`. The analyzer accounts for relative imports, package re-exports, strategy/agent registries, string-keyed dispatch, lazy package loaders, and pytest discovery.','', '**Disposition:** all entries remain **UNREVIEWED — RETAIN**. A static orphan is not a deletion verdict. Each module must be checked against public API intent, CLI/operator use, config-driven loading, plugin/extension hooks, deployment manifests, tests, and external consumers. Wire with explicit registration/import and integration tests if intended to be live; otherwise archive with provenance and update consumers.','']
for rel,n,defs,doc in rows:
 out += [f'## `{rel}`','',f'- Lines: {n}',f'- Top-level definitions: {", ".join(defs[:30]) if defs else "none detected"}',f'- Module docstring: {(doc or "(none)").replace(chr(10)," ")[:400]}','- Disposition: **UNREVIEWED — retain.**','']
p=R/'plan/reports/ORPHAN_TRIAGE_2026-12-10.md'; p.write_text('\n'.join(out)+'\n',encoding='utf-8'); print(f'WROTE {p.relative_to(R)}: {len(rows)} candidates')
