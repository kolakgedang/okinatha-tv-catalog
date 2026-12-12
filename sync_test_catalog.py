import json
from pathlib import Path

p=Path('channels-test.json')
old=json.loads(p.read_text())
data=json.loads(Path('channels.json').read_text())

targets={'cnbcid','transtv','trans7'}

embeds={
    c['id']:[s for s in c['sources']
             if s['type']=='embed']
    for c in old['channels']
    if c['id'] in targets
}

assert set(embeds)==targets
assert all(embeds.values())

for c in data['channels']:
    if c['id'] in embeds:
        extra=embeds[c['id']]
        urls={s['url'] for s in extra}
        c['sources']=extra+[
            s for s in c['sources']
            if s['url'] not in urls
        ]
        assert len(c['sources'])<=12
        print(c['name'],': PRESERVED')

tmp=p.with_suffix('.tmp')
tmp.write_text(json.dumps(
    data,indent=2,ensure_ascii=False)+'\n')
tmp.replace(p)
print('Test catalog synchronized')
