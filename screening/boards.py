"""Normalize saved public ATS responses locally. No network or private profile input."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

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
        mode=str(r.get('workplaceType') or '').lower().replace('-','').replace(' ','')
        if mode in ('onsite','hybrid','remote'):
            x['work_mode']=mode
        elif remote:
            x['work_mode']='remote'
        x['locations']=[str(t) for t in loc if t]
        if remote or re.search(r'\bremote\b',title+' '+location,re.I):
            x['location_hint']='check_remote_eligibility'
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
