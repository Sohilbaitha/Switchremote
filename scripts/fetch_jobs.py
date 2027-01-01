import csv
import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from world import WORLD

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "jobs.json"
REVIEW_OUT = ROOT / "data" / "review.json"
SOURCES = ROOT / "sources.json"
# We say who we are and where to reach us on every request
HEADERS = {"User-Agent": "SwitchremoteBot/1.0 (+https://switchremote.world/about.html)"}
MAX_AGE_DAYS = 14   # every job leaves the site 14 days after it was posted
MAX_JOBS = 500
# Raise this number whenever the fresher rules below change. Jobs saved under an older number
# are not carried over, so every job on the site has passed the current rules.
RULES = 2

COUNTRIES = {
    "Indonesia": ["indonesia", "jakarta", "surabaya", "bandung", "bali"],
    "Vietnam": ["vietnam", "viet nam", "hanoi", "ho chi minh", "saigon", "da nang"],
    "Malaysia": ["malaysia", "kuala lumpur", "penang", "johor"],
    "Philippines": ["philippines", "manila", "cebu", "makati"],
    "Thailand": ["thailand", "bangkok", "chiang mai"],
    "India": ["india", "bengaluru", "bangalore", "mumbai", "delhi", "hyderabad",
              "pune", "chennai", "gurgaon", "gurugram", "noida"],
}
HOME_COUNTRIES = list(COUNTRIES)
CODES = {"Indonesia": "ID", "Vietnam": "VN", "Malaysia": "MY", "Philippines": "PH", "Thailand": "TH", "India": "IN"}
for _name, _code, _words in WORLD:
    COUNTRIES[_name] = _words
    CODES[_name] = _code
# Place names that contain another country's name, rewritten before we look for countries
PLACE_FIXES = [(r"new mexico", "united states"), (r"new jersey", "united states"), (r"northern ireland", "united kingdom"),
               (r"papua new guinea", "papua-ng"), (r"equatorial guinea", "equatorial-g"), (r"guinea[- ]bissau", "bissau-g"),
               (r"south sudan", "southsudan"), (r"north korea", "northkorea"), (r"dr congo|democratic republic of the congo", "dr-congo"),
               (r"(atlanta|savannah|augusta),? georgia", "united states"), (r"georgia,? (usa?|united states)", "united states")]
COUNTRIES["Papua New Guinea"] = ["papua-ng"]
COUNTRIES["Equatorial Guinea"] = ["equatorial-g"]
COUNTRIES["Guinea-Bissau"] = ["bissau-g"]
COUNTRIES["South Sudan"] = ["southsudan"]
COUNTRIES["North Korea"] = ["northkorea"]
COUNTRIES["DR Congo"] = ["dr-congo"]
GLOBAL = ["worldwide", "anywhere", "global"]
# Asia-only jobs get their own honest label instead of "Anywhere in the World"
ASIA = ["apac", "asia", "asia pacific", "asia-pacific", "southeast asia", "south east asia"]
FRESHER = ["fresher", "freshers", "entry level", "entry-level", "junior", "intern",
           "internship", "trainee", "graduate", "fresh graduate", "fresh graduates",
           "no experience", "no prior experience", "0-1 year", "0-1 years",
           "0-2 years", "less than 1 year", "apprentice"]
SENIOR = ["senior", "sr", "lead", "manager", "director", "principal", "head", "staff", "vp",
          "architect", "chief", "executive", "expert", "ii", "iii", "mid-level", "experienced",
          "leader", "vice president", "president", "commander"]
# Roles that need a licence or past experience, so they are not fresher jobs
# (kept only when the title itself says junior/intern/trainee)
EXPERIENCED = ["consultant", "counsel", "attorney", "lawyer", "accountant", "bookkeeper",
               "controller", "auditor", "drafter", "nurse", "physician", "pharmacist",
               "therapist", "supervisor"]
# Listings that are not one real, open job
NOT_A_JOB = re.compile(r"talent (pool|network|community|hub)|general application|future (opening|opportunit)|"
                       r"\bphd\b|open application|expression of interest|you pick the title", re.I)
# Field jobs (field sales, field marketing) mean travelling to customers, so they are not
# work-from-home even when a company ticks the "remote" box
# Crypto companies and crypto jobs are left out completely
CRYPTO = re.compile(r"crypto|bitcoin|blockchain|web3|\bdefi\b|\bnfts?\b|binance|coinbase|\bkraken\b|"
                    r"\bokx\b|bybit|kucoin|certik|coindcx|coinswitch|wazirx|\btoken(s|omics)?\b|"
                    r"ethereum|solana|\bdao\b|zk[- ]?rollup|on[- ]chain|stablecoin|loopring", re.I)
# The same, for the job description (plain words like "token" are left out here, since
# ordinary software jobs mention auth tokens)
CRYPTO_BODY = re.compile(r"crypto|bitcoin|blockchain|web3|\bdefi\b|ethereum|solana|stablecoin|zk[- ]?rollup", re.I)
# Data labelling / AI annotation work is left out completely (not real fresher careers)
ANNOTATION = re.compile(r"annotat|data[- ]?label|\blabell?(er|ers|ing)\b|\bai (trainer|tutor|rater)s?\b|"
                        r"\braters?\b|search (quality )?evaluator|\brlhf\b|data collection|ai data|"
                        r"\bevaluators?\b|\bassessors?\b|ai (content )?review|content reviewer|"
                        r"ai training|training data|transcri(ber|ption)|(data|video|audio|selfie|collection) contributor", re.I)
# Tutoring and teaching-English-online gigs are left out too
TUTOR = re.compile(r"\btutor(s|ing)?\b|teach(ing)? english|english teacher|esl teacher|"
                   r"online (english )?teacher|language teacher", re.I)
# The same work, spotted in the job description
ANNOTATION_BODY = re.compile(r"annotat|data[- ]?label|\brlhf\b|train(ing)? (ai|llm|language) models?|"
                             r"ai training data|evaluate ai|rate ai|improve ai models?|ai model responses|"
                             r"search (quality )?evaluat", re.I)
# Company boards say "remote" in different ways (Canonical writes "Home based - Worldwide")
REMOTE_WORDS = re.compile(r"remote|home[- ]?based|work from home|work-from-home|\bwfh\b|telecommut", re.I)
FIELD_JOB = re.compile(r"\bfield\b|door[- ]to[- ]door|\bfos\b|on[- ]ground", re.I)
# One company can show at most this many feed jobs, so a single bulk poster cannot fill the board
COMPANY_MAX = 3
# Seniority labels that job feeds attach to a job
LEVEL_HIGH = ["senior", "mid", "mid-level", "midweight", "manager", "director", "executive",
              "lead", "principal"]
LEVEL_OK = ["entry", "entry-level", "junior", "intern", "internship", "graduate", "trainee", "any"]
TECH = ["engineer", "developer", "devops", "sre", "scientist", "analyst", "architect",
        "programmer", "security", "data engineer", "machine learning", "backend", "frontend",
        "full stack", "fullstack", "software"]
BAD = ["registration fee", "security deposit", "pay a fee", "processing fee", "investment required",
       "commission only", "commission-only", "commission based only", "unpaid internship",
       "unpaid position", "unpaid role", "volunteer position", "volunteer role", "no salary",
       "equity only", "pay for training", "training fee"]

# Pay that is only commission (no fixed salary, stipend or hourly pay) is left out.
# A sales job with a base salary plus commission is still fine.
COMMISSION_PAY = re.compile(r"commission[- ](based|basis)|on (a )?commission basis|\b100% commission|"
                            r"straight commission|commission[- ]only|paid (only )?(on|by|in) commission|"
                            r"earn(ings)? (are )?(only )?(from|through) commission", re.I)
FIXED_PAY = re.compile(r"base (salary|pay)|fixed (salary|pay)|\bsalary\b|\bstipend\b|hourly (rate|pay)|"
                       r"per hour|/\s?(hour|hr|month|year)\b|\bper (month|annum|year)\b|\bctc\b|\blpa\b", re.I)
# Earning from people you recruit (multi-level structures) is never a job
RECRUIT_EARN = re.compile(r"(commission|earn|%)[^.]{0,40}\b(affiliates|people|members|partners) you (recruit|refer|bring)", re.I)


def commission_only(text):
    return bool(RECRUIT_EARN.search(text)) or (bool(COMMISSION_PAY.search(text)) and not FIXED_PAY.search(text))


# Adverts for possible future jobs, with no open role behind them
NOT_OPEN = re.compile(r"advertis\w+ potential (job|career|employment) opportunit|not an? (actual|active|current) (job )?(opening|vacancy)", re.I)

# A training course is not a job: it says so itself, and it offers a certificate instead of pay
NO_JOB_AT_END = re.compile(r"(program|programme|course|training) does not guarantee (you )?(a |any )?(job|employment|position|placement)", re.I)
CERTIFICATE = re.compile(r"certificat", re.I)


def is_course(body):
    return bool(NO_JOB_AT_END.search(body) and CERTIFICATE.search(body))


def readable(title):
    """The site is in English, so a title in another script (Japanese, Arabic...) tells our readers nothing."""
    letters = [c for c in title if c.isalpha()]
    return bool(letters) and sum(ord(c) < 0x250 or 0x1E00 <= ord(c) < 0x1F00 for c in letters) * 2 >= len(letters)


def tidy_title(title):
    """Drop internal codes and office codes that some employers put in the title, e.g. "IND_75802732_"
    at the start and "(Lagos, NG, 101001)" or "(IN, India, Virtual, APAC)" at the end."""
    t = re.sub(r"^[A-Z]{2,4}_\d{4,}_\s*", "", title.strip())
    t = re.sub(r"\s*\((?:[^()]*, [A-Z]{2}, [\d-]{3,}|[A-Z]{2}, [A-Z][a-z][^()]*, (?:Virtual|APAC|EMEA|NOAM|LATAM)[^()]*)\)$", "", t)
    t = re.sub(r"\s*\|\s*(?:fully |100% )?remote\s*$", "", t, flags=re.I)   # every job here is remote
    t = re.sub(r"\s+\|\s+", " - ", t)
    return t.strip() or title.strip()


def get(url, headers=None):
    req = urllib.request.Request(url, headers={**HEADERS, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def has(text, words):
    return any(re.search(r"\b" + re.escape(w) + r"\b", text) for w in words)


def clean(text):
    """Plain text of the whole listing (not cut short), so the checks can read all of it."""
    return html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(text or ""))).replace("\xa0", " ")


def countries_for(location):
    t = (location or "").lower()
    for pattern, plain in PLACE_FIXES:
        t = re.sub(r"\b(" + pattern + r")\b", plain, t)
    found = [c for c, w in COUNTRIES.items() if has(t, w)]
    # "Anywhere in France" means France only, not the whole world
    t = re.sub(r"\banywhere in (?!the world)[a-z]+", " ", t)
    if not found and has(t, GLOBAL):
        found = ["Worldwide"]
    if not found and has(t, ASIA):
        found = ["Asia"]
    return found


def title_ok(title):
    """Fresher board rule for titles: no senior roles, no experience-only roles,
    and technical roles only when the title itself says junior/intern/trainee."""
    t = (title or "").lower()
    if has(t, SENIOR) or NOT_A_JOB.search(t) or FIELD_JOB.search(t) or CRYPTO.search(t) or ANNOTATION.search(t) or TUTOR.search(t):
        return False
    if (has(t, TECH) or has(t, EXPERIENCED)) and not has(t, FRESHER):
        return False
    return True


def level_ok(level):
    """Drop a job when the feed itself marks it mid-level or above."""
    lv = (level or "").lower()
    return not (has(lv, LEVEL_HIGH) and not has(lv, LEVEL_OK))


def parse_date(value):
    if isinstance(value, str) and value.strip().isdigit():
        value = float(value)
    if isinstance(value, (int, float)):
        if value > 1e11:
            value /= 1000
        return datetime.fromtimestamp(value, timezone.utc)
    s = str(value).strip().replace("Z", "+00:00").replace(" UTC", "+00:00")
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ---------- fresher rules: read the whole listing ----------
_NUM = r"\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten"
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
          "eight": 8, "nine": 9, "ten": 10}
# "2+ years", "1-3 yrs", "0–1-year", "two years"
YEARS = re.compile(rf"\b({_NUM})\s*(?:\+|plus)?\s*(?:(?:-|\u2013|\u2014|to)\s*(?:{_NUM})\s*\+?)?[\s-]*(?:years?|yrs?)\b", re.I)
# The number counts only when the words around it are about work experience
EXP_NEAR = re.compile(r"experience|\bexp\b|background|track record|worked|working|similar role|"
                      r"professional|hands[- ]on|industry|relevant", re.I)
# "18 years old", "5 years ago", "3-year degree", "1 year contract" are not experience
NOT_EXP = re.compile(r"^\W*(old|of age|ago|in business|in the (market|business)|of (history|growth|operations?|"
                     r"excellence|innovation|service)|contract|fixed|program|programme|course|degree|"
                     r"diploma|warranty|anniversary)", re.I)
# "2-4 years in operations, warehouse or billing roles": experience asked for without the word itself
YEARS_IN = re.compile(r"^\s*(?:of\s+\w+\s+)?(?:in|as)\s+(?!business\b|the (?:market|business)\b|a row\b|operation\b|existence\b|our\b|total\b)", re.I)
YEARS_ASK = re.compile(r"(?:\bat least|\bminimum(?: of)?|\bmin\.?)\W*$", re.I)
UP_TO = re.compile(r"(up ?to|less than|under|below|maximum( of)?|max\.?|no more than|not more than)\W*$", re.I)
# The listing itself says freshers are welcome
EXPLICIT = re.compile(
    r"\bfreshers?\b|\b(fresh|recent|new) (college |university )?grad(uate)?s?\b|"
    r"no (prior |previous |work |working |professional |relevant )?experience (is )?(needed|required|necessary)|"
    r"experience (is )?not (required|necessary|needed|mandatory)|without (any )?(prior |previous )?experience|"
    r"\b0\s*(?:-|\u2013|\u2014|to)\s*[123][\s-]*(?:years?|yrs?)|final[- ]year students?|"
    r"students? (are welcome|can apply|may apply)|campus (hire|hiring|recruitment)", re.I)
# Softer signs that a role is a starting role
WEAK = re.compile(r"entry[- ]level|early[- ]career|early in (your|their) career|\binternships?\b|"
                  r"graduate (program|programme|scheme|trainee|role)|start(ing)? your career|first job", re.I)
WEAK_TITLE = re.compile(r"(?i:\b(associate|assistant|tier ?1|level ?1|l1)\b)|\s(I|1)\s*(\(|-|,|$)")
# Experience asked for without a number
HARD_EXP = re.compile(
    r"(?<!no )(?<!without )(?<!any )\b(previous|prior|proven|demonstrated)\s+(work(ing)?\s+)?experience\b"
    r"(?![^.;\n]{0,70}\b(a plus|preferred|nice to have|not required|not necessary|desirable|"
    r"advantage|bonus|helpful|welcome|optional)\b)|"
    r"\bexperience\s+(is\s+)?(required|a must|mandatory|essential)\b|"
    r"\b(?:and|with|have|has|having) experience in working (?:on|with)\b"
    r"(?![^.;\n]{0,70}\b(?:a plus|preferred|nice to have|not required|added advantage|bonus)\b)", re.I)
# Years of experience asked in other languages (Spanish, Portuguese, French, German, Dutch, Italian,
# Polish, Indonesian, Vietnamese). The English checks cannot read these.
OTHER_YEARS = re.compile(
    r"(\d{1,2})\s*(?:\+|(?:-|\u2013|a|\u00e0|bis|tot|do|sampai|\u0111\u1ebfn)\s*\d{1,2})?\s*\+?\s*"
    r"(?:a\u00f1os?|anos?|ans?|jahren?|jaar|anni|anno|lat|lata|rok|tahun|n\u0103m)\b", re.I)
OTHER_EXP = re.compile(r"experiencia|experi\u00eancia|exp\u00e9rience|erfahrung|ervaring|esperienza|do\u015bwiadcz|"
                       r"pengalaman|kinh nghi\u1ec7m", re.I)
# On-the-job experience asked for in other words: never a fresher job, even if the listing says "early career"
JOB_EXP = re.compile(r"\bexperience\s+(?:\w+\s+){0,2}in an?\s+(?:company|professional|commercial|corporate|production)\s+"
                     r"(?:setting|environment)\b(?![^.;\n]{0,40}\b(?:a plus|preferred|nice to have|not required)\b)", re.I)
# Listings posted by an agency for another company (the real employer is hidden or is "the client")
CLIENT_JOB = re.compile(
    r"\babout the client\b|\bour client(?!s)\b|\bon behalf of (our|a|the|their|its) clients?\b|"
    r"\bhiring (agency|on behalf)\b|\bfor (one of )?our clients?\b|\bclient of ours\b|"
    r"name will be (revealed|disclosed|shared)|\b(staffing|recruitment|recruiting) (agency|firm|company)\b|"
    r"we connect [a-z ]{0,30}talent", re.I)


def exp_years(text):
    """Fewest years of work experience the listing asks for, or None when it gives no number."""
    text = text or ""
    found = []
    for m in YEARS.finditer(text):
        raw = m.group(1).lower()
        n = _WORDS.get(raw, int(raw) if raw.isdigit() else 0)
        before, after = text[max(0, m.start() - 60):m.start()], text[m.end():m.end() + 70]
        asked = YEARS_IN.match(after) and (re.search(r"\d\s*(?:\+|plus|-|\u2013|\u2014|to\b)", m.group(0)) or YEARS_ASK.search(before))
        if n > 10 or NOT_EXP.match(after) or not (asked or EXP_NEAR.search(before + " " + after)):
            continue   # company history ("25 years in business"), age, degree length and so on
        found.append(0 if UP_TO.search(before) else n)
    return min(found) if found else None


def other_language_years(text):
    """Fewest years of experience asked for in a listing that is not in English, or None."""
    found = []
    for m in OTHER_YEARS.finditer(text or ""):
        near = re.split(r"[.;\n]", text[max(0, m.start() - 50):m.start()])[-1] + " " + \
            re.split(r"[.;\n]", text[m.end():m.end() + 50])[0]
        if int(m.group(1)) <= 10 and OTHER_EXP.search(near):
            found.append(int(m.group(1)))
    return min(found) if found else None


def unreadable(text):
    """Mostly in a script the checks cannot read (Japanese, Arabic...), so its demands cannot be judged."""
    letters = [c for c in text or "" if c.isalpha()]
    return sum(ord(c) >= 0x250 and not 0x1E00 <= ord(c) < 0x1F00 for c in letters) * 5 > len(letters)


def fresher_ok(title, text, level=""):
    """True only when a fresher can really apply. Reads the title and the whole listing.
    - 3 or more years asked: never.
    - 2 years asked: only when the listing itself says freshers are welcome.
    - 1 year asked: only with a clear fresher sign (says so, or junior/intern/trainee in the title).
    - No number: experience must not be required in words, and the listing must show some sign
      that it is a starting role. A job that gives no sign at all is left out."""
    title, text = title or "", text or ""
    explicit = bool(EXPLICIT.search(title + " " + text))
    title_fresh = has(title.lower(), FRESHER)
    if JOB_EXP.search(text) or unreadable(text) or (other_language_years(text) or 0) >= 2:
        return False
    years = exp_years(text)
    if years is not None and years >= 3:
        return False
    if years == 2:
        return explicit
    if years == 1:
        return explicit or title_fresh
    if HARD_EXP.search(text) and not (explicit or title_fresh):
        return False
    return bool(explicit or title_fresh or WEAK.search(text + " " + (level or "")) or WEAK_TITLE.search(title))


# ---------- safety rules ----------
# Apply links that real employers almost never use: chat apps, link shorteners, forms, personal email
BAD_LINK = re.compile(
    r"(wa\.me|whatsapp\.com|(^|[/.])t\.me/|telegram\.(me|org)|bit\.ly|tinyurl\.com|cutt\.ly|rb\.gy|"
    r"is\.gd|shorturl\.at|forms\.gle|docs\.google\.com/forms|linktr\.ee|"
    r"mailto:[^ ]*@(gmail|yahoo|hotmail|outlook|ymail|rediffmail)\.)", re.I)
# Phrases that only show up in scams (asking for money, task scams, money mules, chat-app hiring)
SCAM = re.compile(
    r"\b((registration|processing|training|joining|application|onboarding) (fee|charge)s?|"
    r"(security|refundable) deposit|starter kit|pay to (apply|join)|advance payment|"
    r"money transfer agent|payment processing agent|reshipp?ing|package forwarding|"
    r"(like|rate|review) (videos|posts|products|hotels) (and|to) earn|prepaid task|"
    r"(contact|message|text|dm|chat with) (us |me |the recruiter )?(on|via) (whatsapp|telegram)|"
    r"telegram (id|handle|username)|unlimited (income|earning)|earn (rs\.?|inr|₹|\$) ?\d[\d,]* (per|a) day)\b", re.I)
# Names that look like staffing, outsourcing or virtual-assistant agencies. Used only to add a
# note in data/review.json, so such a company is not approved by mistake.
AGENCY = re.compile(r"staff|recruit|agency|agencies|outsourc|offshor|overseas|manpower|placement|talent|"
                    r"\bhire|hiring|consultan|delegate|\bbpo\b|virtual assist|\bvas?\b|remote employee|"
                    r"operationsarmy|workforce|headhunt", re.I)
FEEDS = {"Remotive", "Jobicy", "Himalayas", "Remote OK"}
MIN_TEXT = 300   # feed jobs with almost no description are dropped


def bad_link(*links):
    return any(l and BAD_LINK.search(l) for l in links)


# ---------- small extras shown on the job page ----------

# Headings that start the part about the job itself. Listings usually open with a company
# introduction, which tells a job seeker nothing about the work. The first group is tried first.
ROLE_STARTS = [re.compile(p) for p in (
    r"(?:About (?:the|this) (?:[Rr]ole|[Jj]ob|[Pp]osition|[Oo]pportunity|[Ii]nternship)|(?:Role|Job|Position|Internship) (?:[Oo]verview|[Ss]ummary|[Pp]urpose)"
    r"|ABOUT THE (?:ROLE|JOB|POSITION)|(?:ROLE|JOB|POSITION) (?:OVERVIEW|SUMMARY)|The (?:Role|Opportunity)|THE ROLE)\s*[:\-]?\s+(?=[A-Z\u2022])",
    r"(?:What [Yy]ou(?:['\u2019]ll| [Ww]ill) (?:[Dd]o|[Bb]e [Dd]oing|[Ww]ork [Oo]n)|WHAT YOU(?:['\u2019]LL| WILL) (?:DO|BE DOING)"
    r"|(?:Key |Your |Main |Core )?Responsibilities(?: [Ii]nclude)?|(?:KEY )?RESPONSIBILITIES|WHAT YOU\u2019LL BE RESPONSIBLE FOR)\s*[:\-]?\s+(?=[A-Z\u2022*\-])",
)]


def role_part(text):
    """The listing from the point where it describes the job, or "" when that is not clear."""
    for start in ROLE_STARTS:
        m = start.search(text or "")
        if m:
            rest = re.sub(r"^[\s\u2022*\-]+", "", text[m.end():])
            if len(rest) >= 60:
                return re.sub(r"\s*[\u2022]\s*", " ", rest)
    return ""


def summary_of(text, limit=220):
    """A short extract from the listing, so people can decide whether to open it.
    Kept short on purpose: the full text stays with the employer or job board."""
    t = re.sub(r"[\s\u2022]+", " ", text or "").strip()   # list dots read as clutter in a short extract
    if len(t) < 60:
        return ""
    if len(t) <= limit:
        return t
    cut = t[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if end >= 100:
        return cut[:end + 1]
    return cut[:cut.rfind(" ")].rstrip(",;:-") + "..."


def kind_of(value):
    """Full-time, Part-time and so on, from whatever wording the source uses."""
    value = " ".join(str(v) for v in value) if isinstance(value, list) else str(value or "")
    t = re.sub(r"[^a-z]", "", value.lower())
    for key, label in (("fulltime", "Full-time"), ("parttime", "Part-time"), ("contract", "Contract"),
                       ("freelance", "Freelance"), ("intern", "Internship"), ("temporary", "Temporary")):
        if key in t:
            return label
    return ""


def pay_of(low, high, currency="USD", period="year"):
    """Pay range as the source states it, for example "USD 12,000 to 18,000 a year"."""
    try:
        low, high = float(low or 0), float(high or 0)
    except (TypeError, ValueError):
        return ""
    if low <= 0 and high <= 0:
        return ""
    currency = re.sub(r"[^A-Za-z]", "", str(currency or "USD")).upper()[:3] or "USD"
    per = {"year": "a year", "yearly": "a year", "annual": "a year", "month": "a month",
           "monthly": "a month", "week": "a week", "weekly": "a week", "hour": "an hour",
           "hourly": "an hour"}.get(str(period or "year").lower())
    if not per:
        return ""   # a period we do not know: better no pay than a wrong one
    if per == "a year" and max(low, high) < 1000:
        return ""   # a yearly figure this small is a data mistake at the source
    num = lambda x: f"{x:,.0f}" if x == int(x) else f"{x:,.2f}"
    amount = f"{num(low)} to {num(high)}" if 0 < low < high else num(high or low)
    return f"{currency} {amount} {per}"


def make(title, company, location, url, posted, source, text, need_remote=False, logo="", check="",
         level="", expires=None, about="", kind="", pay=""):
    try:
        full = text or ""
        text = full[:4000]
        if not (title and url and url.startswith("http")):
            return None
        if bad_link(url, check):
            return None
        if source in FEEDS and len(text.strip()) < MIN_TEXT:
            return None
        if need_remote and not REMOTE_WORDS.search(location + " " + title):
            return None
        body = (title + " " + full).lower()
        if not title_ok(title) or not level_ok(level) or has(body, BAD) or SCAM.search(body) or commission_only(body) or \
                ANNOTATION_BODY.search(body) or CRYPTO_BODY.search(body) or NOT_OPEN.search(body) or \
                is_course(body) or not readable(title):
            return None
        # Read the whole listing (requirements are often near the end): fresher jobs only,
        # and nothing posted by an agency for a hidden "client"
        if not fresher_ok(title, full, level) or CLIENT_JOB.search(full):
            return None
        countries = countries_for(location)
        if not countries:
            return None
        short = summary_of(role_part(full) or about or text)
        return {
            "title": tidy_title(title),
            "company": (company or "Company").strip(),
            "countries": countries,
            "url": url,
            "posted": parse_date(posted).isoformat(),
            "source": source,
            "rules": RULES,
            **({"logo": logo} if isinstance(logo, str) and logo.startswith("https://") else {}),
            **({"expires": parse_date(expires).isoformat()} if expires else {}),
            **({"summary": short} if short else {}),
            **({"kind": kind_of(kind)} if kind_of(kind) else {}),
            **({"pay": pay} if isinstance(pay, str) and pay else {}),
        }
    except Exception:
        return None


# ---------- job feeds ----------

def remotive():
    for j in get("https://remotive.com/api/remote-jobs")["jobs"]:
        yield make(j["title"], j["company_name"], j.get("candidate_required_location", ""),
                   j["url"], j["publication_date"], "Remotive",
                   clean(j.get("description")) + " " + j.get("category", ""),
                   logo=j.get("company_logo") or "", about=clean(j.get("description")),
                   kind=j.get("job_type"))


def jobicy():
    seen = set()
    # All remote jobs, then Asia-Pacific and each of our countries as separate calls.
    # Jobicy fair use: keep Jobicy as the source, link to the Jobicy job page, poll at most hourly.
    batch = get("https://jobicy.com/api/v2/remote-jobs?count=100")["jobs"]
    for geo in ("apac", "philippines", "vietnam", "thailand"):   # Jobicy has no slug for the other three
        try:
            batch += get(f"https://jobicy.com/api/v2/remote-jobs?count=50&geo={geo}").get("jobs") or []
        except Exception as e:
            print(f"Jobicy {geo} skipped:", e)
    for j in batch:
        if j.get("id") in seen:
            continue
        seen.add(j.get("id"))
        geo = j.get("jobGeo", "")
        geo = " ".join(geo) if isinstance(geo, list) else geo
        level = j.get("jobLevel", "")
        level = " ".join(level) if isinstance(level, list) else level
        yield make(j["jobTitle"], j["companyName"], geo, j["url"], j["pubDate"], "Jobicy",
                   clean(j.get("jobDescription")) + " " + level,
                   logo=j.get("companyLogo") or "", level=level,
                   about=clean(j.get("jobExcerpt") or j.get("jobDescription")), kind=j.get("jobType"),
                   pay=pay_of(j.get("annualSalaryMin") or j.get("salaryMin"),
                              j.get("annualSalaryMax") or j.get("salaryMax"),
                              j.get("salaryCurrency"), j.get("salaryPeriod") or "year"))


# Himalayas API terms: use applicationLink unchanged for Apply, show Himalayas as the source,
# show the jobs only on our own site (never in feeds or on other platforms), remove expired jobs.
HIMALAYAS = "https://himalayas.app/jobs/api"
HIMALAYAS_PLACES = ["Indonesia", "Vietnam", "Malaysia", "Philippines", "Thailand", "India"]
# Other countries that hire remotely most often. Jobs for the rest still arrive through the
# newest-jobs list, the other feeds and the company career pages.
HIMALAYAS_MORE = ["United States", "Canada", "United Kingdom", "Ireland", "Germany", "Netherlands", "France", "Spain",
                  "Portugal", "Italy", "Poland", "Romania", "Ukraine", "Turkey", "Brazil", "Mexico", "Colombia",
                  "Argentina", "Chile", "Peru", "Nigeria", "Kenya", "South Africa", "Egypt", "Ghana", "Pakistan",
                  "Bangladesh", "Sri Lanka", "Nepal", "Singapore", "Japan", "South Korea", "Australia", "New Zealand",
                  "United Arab Emirates"]


def himalayas_get(url):
    # A free Himalayas API key is optional. Add it as the GitHub secret HIMALAYAS_API_KEY if we get rate limited.
    key = os.environ.get("HIMALAYAS_API_KEY", "").strip()
    return get(url, {"Authorization": "Bearer " + key} if key else None)


def himalayas_job(j):
    if str(j.get("employmentType") or "").lower() == "volunteer":
        return None   # unpaid work is not a job
    places = [p.get("name", "") if isinstance(p, dict) else str(p)
              for p in (j.get("locationRestrictions") or [])]
    loc = " ".join(places) if places else "Worldwide"
    level = j.get("seniority") or []
    level = " ".join(level) if isinstance(level, list) else str(level)
    return make(j["title"], j["companyName"], loc,
                j.get("applicationLink") or j.get("guid"), j.get("pubDate"), "Himalayas",
                clean(j.get("description") or j.get("excerpt")) + " " + level,
                logo=j.get("companyLogo") or "", level=level, expires=j.get("expiryDate"),
                about=clean(j.get("excerpt") or j.get("description")), kind=j.get("employmentType"),
                # The source says if the amount is per hour, month or year. Without that we show no pay.
                pay=pay_of(j.get("minSalary"), j.get("maxSalary"), j.get("currency") or j.get("salaryCurrency"),
                           j["salaryPeriod"]) if j.get("salaryPeriod") else "")


def himalayas():
    """Newest jobs on Himalayas (5 pages of 20)."""
    cursor = None
    for page in range(5):
        if page and not cursor:
            url = f"{HIMALAYAS}?limit=20&offset={page * 20}"   # older paging, if no cursor is sent
        else:
            url = f"{HIMALAYAS}?limit=20" + ("&cursor=" + urllib.parse.quote(str(cursor)) if cursor else "")
        d = himalayas_get(url)
        for j in d.get("jobs") or []:
            yield himalayas_job(j)
        cursor = d.get("nextCursor")


def himalayas_search():
    """Entry-level jobs for each of our countries, plus entry-level jobs open worldwide."""
    queries = [("country=" + urllib.parse.quote(c), 2) for c in HIMALAYAS_PLACES] + [("worldwide=true", 2)]
    queries += [("country=" + urllib.parse.quote(c), 1) for c in HIMALAYAS_MORE]
    worked = 0
    for q, pages in queries:
        for page in range(1, pages + 1):
            time.sleep(0.6)   # go easy on their free API
            try:
                d = himalayas_get(f"{HIMALAYAS}/search?{q}&seniority=Entry-level&sort=recent&page={page}")
            except Exception as e:
                print(f"Himalayas search {q} page {page} skipped:", e)
                break
            worked += 1
            rows = d.get("jobs") or []
            for j in rows:
                yield himalayas_job(j)
            if not rows:
                break
    if not worked:
        raise RuntimeError("no Himalayas search call worked")


def himalayas_closed(url):
    """True only when Himalayas itself says the job is closed or gone."""
    m = re.search(r"himalayas\.app/companies/([^/?#]+)/jobs/([^/?#]+)", url or "")
    if not m:
        return False
    try:
        himalayas_get(f"{HIMALAYAS}/companies/{m.group(1)}/jobs/{m.group(2)}")
        return False
    except urllib.error.HTTPError as e:
        return e.code in (404, 410)
    except Exception:
        return False


def remoteok():
    # Remote OK terms: credit Remote OK and link to the job's Remote OK page (followed link).
    # We do not use the Remote OK logo.
    for j in get("https://remoteok.com/api"):
        if not isinstance(j, dict) or not j.get("position"):
            continue
        yield make(j["position"], j.get("company", ""), j.get("location") or "Worldwide",
                   j.get("url"), j.get("date"), "Remote OK",
                   clean(j.get("description")) + " " + " ".join(j.get("tags") or []),
                   check=j.get("apply_url") or "", about=clean(j.get("description")),
                   pay=pay_of(j.get("salary_min"), j.get("salary_max")))


# ---------- company career pages ----------

# Proper display names for companies whose careers link uses a short code
NAMES = {"automatticcareers": "Automattic", "wikimedia": "Wikimedia Foundation",
         "mozilla": "Mozilla", "supabase": "Supabase", "posthog": "PostHog",
         "gohighlevel": "HighLevel", "sprinto": "Sprinto", "gleanwork": "Glean",
         "elevenlabs": "ElevenLabs", "deel": "Deel", "zapier": "Zapier",
         "gitlab": "GitLab", "branch": "Branch International",
         "remotecom": "Remote", "invisibletech": "Invisible Technologies",
         "pricelabs": "PriceLabs", "canonical": "Canonical", "openai": "OpenAI",
         "clickup": "ClickUp", "twilio": "Twilio", "notion": "Notion",
         "hostinger": "Hostinger",
         "razorpaysoftwareprivatelimited": "Razorpay", "groww": "Groww", "paytm": "Paytm",
         "meesho": "Meesho", "cred": "CRED", "ajaib": "Ajaib",
         "freshprints": "Fresh Prints",
         "workstream": "Workstream",
         "hackerrank": "HackerRank",
         "interviewkickstart": "Interview Kickstart",
         "globalizationpartners": "Globalization Partners",
         "apollo": "Apollo.io",
         "cloudbeds": "Cloudbeds",
         "donorbox": "Donorbox",
         "thumbtack": "Thumbtack",
         "ashby": "Ashby",
         "netomi": "Netomi",
         "levelai": "Level AI",
         "commerceiq": "CommerceIQ",
         "fourkites": "FourKites",
         "g2crowd": "G2",
         "backblaze": "Backblaze",
         "sumologic": "Sumo Logic",
         "acquia": "Acquia",
         "yugabyte": "Yugabyte",
         "minio": "MinIO",
         "techholding": "Tech Holding",
         "onesignal": "OneSignal",
         "customerio": "Customer.io",
         "opensesame": "OpenSesame",
         "doitintl": "DoiT",
         "chainguard": "Chainguard",
         "coda": "Coda",
         "remofirst": "RemoFirst",
         "drivetrain": "Drivetrain",
         "prox-works": "Proximity Works",
         "elastic": "Elastic",
         "cloudflare": "Cloudflare",
         "khanacademy": "Khan Academy",
         "postman": "Postman",
         "jumpcloud": "JumpCloud",
         "yipitdata": "YipitData",
         "doist": "Doist",
         "helpscout": "Help Scout",
         "hotjar": "Hotjar",
         "xendit": "Xendit",
         "paymongo": "PayMongo", "preply": "Preply", "canva": "Canva", "freshworks": "Freshworks", "360dialog-gmbh": "360dialog"}


def nice(slug, fallback=None):
    return NAMES.get(slug.lower()) or fallback or slug.replace("-", " ").title()


def greenhouse(slug):
    for j in get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")["jobs"]:
        yield make(j["title"], nice(slug, j.get("company_name")),
                   (j.get("location") or {}).get("name", ""), j["absolute_url"],
                   j.get("first_published") or j["updated_at"], "Company site",
                   clean(j.get("content")), need_remote=True)


def lever(slug):
    for j in get(f"https://api.lever.co/v0/postings/{slug}?mode=json"):
        loc = (j.get("categories") or {}).get("location", "") or ""
        if j.get("workplaceType") == "remote":
            loc += " remote"
        # Lever keeps the requirements in "lists", outside the main description
        parts = [j.get("descriptionPlain", "")]
        for part in j.get("lists") or []:
            parts.append(part.get("text", "") + " " + clean(part.get("content", "")))
        parts.append(j.get("additionalPlain", ""))
        yield make(j["text"], nice(slug), loc, j["hostedUrl"], j["createdAt"], "Company site",
                   " ".join(parts), need_remote=True,
                   kind=(j.get("categories") or {}).get("commitment"))


def ashby(slug):
    for j in get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")["jobs"]:
        if j.get("isListed") is False:
            continue   # Ashby: unlisted jobs are for direct links only, not for job lists
        if (j.get("workplaceType") or "").lower() in ("hybrid", "onsite"):
            continue   # "isRemote" can be true for a job that still has office days
        places = [j.get("location") or ""]
        for s in j.get("secondaryLocations") or []:
            places.append(s.get("location", "") if isinstance(s, dict) else str(s))
        loc = " ".join(places) + (" remote" if j.get("isRemote") else "")
        yield make(j["title"], nice(slug), loc,
                   j.get("jobUrl") or j.get("applyUrl"), j.get("publishedAt"), "Company site",
                   j.get("descriptionPlain") or clean(j.get("descriptionHtml")), need_remote=True,
                   kind=j.get("employmentType"))


def workable(slug):
    url = f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true"
    try:
        d = get(url)
    except urllib.error.HTTPError as e:
        if e.code != 429:
            raise
        time.sleep(30)   # asked too often: wait as requested and try once more
        d = get(url)
    # A job open in several countries comes as one row per country with the same link: join them
    rows = {}
    for j in d.get("jobs", []):
        loc = ", ".join(x for x in [j.get("city"), j.get("state"), j.get("country")] if x)
        if j.get("telecommuting"):
            loc += " remote"
        rows.setdefault(j.get("url") or j.get("shortlink"), (j, []))[1].append(loc)
    for link, (j, places) in rows.items():
        yield make(j["title"], nice(slug, d.get("name")), ", ".join(places), link,
                   j.get("published_on") or j.get("created_at"), "Company site",
                   clean(j.get("description")) + " " + clean(j.get("requirements")),
                   need_remote=True, kind=j.get("employment_type"))


def recruitee(slug):
    for j in get(f"https://{slug}.recruitee.com/api/offers/").get("offers", []):
        loc = " ".join(x for x in [j.get("location"), j.get("city"), j.get("country")] if x)
        if j.get("remote"):
            loc += " remote"
        yield make(j["title"], j.get("company_name") or slug, loc, j.get("careers_url"),
                   j.get("published_at") or j.get("created_at"), "Company site",
                   clean(j.get("description")) + " " + clean(j.get("requirements")), need_remote=True)


SR_COUNTRIES = {code.lower(): name for name, code in CODES.items()}


def smartrecruiters(slug):
    """SmartRecruiters public Posting API: the same public feed that fills a company's own careers page.
    The list has no description, so we open a job only after it passes the remote, country and
    title checks, and at most 40 jobs per company."""
    base = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
    opened = 0
    for offset in (0, 100, 200, 300, 400):
        rows = get(f"{base}?limit=100&offset={offset}").get("content") or []
        for p in rows:
            loc = p.get("location") or {}
            country = SR_COUNTRIES.get(str(loc.get("country") or "").lower())
            title = p.get("name") or ""
            if not (loc.get("remote") and country and title_ok(title)) or opened >= 40:
                continue
            opened += 1
            try:
                d = get(f"{base}/{p['id']}")
            except Exception:
                continue
            sections = ((d.get("jobAd") or {}).get("sections") or {}).values()
            text = " ".join(clean((x or {}).get("text")) for x in sections)
            level = (p.get("experienceLevel") or {}).get("label") or ""
            yield make(title, nice(slug, (p.get("company") or {}).get("name")), country + " remote",
                       d.get("postingUrl") or f"https://jobs.smartrecruiters.com/{slug}/{p['id']}",
                       p.get("releasedDate"), "Company site", text + " " + level, need_remote=True,
                       level=level, about=text, kind=(p.get("typeOfEmployment") or {}).get("label"))
        if len(rows) < 100:
            break


# ---------- employer jobs from the Google Form sheet ----------

EMPLOYER_MAX_AGE_DAYS = MAX_AGE_DAYS   # employer jobs follow the same 14-day rule
FORM_COUNTRIES = {"worldwide": "Worldwide", "indonesia": "Indonesia", "vietnam": "Vietnam",
                  "malaysia": "Malaysia", "philippines": "Philippines",
                  "thailand": "Thailand", "india": "India", "philipines": "Philippines",
                  **{name.lower().replace(" ", ""): name for name in CODES}}


def get_text(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8-sig")


def sheet_date(value):
    """Form timestamps look like 5/11/2026 18:20:15, and the sheet may write day or month first.
    Take the newest reading that is not in the future, so a job can never look newer than it is
    and always leaves after 14 days."""
    now = datetime.now(timezone.utc)
    try:
        date_part, _, time_part = value.strip().partition(" ")
        a, b, year = [int(x) for x in date_part.split("/")]
        h, m, sec = ([int(x) for x in time_part.split(":")] + [0, 0, 0])[:3]
        options = []
        for day, month in ((a, b), (b, a)):
            try:
                d = datetime(year, month, day, h, m, sec, tzinfo=timezone.utc)
            except ValueError:
                continue
            if d <= now + timedelta(days=1):
                options.append(min(d, now))
        return max(options) if options else now
    except Exception:
        return now


def employer_sheet(url):
    cutoff = datetime.now(timezone.utc) - timedelta(days=EMPLOYER_MAX_AGE_DAYS)
    rows = list(csv.reader(io.StringIO(get_text(url))))
    for row in rows[1:]:
        row = [c.strip() for c in row] + [""] * 5
        stamp, company, title, country, link = row[:5]
        place = FORM_COUNTRIES.get(country.lower().replace(" ", ""))
        if link and not link.startswith("http") and "." in link and " " not in link:
            link = "https://" + link
        if not (company and title and place and link.startswith("http")):
            continue
        posted = sheet_date(stamp)
        if posted < cutoff:
            continue
        # Pay written inside the title, e.g. "Data Analyst Intern (paid, INR 45,000 a month)", goes in the pay line
        pay = ""
        m = re.search(r"\s*\(([^()]*\b(?:INR|USD|EUR|Rs\.?|IDR|PHP|VND|MYR|THB)\s*\d[^()]*)\)\s*$", title, re.I)
        if m:
            pay = re.sub(r"^\s*paid\s*[,:-]?\s*", "", m.group(1), flags=re.I).strip()
            title = title[:m.start()].strip()
        yield {"title": title, "company": company, "countries": [place], "url": link,
               "posted": posted.isoformat(), "source": "Employer",
               **({"pay": pay} if pay else {}),
               **({"kind": "Internship"} if re.search(r"\bintern(ship)?\b", title, re.I) else {})}


READERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby,
           "workable": workable, "recruitee": recruitee, "smartrecruiters": smartrecruiters}


def detect(link):
    u = urllib.parse.urlparse(link.strip())
    host = u.netloc.lower()
    parts = [p for p in u.path.split("/") if p]
    first = parts[0] if parts else ""
    if "greenhouse.io" in host and first and first != "embed":
        return "greenhouse", first
    if host.endswith("lever.co") and first:
        return "lever", first
    if host.endswith("ashbyhq.com") and first:
        return "ashby", first
    if host.endswith("workable.com") and first:
        return "workable", first
    if host.endswith(".recruitee.com"):
        return "recruitee", host.split(".")[0]
    if host.endswith("smartrecruiters.com") and first:
        return "smartrecruiters", first
    return None, None


def job_key(job):
    """Same company + same title = same job, even if one source adds "(Remote)" to the title."""
    title = re.sub(r"\([^)]*\)", " ", job.get("title", "").lower())
    title = re.sub(r"\b(remote|wfh|work from home|home based|home-based)\b", " ", title)
    return (re.sub(r"\W+", " ", job.get("company", "").lower()).strip(), re.sub(r"\W+", " ", title).strip())


def company_key(name):
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


def is_approved(name, approved):
    """Job-board jobs are shown only for companies on our approved list (sources.json).
    "Honeywell International Inc." matches the entry "honeywell"; short entries must match fully."""
    key = company_key(name)
    return any(key == a or (len(a) >= 8 and key.startswith(a + " ")) for a in approved)


REVIEW = {}   # companies seen on job boards that are not on the approved list yet


def own_page_companies(cfg):
    """Companies whose own careers page we read directly. For these, a job from a job board is
    shown only if the company's own page has it too, so old or unlisted board posts do not appear."""
    approved = {company_key(a): a for a in cfg.get("approved_companies", []) if a.strip()}
    sites = {k.lower(): v for k, v in cfg.get("company_sites", {}).items()}
    names = set()
    for url in cfg.get("companies", []):
        slug = url.rstrip("/").split("/")[-1].lower()
        dom = sites.get(slug, "")
        for cand in (slug, dom.split(".")[0] if dom else ""):
            k = company_key(cand)
            if k:
                names.add(k)
                # match approved names written differently, e.g. "razorpay" and "Razorpay"
                for a in approved:
                    if a.replace(" ", "") == k.replace(" ", ""):
                        names.add(a)
    return names


def final_pass(all_jobs, cfg, now):
    """Safety pass on everything, including jobs kept from earlier refreshes."""
    own_pages = own_page_companies(cfg)
    # Whole-word match, so blocking "Turing" does not also block a "Manufacturing" company
    blocked = [re.compile(r"(?<![a-z0-9])" + re.escape(b.strip().lower()) + r"(?![a-z0-9])")
               for b in cfg.get("blocked_companies", []) if b.strip()]
    approved = {company_key(a) for a in cfg.get("approved_companies", []) if a.strip()}
    clean_jobs, per_agency, dropped = [], {}, 0
    # The same job often comes from two sources. Keep one copy, preferring the employer's own post
    # or the company's own career page over a job feed.
    rank = {"Employer": 0, "Company site": 1}
    seen_jobs = set()
    ordered = sorted(all_jobs, key=lambda j: j["posted"], reverse=True)
    ordered.sort(key=lambda j: rank.get(j.get("source"), 2))
    keep = []
    for job in ordered:
        key = job_key(job)
        if key in seen_jobs:
            dropped += 1
            continue
        seen_jobs.add(key)
        keep.append(job)
    for job in sorted(keep, key=lambda j: j["posted"], reverse=True):
        name = job.get("company", "").lower()
        if any(b.search(name) for b in blocked) or bad_link(job.get("url")):
            dropped += 1
            continue
        if job.get("source") != "Employer" and (CRYPTO.search(name) or ANNOTATION.search(name) or TUTOR.search(name)):
            dropped += 1
            continue
        # Past the closing date the source gave us
        if job.get("expires") and parse_date(job["expires"]) < now:
            dropped += 1
            continue
        # Title rules also apply to jobs kept from earlier refreshes
        if job.get("source") != "Employer" and not title_ok(job.get("title")):
            dropped += 1
            continue
        if job.get("source") in FEEDS:
            # We read this company's own careers page, so only its own posts count
            if company_key(job.get("company", "")) in own_pages or company_key(job.get("company", "")).replace(" ", "") in {n.replace(" ", "") for n in own_pages}:
                dropped += 1
                continue
            if not is_approved(name, approved):
                r = REVIEW.setdefault(job.get("company", ""), {"jobs": 0, "example": job.get("title", ""),
                                                               "link": job.get("url", ""),
                                                               "source": job.get("source", "")})
                r["jobs"] += 1
                if AGENCY.search(name):
                    r["note"] = "name looks like a staffing or outsourcing agency"
                dropped += 1
                continue
            per_agency[name] = per_agency.get(name, 0) + 1
            if per_agency[name] > COMPANY_MAX:
                dropped += 1
                continue
        clean_jobs.append(job)
    print(f"Safety pass removed {dropped} jobs")

    return clean_jobs


def page_gone(job):
    """True only when the apply page itself says the job is gone (404 or 410).
    Any other answer, or none, keeps the job. Himalayas has its own check and refuses this one."""
    if job.get("source") == "Himalayas":
        return False
    try:
        with urllib.request.urlopen(urllib.request.Request(job["url"], headers=HEADERS), timeout=20):
            return False
    except urllib.error.HTTPError as e:
        return e.code in (404, 410)
    except Exception:
        return False


def main():
    cfg = json.loads(SOURCES.read_text())
    tasks = [("Remotive", remotive), ("Jobicy", jobicy), ("Himalayas", himalayas),
             ("Himalayas entry-level search", himalayas_search), ("Remote OK", remoteok)]
    for link in cfg.get("companies", []):
        kind, slug = detect(link)
        if kind:
            tasks.append((f"{kind}:{slug}".lower(), lambda k=kind, s=slug: READERS[k](s)))
        else:
            print("UNKNOWN careers link (skipped):", link)

    sites = {k.lower(): v for k, v in cfg.get("company_sites", {}).items()}
    found = {}
    succeeded = 0
    boards_ok = set()   # company boards that answered this time
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=MAX_AGE_DAYS)

    def fresh(job):
        return parse_date(job["posted"]) >= cutoff

    def board_of(job):
        if job.get("board"):
            return job["board"]
        kind, slug = detect(job.get("url", ""))
        return f"{kind}:{slug}".lower() if kind else None

    for name, task in tasks:
        kept = 0
        is_board = ":" in name
        try:
            for job in task():
                if job and fresh(job):
                    if is_board:
                        job["board"] = name
                        # No logo of our own making for company-site jobs: the card shows the first letter
                    found[job["url"]] = job
                    kept += 1
            succeeded += 1
            if is_board:
                boards_ok.add(name)
            print(f"OK    {name}: {kept} matching jobs")
        except Exception as e:
            print(f"FAIL  {name}: {e}")

    if cfg.get("sheet"):
        kept = 0
        try:
            for job in employer_sheet(cfg["sheet"]):
                found[job["url"]] = job
                kept += 1
            succeeded += 1
            print(f"OK    employer form: {kept} approved jobs")
        except Exception as e:
            print(f"FAIL  employer form: {e}")

    # Keep jobs from earlier refreshes until they are MAX_AGE_DAYS old.
    # Feeds only return their newest jobs, so without this good jobs vanish after a few hours.
    # Employer jobs are not carried over: they always follow the Sheet.
    # Company jobs are not carried over when their board answered: if the job is no longer
    # on the company's own board, it is closed.
    carried = closed = checks = 0
    if OUT.exists():
        try:
            for job in json.loads(OUT.read_text()).get("jobs", []):
                if job.get("source") == "Employer" or job.get("url") in found or not fresh(job):
                    continue
                if job.get("rules") != RULES:
                    continue   # checked under older, looser rules: show it again only if it passes today
                if job.get("source") == "Company site":
                    board = board_of(job)
                    # Gone from a board that answered
                    if board in boards_ok:
                        closed += 1
                        continue
                # Himalayas tells us when a job has closed, so ask before keeping an old one
                if job.get("source") == "Himalayas" and checks < 40:
                    checks += 1
                    if himalayas_closed(job.get("url")):
                        closed += 1
                        continue
                found[job["url"]] = job
                carried += 1
        except Exception as e:
            print("Could not read old jobs:", e)
    print(f"Kept {carried} jobs from earlier refreshes, removed {closed} that have closed")

    jobs = final_pass(found.values(), cfg, now)[:MAX_JOBS]
    gone = [j for j in jobs if page_gone(j)]
    for j in gone:
        print("CLOSED", j["company"], "-", j["title"])
    jobs = [j for j in jobs if j not in gone]
    if (succeeded == 0 or not jobs) and OUT.exists():
        print("No sources worked or nothing matched, keeping the old file.")
        return
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(
        {"updated": datetime.now(timezone.utc).isoformat(),
         # Two-letter codes of the countries in this list, so the site can show their flags
         "codes": {c: CODES[c] for j in jobs for c in j["countries"] if c in CODES},
         "jobs": jobs}, ensure_ascii=False))
    print(len(jobs), "jobs saved")
    # Companies waiting for a check. Add a name to "approved_companies" in sources.json to show its jobs.
    REVIEW_OUT.write_text(json.dumps(
        [{"company": c, **v} for c, v in sorted(REVIEW.items(), key=lambda x: x[0].lower())],
        ensure_ascii=False, indent=1))
    print(len(REVIEW), "companies waiting for review (data/review.json)")


main()
