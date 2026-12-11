import json
import re

with open('data/walk_forward_registry_prefix_fix.json', 'r') as f:
    raw = f.read()

lines = raw.split('\n')
cleaned = '\n'.join(re.sub(r'^\d+\|\s*', '', line) for line in lines)

d = json.loads(cleaned)
print('Total strategies:', len(d))

validated = sum(1 for x in d.values() if x.get('status') == 'validated')
unvalidated = sum(1 for x in d.values() if x.get('status') == 'unvalidated')

print('Validated:', validated)
print('Unvalidated:', unvalidated)
print('Total:', validated + unvalidated)