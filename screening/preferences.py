"""Private, versioned search preferences. No network or automatic account storage."""
import argparse, json, math, os, re
from pathlib import Path

FIELDS = """role_terms exclude_titles locations remote_regions work_modes employment_types
exclude_employers preferred_employers exclude_pay_types priorities additional_constraints""".split()
D = {k: [] for k in FIELDS}
D.update(experience_ceiling=None, pay_floors={}, aliases={}, suppress_prior_employers=True,
         max_age_days=14, public_max_age_days=30, crowd_limit=100, verify_limit=24,
         private_limit=6, ready_limit=3, ready_floor=80)
MODES={'remote','hybrid','onsite'}
TYPES={'full-time','part-time','contract','internship','temporary','volunteer','other'}
def strings(v):
    return isinstance(v,list) and all(isinstance(s,str) and s.strip() for s in v)
def validate(d):
    if not isinstance(d,dict) or set(d)!=set(D):
        raise ValueError('Missing or unrecognized preference keys')
    for k in FIELDS:
        if not strings(d[k]): raise ValueError(k)
    for k,choices in [('work_modes',MODES),('employment_types',TYPES),('exclude_pay_types',{'unpaid','commission'})]:
        if set(d[k])-choices: raise ValueError(k)
    for k,v in D.items():
        if type(v) is int and (type(d[k]) is not int or d[k]<0): raise ValueError(k)
    if d['ready_floor']>100 or d['crowd_limit']==0: raise ValueError('Invalid score or crowd limit')
    if type(d['suppress_prior_employers']) is not bool: raise ValueError('suppress_prior_employers')
    n=d['experience_ceiling']
    if n is not None and (type(n) is not int or n<0): raise ValueError('experience_ceiling')
    if not isinstance(d['aliases'],dict) or not all(isinstance(k,str) and k.strip() and strings(v) for k,v in d['aliases'].items()): raise ValueError('aliases')
    if not isinstance(d['pay_floors'],dict): raise ValueError('pay_floors')
    for k,v in d['pay_floors'].items():
        if not re.fullmatch('[A-Z]{3}/(hour|day|week|month|year)',k) or type(v) not in (int,float) or not math.isfinite(v) or v<0:
            raise ValueError('Use currency/period and a nonnegative number')
    return d
def load(path):
    d=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if set(d)!={'schema','revision','preferences'} or d['schema']!='1.0' or type(d['revision']) is not int or d['revision']<0:
        raise ValueError('Invalid preferences document')
    validate(d['preferences'])
    return d
def save(base,patch,out):
    old=load(base) if base else {'schema':'1.0','revision':0,'preferences':D}
    if not isinstance(patch,dict): raise ValueError('Expected preference changes object')
    updated=validate(old['preferences']|patch)
    result=dict(old,revision=old['revision']+1,preferences=updated)
    with os.fdopen(os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write('\n')
    if load(out)!=result: raise ValueError('Readback mismatch')
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path)
    p.add_argument('--patch',type=Path)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    changes=json.loads(a.patch.read_text(encoding='utf-8-sig')) if a.patch else {}
    print('Verified revision',save(a.base,changes,a.out)['revision'])
