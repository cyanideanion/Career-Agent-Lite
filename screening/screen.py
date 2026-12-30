"""Career Agent Lite 0.6b2.1. Offline, standard-library-only batch gate."""
import argparse
from preferences import load,validate
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

DEFAULT = Path(__file__).with_name("settings.json")
LEVELS = ((0,10,20,30),(0,8,17,25),(0,5,10,15))

def norm(s):
    s = ''.join(c for c in unicodedata.normalize('NFKD',str(s)).casefold() if not unicodedata.combining(c))
    return ' '.join(re.findall(r'[^\W_]+', s))

def employer(s, cfg):
    key = re.sub(r' (inc|llc|corp|incorporated|ltd|corporation)$', '', norm(s))
    return cfg['_aliases'].get(key,key)

def config(path=DEFAULT,private=None):
    c = json.loads(Path(path).read_text())
    validate(c)
    if private:
        c.update(load(private)['preferences'])
    for k in ('max_age_days','public_max_age_days','crowd_limit','verify_limit','private_limit','ready_limit','ready_floor'):
        if type(c[k]) is not int or c[k] < 0:
            raise ValueError('Invalid setting '+k)
    c['_aliases']={}
    for k,v in c['aliases'].items():
        for a in [k,*v]:
            key=employer(a,{'_aliases':{}})
            target=employer(k,{'_aliases':{}})
            if not key or not target or c['_aliases'].setdefault(key,target)!=target:
                raise ValueError('Invalid or ambiguous employer alias')
    return c

def urlkey(url):
    p=urlsplit(url)
    if p.scheme not in ('https','http') or not p.hostname:
        return ''
    q=sorted((k,v) for k,v in parse_qsl(p.query,keep_blank_values=True)
             if not k.lower().startswith('utm_') and k.lower() not in ('gh_src','gclid','fbclid'))
    # Preserve case in job IDs, fragments and all other query parameters.
    return p.hostname.lower()+p.path.rstrip('/')+('?' + urlencode(q) if q else '')+('#'+p.fragment if p.fragment else '')

def keys(x,org):
    ids=set()
    if x.get('req'):
        ids.add(('req',org,str(x['req']).strip().casefold()))
    if all(x.get(k) for k in ('provider','board','posting_id')):
        ids.add(('ats',x['provider'].lower(),x['board'].lower(),str(x['posting_id'])))
    if x.get('url') and (u:=urlkey(x['url'])):
        ids.add(('url',u))
        host=urlsplit(x['url']).hostname
        if host in ('www.governmentjobs.com','governmentjobs.com') and (m:=re.search(r'/jobs/(\d+)',u)):
            ids.add(('gov',m[1]))
        if host in ('job-boards.greenhouse.io','boards.greenhouse.io','jobs.lever.co','jobs.eu.lever.co','jobs.ashbyhq.com'):
            path=urlsplit(x['url']).path.strip('/').split('/')
            provider=host.split('.')[-2].replace('ashbyhq','ashby')
            pos=2 if provider=='greenhouse' else 1
            if len(path)>pos and (pos==1 or path[1]=='jobs'):
                ids.add(('ats',provider,path[0].lower(),path[pos]))
    return ids

def tracker(path,cfg):
    orgs,ids=set(),set()
    if path is None:
        return orgs,ids
    data=Path(path).read_text(encoding='utf-8-sig')
    section=data.partition('## Applications')[2].split('\n## ',1)[0]
    for line in section.splitlines():
        cols=[s.strip() for s in re.split(r'(?<!\\)\|',line.strip().strip('|'))]
        if not cols[0].isdigit() or len(cols)<5:
            continue
        if norm(cols[4]) in ('prepared','draft','not applied','saved'):
            continue
        org=employer(cols[1],cfg)
        orgs.add(org)
        link=re.search(r'\]\((https?://[^)]+)\)',cols[3])
        req=re.search(r'(?:job\s*#|requisition\s+)([\w-]+)',cols[3],re.I)
        ids.update(keys(dict(url=link[1] if link else '',req=req[1] if req else ''),org))
    if not orgs:
        raise ValueError('Tracker has no readable application rows. Check the format.')
    return orgs,ids

def group(rows,cfg):
    """Union on any strong key. Never merge title-only lookalikes."""
    groups,seen={},{}
    for i,row in enumerate(rows,1):
        x=dict(row)
        x['_line']=i
        x['_org']=employer(x.get('employer',''),cfg)
        ks=keys(x,x['_org'])
        previous={seen[k] for k in ks if k in seen}
        cur=[x]
        allkeys=set(ks)
        for j in sorted(previous):
            olds,known=groups.pop(j)
            cur+=olds
            allkeys.update(known)
        for key in allkeys:
            seen[key]=i
        groups[i]=(cur,allkeys)
    return groups.values()

def age(x,k,today):
    if not x.get(k):
        return None
    return (today-date.fromisoformat(x[k])).days

def score(x,days,count):
    lv=x.get('levels')
    if not (isinstance(lv,list) and len(lv)==3 and all(type(v)==int and 0<=v<=3 for v in lv)):
        return None
    points=[w[v] for w,v in zip(LEVELS,lv)]
    points += [20 if days<=3 else 15 if days<=7 else 8,
               0 if count is None else 10 if count<25 else 6 if count<50 else 2]
    return points

def metadata(r,cfg):
    """Only explicit thresholds and unambiguous source statements."""
    text=r.get('requirements_text','')
    for line in text.splitlines():
        if re.search(r'\b(or|preferred|plus|equivalent|substitut\w*|desired|alternatively|optional|ideally|waived|not|no|unless)\b',text,re.I):
            break
        m=re.search(r'\b(?:minimum(?: of)?|at least|must have|requires?)\s+(\d+)\+?\s+years?\b',line,re.I)
        if m and cfg.get('experience_ceiling') is not None and int(m[1])>cfg['experience_ceiling']:
            yield 'experience_minimum'
            break
    commitment=str(r.get('commitment') or '').strip().casefold()
    paytype=r.get('pay_type')
    title=r.get('title','')
    if commitment in ('unpaid','volunteer') or re.search(r'\bunpaid\b',title,re.I):
        paytype='unpaid'
    if commitment in ('commission only','commission-only') or re.search(r'\bcommission[- ]only\b',title,re.I):
        paytype='commission'
    if paytype in cfg['exclude_pay_types']: yield 'pay'
    unit=str(r.get('salary_unit') or '').lower().split('-')[0]
    unit={'hourly':'hour','annually':'year','annual':'year','monthly':'month','weekly':'week','daily':'day'}.get(unit,unit)
    floor=cfg['pay_floors'].get(str(r.get('salary_currency','')).upper()+'/'+unit)
    if floor is not None and type(r.get('salary_max')) in (int,float) and r['salary_max']<floor:
        yield 'pay'
    mode=r.get('work_mode')
    if cfg['work_modes'] and mode in ('onsite','hybrid','remote') and mode not in cfg['work_modes']:
        yield 'work_mode'
    kinds=r.get('employment_types') or []
    if cfg['employment_types'] and kinds and r.get('types_complete') is True and not set(kinds).intersection(cfg['employment_types']):
        yield 'employment_type'
    if mode=='remote' and cfg['remote_regions']:
        ruled_out={norm(z) for z in r.get('excluded_remote_regions',[])}
        if all(norm(z) in ruled_out for z in cfg['remote_regions']): yield 'location'
    if mode in ('onsite','hybrid') and cfg['locations'] and r.get('locations_complete') is True and r.get('locations'):
        if not any(matches(z,cfg['locations']) for z in r['locations']): yield 'location'

def matches(text,terms):
    return any(norm(t) and (' '+norm(t)+' ') in (' '+norm(text)+' ') for t in terms)

def assess(batch,ks,cfg,history,today,phase):
    orgs,prior=history
    # A verified row carries all final private evidence. Preserve all adverse signals.
    x=max(batch,key=lambda row:(row.get('checked')==str(today),bool(row.get('levels')),bool(row.get('original'))))
    org=x['_org']
    result={'lines':sorted(r['_line'] for r in batch),'employer':x.get('employer'),'title':x.get('title'),
            'url':x.get('url'),'req':x.get('req'),'reasons':[]}
    why=result['reasons']
    if ks & prior:
        why.append('already_applied')
    elif cfg["suppress_prior_employers"] and org in orgs and not (x.get('allow_repeat') is True and x.get('distinct_req') is True
                              and x.get('req') and urlkey(x.get('policy_url',''))):
        why.append('prior_employer')
    if ks & cfg.get('_seen',set()):
        why.append('previously_viewed')
    for r in batch:
        for reason in metadata(r,cfg):
            if reason not in why:
                why.append(reason)
    if len({r['_org'] for r in batch})!=1 or len({str(r['req']).casefold() for r in batch if r.get('req')})>1:
        why.append('identity_conflict')
    if not ks or not org or not norm(x.get('title','')):
        why.append('missing_identity')
    if cfg['role_terms'] and not any(matches(r.get('title','')+' '+r.get('keywords',''),cfg['role_terms']) for r in batch):
        why.append('outside_target')
    if matches(x.get('title',''),cfg['exclude_titles']):
        why.append('excluded_title')
    if org in {employer(t,cfg) for t in cfg['exclude_employers']}:
        why.append('excluded_employer')
    if matches(x.get('location',''),cfg['locations']):
        x['location_hint']='target'
    # Use source-backed structured fields, never a loose word hit in the description.
    for key,bad,reason in (
        ('open',False,'closed'),('listed',False,'unlisted'),('location_ok',False,'location'),
        ('level_ok',False,'level'),('credential_ok',False,'credential'),('pay_ok',False,'pay'),
        ('eligibility',False,'mandatory_conflict'),('scope_ok',False,'scope'),
        ('mandatory_gap',True,'mandatory_conflict'),('review_started',True,'review_started'),
        ('major_gap',True,'material_readiness_gap')):
        if any(r.get(key) is bad for r in batch) and reason not in why:
            why.append(reason)
    if any((age(r,'deadline',today) or 0)>0 for r in batch):
        why.append('expired')
    if any((age(r,'review_date',today) or 0)>0 for r in batch) and 'review_started' not in why:
        why.append('review_started')
    dates=[age(r,'original',today) for r in batch if r.get('original') and r.get('date_source')]
    bounds=[age(r,'seen',today) for r in batch if r.get('seen') and r.get('seen_source')]
    bounds.extend(r['min_age_days'] for r in batch if r.get('min_age_days') is not None and r.get('seen_source'))
    if any(type(d)!=int for d in bounds):
        raise ValueError('Minimum age must be an integer')
    if any(d<0 for d in dates+bounds):
        why.append('date_conflict')
    days=max(dates,default=None)
    lower=max(dates+bounds,default=None)
    result.update(age_days=days,minimum_age_days=lower)
    fixed=(x.get('public_employer') is True and x.get('review_after_close') is True
           and bool(urlkey(x.get('review_policy_url',''))) and x.get('deadline')
           and age(x,'deadline',today)<=0 and lower is not None and lower<=cfg['public_max_age_days'])
    if lower is not None and lower>cfg['max_age_days'] and not fixed:
        why.append('stale')
    if days is not None and (days!=lower or len(set(dates))>1):
        if 'date_conflict' not in why:
            why.append('date_conflict')
    counts=[r['applicants'] for r in batch if r.get('applicants') is not None and r.get('count_source')]
    if any(type(n)!=int or n<0 for n in counts):
        raise ValueError('Expected a nonnegative integer applicant count')
    # Older high counts are adverse evidence. Only a current exact count earns points.
    if counts and max(counts)>=cfg['crowd_limit']:
        why.append('crowded')
    count=max((r['applicants'] for r in batch if r.get('count_source') and r.get('count_date')==str(today)
               and r.get('applicants') is not None and r.get('lower_bound') is not True),default=None)
    if count is not None and count<max(counts):
        why.append('count_conflict')
    result['applicants_current']=count
    if phase!='discover' and not why:
        if not (x.get('open') is True and x.get('checked')==str(today) and urlkey(x.get('url',''))
                and x.get('official') is True and x.get('exact') is True):
            why.append('unverified')
        if days is None:
            why.append('unknown_age')
        if not (x.get('crosscheck') and x.get('requirements') and x.get('duties')):
            why.append('incomplete_check')
        if x.get('source_conflict') is True:
            why.append('source_conflict')
        if x.get('source_filters_pass') is not True or x.get('location_ok') is not True or x.get('pay_ok') is not True:
            why.append('source_filters_unknown')
    if phase=='decide' and not why:
        if x.get('eligibility') is not True or x.get('scope_ok') is not True:
            why.append('personal_check_needed')
        elif not x.get('assessment') or x.get('major_gap') is not False:
            why.append('incomplete_assessment')
        else:
            parts=score(x,days,count)
            if not parts:
                why.append('missing_ratings')
            else:
                result.update(points=parts,confidence=sum(parts))
                if x['levels'][0]<2 or x['levels'][1]<2 or sum(parts)<cfg['ready_floor']:
                    why.append('below_threshold')
    if why:
        result['state']='withheld'
    else:
        result['state']={'discover':'verify','verify':'private','decide':'ready'}[phase]
    priority=(-(result.get('confidence',0)),days is None,days if days is not None else 999,
              org not in {employer(t,cfg) for t in cfg['preferred_employers']},
              not bool(x.get('location_hint') or x.get('location_ok')), 
              count if count is not None else 50,org,x.get('title',''),min(result['lines']))
    return result,x,priority

def run(rows,cfg,history,today,phase):
    audit,queue,candidates=[],[],[]
    state={'discover':'verify','verify':'private','decide':'ready'}[phase]
    limit=cfg[state+'_limit']
    for batch,ks in group(rows,cfg):
        result,x,priority=assess(batch,ks,cfg,history,today,phase)
        audit.append(result)
        if result['state']==state:
            candidates.append((priority,result,x))
    # Give each employer one turn before additional roles. Ready only shows one per employer.
    seen=set()
    spill=[]
    def admit(r,x):
        if len(queue)>=limit or (phase=='decide' and x['_org'] in seen):
            r.update(state='reserve',reasons=['employer_cap' if phase=='decide' and x['_org'] in seen else 'budget'])
            return
        seen.add(x['_org'])
        queue.append({k:v for k,v in x.items() if not k.startswith('_')} |
                     {k:r[k] for k in ('points','confidence') if k in r})
    for _,r,x in sorted(candidates,key=lambda t:t[0]):
        if x['_org'] in seen:
            spill.append((r,x))
        else:
            admit(r,x)
    for r,x in spill:
        admit(r,x)
    counts=Counter(r['state'] for r in audit)
    summary={'as_of':str(today),'phase':phase,'input_rows':len(rows),'unique_groups':len(audit),
             'duplicates':len(rows)-len(audit),'tracker_employers':len(history[0]),
             'states':dict(counts),'primary_reasons':dict(Counter(r['reasons'][0] for r in audit if r['reasons'])),
             'output_rows':len(queue)}
    assert len(rows)==summary['duplicates']+sum(counts.values()) and len(queue)==counts[state]<=limit
    return summary,audit,queue

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=['discover','verify','decide'])
    p.add_argument('input',type=Path)
    p.add_argument('--as-of',required=True,type=date.fromisoformat)
    p.add_argument('--tracker',type=Path)
    p.add_argument('--seen',type=Path,help='JSONL of previously reviewed posting keys')
    p.add_argument('--preferences',type=Path)
    p.add_argument('--settings',type=Path,default=DEFAULT)
    p.add_argument('--out',type=Path,required=True,help='New directory for results')
    a=p.parse_args()
    cfg=config(a.settings,a.preferences)
    if a.seen:
        cfg['_seen']=set()
        for line in a.seen.read_text(encoding='utf-8-sig').splitlines():
            if line.strip():
                row=json.loads(line)
                cfg['_seen'].update(keys(row,employer(row.get('employer',''),cfg)))
    rows=[json.loads(s) for s in a.input.read_text(encoding='utf-8-sig').splitlines() if s.strip()]
    if a.phase!='discover' and len(rows)>cfg['verify_limit' if a.phase=='verify' else 'private_limit']:
        p.error('Enrich only the preceding queue. Input exceeds batch budget.')
    summary,audit,queue=run(rows,cfg,tracker(a.tracker,cfg),a.as_of,a.phase)
    a.out.mkdir(parents=True,exist_ok=False)
    for filename,val in [('audit',audit),('queue',queue)]:
        (a.out/(filename+'.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in val),encoding='utf-8')
    summary['preferences_revision']=load(a.preferences)['revision'] if a.preferences else None
    summary['tracker_checked']=a.tracker is not None
    report=json.dumps(summary,indent=2)
    (a.out/'summary.json').write_text(report+'\n')
    print(report)

if __name__=='__main__':
    main()
