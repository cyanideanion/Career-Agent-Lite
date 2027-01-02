"""Extract fixed public tags. Never output posting text or personal data."""
import re, html
from functools import lru_cache

RULES = {
 'economics':r'economics?|economists?|econometrics?',
 'stats':r'statistics|statistical|regression|causal inference|forecasting',
 'research':r'research|literature review|survey design',
 'analysis':r'data analysis|data analytics|quantitative|data cleaning',
 'policy':r'public policy|policy analysis|legislative|appropriations',
 'finance':r'financial model(?:s|ing)?|scenario analysis|valuation',
 'strategy':r'market research|competitive analysis|business operations',
 'reporting':r'dashboards?|briefings?|memorandums?|memos?',
 'excel':r'excel|pivot tables?', 'stata':r'stata', 'r':r'R programming|RStudio|R statistical|R language',
 'python':r'python','sql':r'sql', 'grad':r'graduate students?|master.s degree|mba',
 'early':r'entry.level|new grad(?:uates?)?|internships?|early career'
}
@lru_cache(None)
def pattern(key):
    return re.compile(r'\b(?:'+RULES[key]+r')\b',re.I)
def tags(text):
    clean=re.sub(r'\s+',' ',re.sub('<[^>]+>',' ',html.unescape(text)))
    return sorted(k for k in RULES if pattern(k).search(clean))
def extract(row):
    fields=[row.get(k) for k in ('content','descriptionPlain','descriptionHtml','description','additionalPlain')]
    for item in row.get('lists') or []:
        if isinstance(item,dict): fields.extend([item.get('text'),item.get('content')])
    text=' '.join(x for x in fields if isinstance(x,str) and x.strip())
    return {'mentions':tags(text)} if text else {}
