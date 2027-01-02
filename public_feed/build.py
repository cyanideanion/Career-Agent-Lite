"""Public board metadata only. Run from the repository root."""
import datetime as dt
import hashlib
import json
import pathlib
import re
from signals import extract
import urllib.request
from urllib.parse import urlsplit,parse_qsl,urlencode,urlunsplit

BOARDS = [
    ("greenhouse", "stripe", "Stripe"),
    ("ashby", "crusoe", "Crusoe"),
    ("lever", "hive", "Deploy"),
]

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent":"CareerAgentLite/0.6 public inventory"})
    with urllib.request.urlopen(req, timeout=40) as response:
        return json.load(response)

def collect(provider, slug, employer):
    if provider == "greenhouse":
        payload = fetch(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
        rows = payload["jobs"]
        if len(rows) != payload["meta"]["total"]:
            raise ValueError("incomplete board")
    elif provider == "ashby":
        rows = fetch(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")["jobs"]
    elif provider == "lever":
        rows = []
        for _ in range(20):
            page = fetch(f"https://api.lever.co/v0/postings/{slug}?mode=json&skip={len(rows)}&limit=100")
            if not isinstance(page,list):
                raise ValueError("invalid listing")
            rows.extend(page)
            if len(page)<100:
                break
        else:
            raise ValueError("page limit")
    else:
        raise ValueError(provider)
    result = {}
    for r in rows:
        if r.get("isListed") is False or r.get("internal_job_id",1) is None:
            continue
        pid = str(r["id"])
        title = r.get("title") or r.get("text")
        if not title or not re.fullmatch("[a-zA-Z0-9-]+",pid) or pid=="None":
            raise ValueError("invalid job")
        url = urlsplit(r[{"greenhouse":"absolute_url","ashby":"jobUrl","lever":"hostedUrl"}[provider]])
        if url.scheme!="https" or not url.hostname or url.username:
            raise ValueError("invalid public URL")
        query = [(k,v) for k,v in parse_qsl(url.query) if k.lower() in ("gh_jid","jobid","id")]
        url=urlunsplit(url._replace(query=urlencode(query)))
        loc = r.get("location")
        if isinstance(loc,dict):
            loc=loc.get("name")
        cats=r.get("categories",{})
        places = [loc,cats.get("location"),*(cats.get("allLocations") or []),*(r.get("secondaryLocations") or [])]
        x=result.setdefault(pid,dict(provider=provider,board=slug,employer=employer,
                                    posting_id=pid,title=title,url=url,locations=[]))
        x.update(extract(r))
        for place in places:
            if isinstance(place,dict):
                place=place.get("location")
            if isinstance(place,str) and place and place not in x["locations"]:
                x["locations"].append(place)
        x["location"]=" | ".join(x["locations"])
        mode=str(r.get("workplaceType","")).lower().replace("-","")
        if mode in ("remote","hybrid","onsite"):
            x["work_mode"]=mode
        if provider=="greenhouse" and r.get("first_published"):
            x.update(original=r["first_published"][:10],date_source="greenhouse_first_published")
        elif provider=="ashby":
            x["last_published_at"]=r.get("publishedAt")
        elif provider=="lever":
            x["created_at_ms"]=r.get("createdAt")
    if not result:
        raise ValueError("empty board")
    return len(rows),sorted(result.values(),key=lambda x:x["posting_id"])

def main():
    out=pathlib.Path("inventory")
    out.mkdir(exist_ok=True)
    manifest={"schema":1,"collected_utc":dt.datetime.now(dt.timezone.utc).isoformat(),"boards":[]}
    for provider,slug,org in BOARDS:
        raw,rows=collect(provider,slug,org)
        data="".join(json.dumps(x,separators=(",",":"),ensure_ascii=False)+"\n" for x in rows).encode()
        if len(data)>900000:
            raise ValueError("split oversized board before publishing")
        path=out/(provider+"-"+slug+".jsonl")
        path.write_bytes(data)
        manifest["boards"].append(dict(employer=org,path=str(path),raw=raw,records=len(rows),sha256=hashlib.sha256(data).hexdigest()))
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(manifest)

if __name__=="__main__":
    main()
