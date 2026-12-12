import os
import sys

_raw = os.environ.get("QNA_SKILL_DIRS")
if not _raw:
    sys.exit(
        "QNA_SKILL_DIRS is not set. Provide one or more skill directories "
        "separated by os.pathsep (e.g. '/opt/skills:/home/me/skills')."
    )
skills_dirs = _raw.split(os.pathsep)
all_skills = set()
for d in skills_dirs:
    if os.path.exists(d):
        for root, dirs, files in os.walk(d):
            if 'SKILL.md' in files:
                rel = os.path.relpath(root, d)
                all_skills.add(rel)

print(f"Total skills across all locations: {len(all_skills)}")
for s in sorted(all_skills):
    print(f"  - {s}")