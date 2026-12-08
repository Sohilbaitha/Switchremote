import json, time, urllib.request
from collections import Counter, defaultdict
src = open("scripts/fetch_jobs.py").read()
src = src[:src.rstrip().rfind("\nmain()")]
ns = {"__name__": "fj", "__file__": "scripts/fetch_jobs.py"}
exec(compile(src, "fetch_jobs.py", "exec"), ns)
exec(open("scan/countries.py").read().split("ns[\"COUNTRIES\"].update(NEW)")[0].split("NEW = {",1)[0] if False else "", ns)
# every country, so we can see jobs outside our list too
EXTRA = {"Pakistan": ["pakistan"], "Bangladesh": ["bangladesh"], "United States": ["united states", "usa", "u.s."],
 "Canada": ["canada"], "United Kingdom": ["united kingdom", "uk", "london", "england"], "Ireland": ["ireland"],
 "Germany": ["germany", "berlin"], "Netherlands": ["netherlands", "amsterdam"], "Spain": ["spain"], "Portugal": ["portugal"],
 "Poland": ["poland"], "Romania": ["romania"], "Brazil": ["brazil", "brasil"], "Mexico": ["mexico"], "Colombia": ["colombia"],
 "Argentina": ["argentina"], "Australia": ["australia", "sydney"], "Japan": ["japan", "tokyo"], "Nigeria": ["nigeria"],
 "Kenya": ["kenya"], "South Africa": ["south africa"], "Egypt": ["egypt"], "France": ["france", "paris"], "Europe": ["europe", "emea", "eu"],
 "Americas": ["americas", "latam", "north america"]}
ns["COUNTRIES"].update(EXTRA)
OURS = {"India", "Philippines", "Indonesia", "Vietnam", "Malaysia", "Thailand", "Singapore", "Sri Lanka", "Nepal", "Worldwide", "Asia"}

CANDIDATES = """doist toggl wise transferwise grammarly duolingo coursera udemy browserstack postman hasura juspay juspaytechnologies
gitbook figma vercel netlify sourcegraph grafanalabs mongodb datadog stripe dropbox reddit discord webflow airtable asana miro
loom calendly intercom zendesk buffer 1password toptal andela rippling brex ramp plaid mercury chesscom gitpod replit linear
perplexity anthropic zeta cleartax chargebee zerodha swiggy phonepe urbancompany unacademy physicswallah angelone sharepal
upgrad scaler interviewbit simplilearn dream11 cars24 slice jar bharatpe zomato eternal nykaa lenskart practo spinny zepto
zeptonow grab sea gojek goto tokopedia traveloka carousell ninjavan kredivo glints employmenthero airwallex safetyculture
deputy paymongo shopback agoda omise opn thinkingmachines tiki momo vng gotit hubspot shopify atlassian okta hotjar
trello whatfix darwinbox leadsquared moengage clevertap postman-inc hackerearth testbook vedantu byjus classplus apna
workindia naukri infoedge sprinklr freshdesk zoho chargebee-inc kissflow surveysparrow capillary mindtickle uniphore
gupshup yellowai haptik exotel plivo increff locus shiprocket delhivery blinkit dunzo rapido ola olaelectric bigbasket
instamojo cashfree paysense kreditbee navi groww indmoney smallcase scripbox fi jupiter niyo open khatabook okcredit
vyapar dukaan bikayi zoomcar yulu bounce truecaller sharechat mohalla dailyhunt pocketfm kukufm stage koo inshorts
remote-first remotely doist-inc hellofresh wellfound angellist automattic invisionapp gitlab-inc""".split()

def probe(slug):
    tries = [("greenhouse", f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"),
             ("lever", f"https://api.lever.co/v0/postings/{slug}?mode=json&limit=1"),
             ("ashby", f"https://api.ashbyhq.com/posting-api/job-board/{slug}"),
             ("smartrecruiters", f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=1"),
             ("workable", f"https://apply.workable.com/api/v1/widget/accounts/{slug}")]
    found = []
    for kind, url in tries:
        try:
            req = urllib.request.Request(url, headers=ns["HEADERS"])
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.loads(r.read().decode("utf-8", "ignore"))
            n = len(d.get("jobs") or d.get("content") or (d if isinstance(d, list) else []) or [])
            if kind == "smartrecruiters":
                n = d.get("totalFound", 0)
            if n:
                found.append((kind, n))
        except Exception:
            pass
        time.sleep(0.2)
    return found

from datetime import datetime, timezone, timedelta
cutoff = datetime.now(timezone.utc) - timedelta(days=ns["MAX_AGE_DAYS"])
rows = []
for slug in dict.fromkeys(CANDIDATES):
    for kind, total in probe(slug):
        ours = other = 0; titles = []
        try:
            for job in ns["READERS"][kind](slug):
                if not job or ns["parse_date"](job["posted"]) < cutoff:
                    continue
                cs = set(job["countries"])
                if cs & OURS: ours += 1
                else: other += 1
                titles.append(f"{job['title']} [{', '.join(job['countries'])}]")
        except Exception as e:
            titles.append("ERROR " + str(e)[:80])
        rows.append((slug, kind, total, ours, other, titles[:6]))
        print(f"{slug:24} {kind:15} open={total:4} pass_ours={ours:2} pass_other={other:2}", flush=True)

print("\n==== BOARDS FOUND, sorted ====")
for slug, kind, total, ours, other, titles in sorted(rows, key=lambda r: (-r[3], -r[4], -r[2])):
    print(f"{slug} | {kind} | open {total} | ours {ours} | other {other}")
    for t in titles: print("    -", t)
