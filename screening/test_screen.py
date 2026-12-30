import unittest
from pathlib import Path
from datetime import date
from tempfile import TemporaryDirectory
from screen import run,config,tracker,keys,score
from boards import normalize

NOW=date(2026,12,29)
DAY=str(NOW)
BASE=dict(employer='Example',title='Quality Specialist',req='1',url='https://example.org/jobs/1',
          original='2026-12-27',date_source='official',checked=DAY,open=True,official=True,exact=True,
          crosscheck='title and ID checked, count unavailable',requirements='degree',duties='data validation',
          location_ok=True,pay_ok=True,source_filters_pass=True,eligibility=True,scope_ok=True,
          assessment='Two direct data audits, matching workflow, additional research sample',major_gap=False,levels=[3,3,2])

class Gate(unittest.TestCase):
    def setUp(self):
        self.cfg=config()
        self.cfg.update(exclude_titles=['Sr'],exclude_pay_types=['unpaid','commission'],experience_ceiling=1)
        self.cfg['_aliases']={'works':'example works','ew':'example works','ei':'example institute','institute example':'example institute','example office':'sample office'}
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        t=Path(self.temp.name)/'tracker.md'
        t.write_text('## Applications\n| 1 | Example Works | Analyst | [link](https://jobs.lever.co/exampleworks/xyz) | Applied |\n| 2 | Sample Office | Intern | Job #7 | Applied |\n| 3 | Example Institute | Analyst | Job #8 | Applied |\n## Notes\n')
        self.history=tracker(t,self.cfg)

    def assess(self,phase='decide',**kw):
        return run([BASE|kw],self.cfg,self.history,NOW,phase)[1][0]

    def test_aliases(self):
        for org in ('Works','EW','Institute Example','EI','Example Office'):
            self.assertIn('prior_employer',self.assess(employer=org)['reasons'])
        self.assertEqual(self.assess(employer='Other Institute')['state'],'ready')

    def test_applied_cannot_override(self):
        for x in [dict(employer='EW',url='https://jobs.lever.co/exampleworks/xyz/apply?utm_campaign=new'),
                  dict(employer='Sample Office',req='7')]:
            self.assertIn('already_applied',self.assess(**x,allow_repeat=True,distinct_req=True,policy_url='https://example.org')['reasons'])

    def test_repeat_exception(self):
        self.assertEqual(self.assess(employer='EI',distinct_req=True,allow_repeat=True,policy_url='https://example.org/policy')['state'],'ready')

    def test_identity(self):
        self.assertNotEqual(keys({'url':'https://x.test/?job=1'},''),keys({'url':'https://x.test/?job=2'},''))
        self.assertNotEqual(keys({'url':'https://x.test/#1'},''),keys({'url':'https://x.test/#2'},''))

    def test_oldest_duplicate(self):
        s,a,q=run([BASE,BASE|{'seen':'2026-09-01','seen_source':'mirror'}],self.cfg,self.history,NOW,'discover')
        self.assertEqual(s['duplicates'],1)
        self.assertIn('stale',a[0]['reasons'])
        self.assertEqual(q,[])

    def test_timestamps(self):
        for k in ('feed_timestamp','createdAt','publishedAt','updated_at','seen'):
            self.assertIn('unknown_age',self.assess(original=None,seen_source='snapshot',**{k:DAY})['reasons'])

    def test_age(self):
        self.assertEqual(self.assess(original='2026-12-15')['age_days'],14)
        self.assertIn('stale',self.assess(original='2026-12-14')['reasons'])
        self.assertIn('date_conflict',self.assess(original='2026-12-30')['reasons'])
        self.assertIn('stale',self.assess(min_age_days=60,seen_source='user')['reasons'])

    def test_public_deadline(self):
        x=dict(original='2026-12-10',deadline='2027-01-01',public_employer=True,review_after_close=True)
        self.assertIn('stale',self.assess(**x)['reasons'])
        x['review_policy_url']='https://example.org/review'
        self.assertEqual(self.assess('verify',**x)['state'],'private')
        self.assertIn('review_started',self.assess(**x,review_date='2026-12-22')['reasons'])

    def test_crowd(self):
        self.assertIn('crowded',self.assess(applicants=100,count_source='user',lower_bound=True)['reasons'])
        self.assertEqual(self.assess(applicants=5,count_source='old snapshot')['points'][-1],0)
        self.assertEqual(self.assess(applicants=5,count_source='today',count_date=DAY)['points'][-1],10)
        self.assertEqual(self.assess(applicants=99,count_source='today',count_date=DAY)['points'][-1],2)

    def test_conflicts(self):
        for k in ('location_ok','level_ok','credential_ok','pay_ok','open','scope_ok','eligibility','listed'):
            self.assertEqual(self.assess('discover',**{k:False})['state'],'withheld')
        self.assertIn('expired',self.assess(deadline='2026-12-28')['reasons'])
        self.assertIn('excluded_title',self.assess(title='Sr. Data Analyst')['reasons'])
        self.assertIn('pay',self.assess(pay_type='commission')['reasons'])

    def test_unresolved(self):
        for k in ('checked','crosscheck','requirements','duties','official','open','eligibility','scope_ok','major_gap','location_ok','pay_ok','levels'):
            self.assertEqual(self.assess(**{k:None})['state'],'withheld',k)

    def test_sector_ceiling(self):
        self.assertEqual(sum(score({'levels':[2,0,1]},0,5)),55)
        self.assertIn('material_readiness_gap',self.assess(major_gap=True)['reasons'])
        self.assertIn('below_threshold',self.assess(levels=[3,1,3],applicants=1,count_date=DAY,count_source='example')['reasons'])

    def test_ready(self):
        self.assertEqual(self.assess()['confidence'],85)
        self.assertEqual(self.assess()['state'],'ready')
        self.assertEqual(self.assess(levels=[3,3,1])['confidence'],80)

    def test_batches(self):
        rows=[BASE|dict(req=str(i),employer='Org '+str(i%9),url='https://example.org/'+str(i)) for i in range(11500)]
        for phase,n in [('discover',24),('verify',6),('decide',3)]:
            s,_,q=run(rows,self.cfg,self.history,NOW,phase)
            self.assertEqual(s['unique_groups'],len(rows))
            self.assertEqual(len(q),n)
            self.assertEqual(len(set(x['employer'] for x in q)),min(n,9))
            rows=q

    def test_filters(self):
        for phrase in ('minimum of 3 years preferred','minimum of 3 years or a BA','at least 3 years or equivalent','minimum of 3 years. Education may substitute.'):
            self.assertEqual(self.assess(requirements_text=phrase)['state'],'ready')
        self.assertIn('experience_minimum',self.assess(requirements_text='minimum of 3 years in accounting')['reasons'])
        self.assertIn('pay',self.assess(commitment='Unpaid')['reasons'])
        self.assertIn('location',self.assess(location_ok=False)['reasons'])
        self.cfg['pay_floors']={'USD/hour':20}
        self.assertIn('pay',self.assess(salary_unit='hour',salary_currency='USD',salary_max=19)['reasons'])
        self.assertEqual(self.assess(salary_unit='year',salary_currency='USD',salary_max=19)['state'],'ready')
        self.cfg['_seen']=keys(BASE,'example')
        self.assertIn('previously_viewed',self.assess()['reasons'])

    def test_ats(self):
        g=list(normalize('greenhouse','board','Org',{'jobs':[dict(title='Analyst',absolute_url=BASE['url'],internal_job_id=None)]}))[0]
        self.assertFalse(g['listed'])
        a=list(normalize('ashby','board','Org',{'jobs':[dict(title='Analyst',jobUrl=BASE['url'],location='Place A',secondaryLocations=[{'location':'Place B'}])]}))[0]
        self.assertEqual(a['locations'],['Place A','Place B'])
        l=list(normalize('lever','board','Org',[dict(text='Unpaid Research Intern',hostedUrl=BASE['url'],categories={'location':'Place A'})]))[0]
        self.assertIn('pay',self.assess(title=l['title'])['reasons'])
        self.assertNotIn('location_ok',l)


    def test_private_roundtrip(self):
        from preferences import save,load
        a,b=[Path(self.temp.name)/n for n in ('a.json','b.json')]
        save(None,{'locations':['Place B'],'work_modes':['onsite'],'role_terms':['Specialist']},a)
        save(a,{'ready_limit':1},b)
        self.cfg=config(private=b)
        self.assertEqual(load(b)['revision'],2)
        self.assertEqual(load(a)['revision'],1)
        self.assertIn('work_mode',self.assess(work_mode='remote')['reasons'])
        self.assertIn('location',self.assess(work_mode='onsite',locations_complete=True,locations=['Place A'])['reasons'])
        self.assertEqual(self.assess(work_mode='onsite',locations_complete=True,locations=['Place A','Place B'])['state'],'ready')
        self.assertIn('outside_target',self.assess(title='Assistant')['reasons'])
        with self.assertRaises(FileExistsError): save(a,{},b)
        with self.assertRaises(ValueError): save(a,{'work_modes':['anywhere']},b)

    def test_neutral(self):
        self.cfg=config()
        for t in ['Senior Engineer','Director','作家']:
            self.assertEqual(self.assess(title=t,location='Anywhere',requirements_text='minimum of 8 years')['state'],'ready')
        self.cfg.update(remote_regions=['Region A','Region B'],employment_types=['internship'],exclude_employers=['Other'])
        self.assertIn('excluded_employer',self.assess(employer='Other')['reasons'])
        self.assertIn('employment_type',self.assess(employment_types=['contract'],types_complete=True)['reasons'])
        self.assertEqual(self.assess(work_mode='remote',excluded_remote_regions=['Region A'])['state'],'ready')
        self.assertIn('location',self.assess(work_mode='remote',excluded_remote_regions=['Region A','Region B'])['reasons'])

if __name__=='__main__':
    unittest.main()
