import json

f=open('data/walk_forward_registry_prefix_fix.json')
d=json.load(f)
print('Total:', len(d))
v=[x for x in d if x.get('validated')]
print('Validated:', len(v))
u=[x for x in d if not x.get('validated')]
print('Unvalidated:', len(u))