import re, json, time
from collections import Counter, defaultdict
src = open("scripts/fetch_jobs.py").read()
src = src[:src.rstrip().rfind("\nmain()")]
ns = {"__name__": "fj", "__file__": "scripts/fetch_jobs.py"}
exec(compile(src, "fetch_jobs.py", "exec"), ns)

NEW = {
 "Singapore": ["singapore"], "Sri Lanka": ["sri lanka", "colombo"], "Nepal": ["nepal", "kathmandu"],
 "Pakistan": ["pakistan", "karachi", "lahore", "islamabad"], "Bangladesh": ["bangladesh", "dhaka"],
 "Nigeria": ["nigeria", "lagos", "abuja"], "Kenya": ["kenya", "nairobi"], "South Africa": ["south africa", "cape town", "johannesburg"],
 "Egypt": ["egypt", "cairo"], "Ghana": ["ghana", "accra"],
 "Brazil": ["brazil", "brasil", "sao paulo"], "Mexico": ["mexico", "méxico"], "Colombia": ["colombia", "bogota"],
 "Argentina": ["argentina", "buenos aires"], "Chile": ["chile", "santiago"], "Peru": ["peru", "lima"],
 "Poland": ["poland", "warsaw", "krakow"], "Romania": ["romania", "bucharest"], "Ukraine": ["ukraine", "kyiv"],
 "Portugal": ["portugal", "lisbon"], "Spain": ["spain", "madrid", "barcelona"], "Germany": ["germany", "berlin", "munich"],
 "United Kingdom": ["united kingdom", "uk", "england", "london"], "Ireland": ["ireland", "dublin"],
 "Netherlands": ["netherlands", "amsterdam"], "United States": ["united states", "usa", "u.s."],
 "Canada": ["canada", "toronto", "vancouver"], "Australia": ["australia", "sydney", "melbourne"],
 "Japan": ["japan", "tokyo"], "South Korea": ["south korea", "korea", "seoul"], "Turkey": ["turkey", "türkiye", "istanbul"],
 "United Arab Emirates": ["united arab emirates", "uae", "dubai"], "Saudi Arabia": ["saudi arabia", "riyadh"],
}
ns["COUNTRIES"].update(NEW)
ns["HIMALAYAS_PLACES"][:] = list(ns["COUNTRIES"].keys())
# slow down Himalayas calls a little
_g = ns["himalayas_get"]
def slow(url):
    time.sleep(0.6); return _g(url)
ns["himalayas_get"] = slow
ns["SR_COUNTRIES"].update({"sg": "Singapore", "lk": "Sri Lanka", "np": "Nepal", "pk": "Pakistan", "bd": "Bangladesh",
  "ng": "Nigeria", "ke": "Kenya", "za": "South Africa", "eg": "Egypt", "br": "Brazil", "mx": "Mexico", "co": "Colombia",
  "ar": "Argentina", "pl": "Poland", "ro": "Romania", "gb": "United Kingdom", "us": "United States", "ca": "Canada",
  "au": "Australia", "de": "Germany", "es": "Spain", "pt": "Portugal"})

cfg = json.loads(ns["SOURCES"].read_text())
tasks = [("Remotive", ns["remotive"]), ("Jobicy", ns["jobicy"]), ("Himalayas", ns["himalayas"]),
         ("Himalayas search", ns["himalayas_search"]), ("Remote OK", ns["remoteok"])]
for link in cfg.get("companies", []):
    kind, slug = ns["detect"](link)
    if kind:
        tasks.append((f"{kind}:{slug}".lower(), lambda k=kind, s=slug: ns["READERS"][k](s)))
from datetime import datetime, timezone, timedelta
now = datetime.now(timezone.utc); cutoff = now - timedelta(days=ns["MAX_AGE_DAYS"])
found = {}
for name, task in tasks:
    try:
        n = 0
        for job in task():
            if job and ns["parse_date"](job["posted"]) >= cutoff:
                found[job["url"]] = job; n += 1
        print("OK", name, n)
    except Exception as e:
        print("FAIL", name, e)

strict = ns["final_pass"](list(found.values()), cfg, now)
ns["is_approved"] = lambda name, approved: True
loose = ns["final_pass"](list(found.values()), cfg, now)

def per_country(jobs):
    c = Counter()
    for j in jobs:
        for k in j["countries"]:
            c[k] += 1
    return c
A, B = per_country(strict), per_country(loose)
order = sorted(set(A) | set(B), key=lambda k: (-A[k], -B[k], k))
print("\n==== RESULT (last 14 days) ====")
print(f"{'Country':22} approved  all-companies")
for k in order:
    print(f"{k:22} {A[k]:8}  {B[k]:8}")
print("\n==== companies per country (all-companies, top 8) ====")
byc = defaultdict(Counter)
for j in loose:
    for k in j["countries"]:
        byc[k][j["company"] + " (" + j["source"] + ")"] += 1
for k in order:
    print(k, "|", "; ".join(f"{n} x{c}" for n, c in byc[k].most_common(8)))
print("\n==== approved jobs, new countries ====")
for j in strict:
    if any(k in NEW for k in j["countries"]):
        print(j["countries"], "|", j["company"], "|", j["title"], "|", j["source"])
