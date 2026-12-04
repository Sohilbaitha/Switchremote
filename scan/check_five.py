import sys, re, json, urllib.parse
sys.path.insert(0, "scripts")
import importlib.util
spec = importlib.util.spec_from_file_location("fj", "scripts/fetch_jobs.py")
src = open("scripts/fetch_jobs.py").read().split("\nif __name__")[0]
src = src.split("\ndef main(")[0]
ns = {"__name__": "fj", "__file__": "scripts/fetch_jobs.py"}
exec(compile(src, "fetch_jobs.py", "exec"), ns)
WANT = ["atlys", "bosch", "abbott", "luxury presence", "finmid"]
seen = set()
def show(src_name, title, company, extra, desc):
    key = (company, title)
    if key in seen: return
    seen.add(key)
    print("=" * 70)
    print(src_name, "|", company, "|", title)
    print(json.dumps(extra, ensure_ascii=False))
    d = re.sub(r"<[^>]+>", " ", desc or ""); d = re.sub(r"\s+", " ", d)
    for w in ["remote", "hybrid", "office", "on-site", "onsite", "relocat", "year", "experience", "located", "based in", "stipend", "salary", "graduate", "student", "visa", "work from"]:
        for m in re.finditer(w, d, re.I):
            print("  ..", d[max(0, m.start()-110):m.end()+110].strip())
            break
    print("  FULL:", d[:3000])
H = ns["HIMALAYAS"]
for c in ns["HIMALAYAS_PLACES"] + [None]:
    q = ("country=" + urllib.parse.quote(c)) if c else "worldwide=true"
    for page in (1, 2):
        try:
            d = ns["himalayas_get"](f"{H}/search?{q}&seniority=Entry-level&sort=recent&page={page}")
        except Exception as e:
            print("skip", q, e); break
        for j in d.get("jobs") or []:
            if any(w in (j.get("companyName") or "").lower() for w in WANT):
                show("Himalayas", j["title"], j["companyName"],
                     {k: j.get(k) for k in ["locationRestrictions", "timezoneRestrictions", "employmentType", "seniority", "minSalary", "maxSalary", "currency", "pubDate", "expiryDate", "applicationLink"]},
                     j.get("description"))
try:
    d = ns["get"]("https://jobicy.com/api/v2/remote-jobs?count=100")
    for j in d.get("jobs") or []:
        if "luxury presence" in (j.get("companyName") or "").lower():
            show("Jobicy", j.get("jobTitle"), j.get("companyName"),
                 {k: j.get(k) for k in ["jobGeo", "jobLevel", "jobType", "annualSalaryMin", "annualSalaryMax", "url"]}, j.get("jobDescription"))
except Exception as e:
    print("jobicy", e)
