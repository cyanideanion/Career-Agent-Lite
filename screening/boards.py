"""Normalize saved public ATS responses locally. No network or private profile input."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

BAY=r'\b(san francisco|oakland|berkeley|san jose|fremont|palo alto|redwood city|mountain view|san mateo|menlo park|hayward|walnut creek|pleasanton|concord|alameda|santa clara|san rafael|sunnyvale|south san francisco|milpitas|san bruno|daly city|livermore|richmond|cupertino|east bay|bay area|contra costa|san leandro|emeryville|burlingame|san carlos|foster city|santa rosa|vallejo|napa)\b'
# Conservative negative rules for explicit single-region listings only.
OUT=r'^(?:new york(?: city)?(?:, ny)?|boston(?:, ma)?|chicago(?:, il)?|austin(?:, tx)?|seattle(?:, wa)?|los angeles(?:, ca)?|san diego(?:, ca)?|washington,? d\.?c\.?|london(?:, (?:uk|england))?|toronto(?:, (?:on|canada))?)(?:, (?:united states|usa|us))?$'

def normalize(provider,board,employer,payload):
    rows=payload if provider=='lever' else payload['jobs']
    if not isinstance(rows,list):
        raise ValueError('Expected list of jobs')
    for r in rows:
        if provider=='greenhouse':
            title,url,loc=r['title'],r['absolute_url'],[(r.get('location') or {}).get('name')]
            listed='internal_job_id' not in r or r['internal_job_id'] is not None
            timestamp=r.get('updated_at')
            remote=False
        elif provider=='lever':
            c=r.get('categories',{})
            title,url=r['text'],r['hostedUrl']
            loc=c.get('allLocations') or [c.get('location')]
            listed=True
            timestamp=r.get('createdAt')
            remote=r.get('workplaceType')=='remote'
        else:
            title,url=r['title'],r['jobUrl']
            loc=[r.get('location')]+[l.get('location') if isinstance(l,dict) else l for l in r.get('secondaryLocations') or []]
            listed=r.get('isListed',True)
            timestamp=r.get('publishedAt')
            remote=bool(r.get('isRemote')) or r.get('workplaceType')=='Remote'
        location=' | '.join(str(t) for t in loc if t)
        x=dict(provider=provider,board=board,employer=employer,posting_id=r.get('id'),title=title,
               url=url,listed=listed,location=location,feed_timestamp=timestamp)
        if not remote and not re.search('remote',title+' '+location,re.I):
            if re.fullmatch(OUT,location.strip(),re.I):
                x['location_ok']=False
            elif re.search(BAY,location,re.I):
                x['location_hint']='bay_area'
        if re.search(r'\b(unpaid|commission[- ]only)\b',title,re.I):
            x['pay_ok']=False
        if remote or re.search('remote',title+' '+location,re.I):
            x['location_hint']='remote_check_state'
        x['commitment']=(r.get('categories') or {}).get('commitment') or r.get('employmentType') or ''
        pay=r.get('salaryRange') or {}
        if isinstance(pay,dict) and pay.get('max') is not None:
            x.update(salary_currency=pay.get('currency'),salary_max=pay['max'],salary_unit=pay.get('interval'))
        if provider=='lever':
            sections=[str(part.get('content','')) for part in r.get('lists') or []
                      if re.fullmatch(r'(?:minimum |required |basic )?(?:qualifications|requirements):?',part.get('text','').strip(),re.I)]
            if sections:
                x['requirements_text']=html.unescape(re.sub('<[^>]+>',' ',' '.join(sections))).strip()
        yield x

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('provider',choices=['greenhouse','lever','ashby'])
    p.add_argument('board')
    p.add_argument('employer')
    p.add_argument('input',type=Path)
    a=p.parse_args()
    payload=json.loads(a.input.read_text())
    for row in normalize(a.provider,a.board,a.employer,payload):
        print(json.dumps(row,ensure_ascii=False))
    if a.provider=='greenhouse' and payload.get('meta',{}).get('total',0)>len(payload['jobs']):
        print('Partial Greenhouse response. More jobs reported than received.',file=sys.stderr)
