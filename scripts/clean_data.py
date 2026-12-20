"""
clean_data.py
-------------
Validates the raw library export, cleans it with documented, reproducible
rules, then re-runs exactly the same checks on the cleaned data.

Input : data/raw/{members,books,loans}.json
Output: data/clean/{members,books,loans}.json       (MongoDB Extended JSON, dates as $date)
        data/rejected/loans_rejected.json            (records that could not be repaired)
        outputs/validation_before.csv / validation_after.csv
        outputs/cleaning_log.csv
        outputs/reconciliation.txt

Run:  python scripts/clean_data.py
"""

import csv
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW, CLEAN, REJ, OUT = (ROOT / "data" / "raw", ROOT / "data" / "clean",
                        ROOT / "data" / "rejected", ROOT / "outputs")
for p in (CLEAN, REJ, OUT):
    p.mkdir(parents=True, exist_ok=True)

SNAPSHOT = date(2025, 7, 1)
PERIOD = (date(2025, 1, 1), date(2025, 6, 30))
LOAN_DAYS, RENEWAL_DAYS, MAX_RENEWALS, FINE_PER_DAY = 14, 7, 2, 5
MEMBER_TYPES = {"student", "adult", "senior"}
MEMBER_STATUS = {"active", "suspended"}
GENRES = {"Fiction", "Science Fiction", "Mystery", "Biography", "History",
          "Science", "Children", "Self-Help", "Technology", "Poetry"}
LOAN_STATUS = {"returned", "on_loan", "overdue"}
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EMAIL = re.compile(r"^[a-z0-9._]+@[a-z0-9.-]+\.[a-z]{2,}$")


def load(name):
    return json.loads((RAW / f"{name}.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ helpers
def parse_date(v):
    """Accepts date objects and the three formats found in the export."""
    if v is None or isinstance(v, date):
        return v
    v = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%b %d, %Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    return None


def is_proper_date(v):
    """clean data holds real dates; raw data holds strings that must be ISO."""
    return isinstance(v, date) or (isinstance(v, str) and bool(ISO.match(v)))


def parse_money(v):
    if isinstance(v, (int, float)):
        return v
    if v is None:
        return None
    s = re.sub(r"[₹,\s]|Rs\.?", "", str(v))
    return int(s) if re.fullmatch(r"-?\d+", s) else None


def isbn_ok(s):
    if not (isinstance(s, str) and re.fullmatch(r"\d{13}", s)):
        return False
    return sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(s)) % 10 == 0


def ws_bad(s):
    return isinstance(s, str) and (s != s.strip() or "  " in s)


def policy_due(issue, n_renewals):
    return issue + timedelta(days=LOAN_DAYS + RENEWAL_DAYS * n_renewals)


def policy_fine(due, ret):
    return FINE_PER_DAY * max(0, (ret - due).days) if (due and ret) else 0


def policy_status(ret, due):
    if ret:
        return "returned"
    return "overdue" if due and due < SNAPSHOT else "on_loan"


# ------------------------------------------------------------------ checks
def run_checks(members, books, loans):
    """Returns a list of (area, check, rule, n_issues, example_ids). Same code for raw & clean."""
    res = []

    def add(area, check, rule, bad, kind="issue"):
        ids = [x["_id"] for x in bad]
        res.append({"collection": area, "check": check, "rule": rule, "type": kind,
                    "count": len(ids), "examples": " ".join(ids[:5])})

    # -------- members
    c = Counter(m["_id"] for m in members)
    add("members", "Duplicate _id", "_id unique", [m for m in members if c[m["_id"]] > 1])
    key = lambda m: str(m.get("email") or "").strip().lower()
    c = Counter(key(m) for m in members)
    add("members", "Duplicate person (same e-mail, case/space-insensitive)",
        "one member per e-mail", [m for m in members if c[key(m)] > 1])
    add("members", "E-mail missing or malformed", "lower-case, valid pattern",
        [m for m in members if not (isinstance(m.get("email"), str) and EMAIL.match(m["email"]))])
    add("members", "memberType not an allowed value", f"in {sorted(MEMBER_TYPES)}",
        [m for m in members if m.get("memberType") not in MEMBER_TYPES])
    add("members", "status not an allowed value", f"in {sorted(MEMBER_STATUS)}",
        [m for m in members if m.get("status") not in MEMBER_STATUS])
    add("members", "phone wrong type (not text)", "string of 10 digits or null",
        [m for m in members if m.get("phone") is not None and not isinstance(m["phone"], str)])
    add("members", "phone not 10 digits", "^[6-9][0-9]{9}$",
        [m for m in members if m.get("phone") is not None
         and not re.fullmatch(r"[6-9]\d{9}", str(m["phone"]))])
    add("members", "phone missing (null)", "allowed: member chose not to give a phone",
        [m for m in members if m.get("phone") is None], "info (valid missing)")
    add("members", "joinDate not a proper date / non-ISO text", "date type (YYYY-MM-DD)",
        [m for m in members if not is_proper_date(m.get("joinDate"))])
    add("members", "joinDate implausible", "2015-01-01 <= joinDate <= snapshot",
        [m for m in members if (d := parse_date(m.get("joinDate"))) is None
         or not (date(2015, 1, 1) <= d <= SNAPSHOT)])
    add("members", "name has extra spaces", "trimmed, single spaces",
        [m for m in members if ws_bad(m.get("name"))])

    # -------- books
    c = Counter(b["_id"] for b in books)
    add("books", "Duplicate _id", "_id unique", [b for b in books if c[b["_id"]] > 1])
    c = Counter(b.get("isbn") for b in books)
    add("books", "Duplicate title record (same ISBN)", "one record per ISBN",
        [b for b in books if c[b.get("isbn")] > 1])
    add("books", "ISBN invalid", "13 digits + valid check digit",
        [b for b in books if not isbn_ok(b.get("isbn"))])
    add("books", "genre not an allowed value", "one of 10 controlled genres",
        [b for b in books if b.get("genre") not in GENRES])
    add("books", "price wrong type (text)", "number (INR) or null",
        [b for b in books if b.get("price") is not None and not isinstance(b["price"], (int, float))])
    add("books", "price negative", "price >= 0",
        [b for b in books if (p := parse_money(b.get("price"))) is not None and p < 0])
    add("books", "price missing (null)", "allowed: purchase price unknown",
        [b for b in books if b.get("price") is None], "info (valid missing)")
    prices = sorted(p for b in books if (p := parse_money(b.get("price"))) and p > 0)
    q1, q3 = prices[len(prices) // 4], prices[3 * len(prices) // 4]
    add("books", f"price outlier (> Q3 + 3*IQR = {q3 + 3 * (q3 - q1)})", "investigate, do not delete",
        [b for b in books if (p := parse_money(b.get("price"))) and p > q3 + 3 * (q3 - q1)],
        "info (investigated)")
    add("books", "publishedYear implausible", "1450 <= year <= 2025",
        [b for b in books if b.get("publishedYear") is not None
         and not (1450 <= b["publishedYear"] <= 2025)])
    add("books", "title has extra spaces", "trimmed, single spaces",
        [b for b in books if ws_bad(b.get("title"))])
    add("books", "authors array empty", "at least 1 author",
        [b for b in books if not b.get("authors")])
    add("books", "copies array empty", "at least 1 copy", [b for b in books if not b.get("copies")])
    cc = Counter(cp["copyId"] for b in books for cp in b.get("copies", []))
    add("books", "copyId used by more than one copy", "copyId unique library-wide",
        [b for b in books if any(cc[cp["copyId"]] > 1 for cp in b.get("copies", []))])
    add("books", "copyId does not start with its book _id", "copyId = <bookId>-C<n>",
        [b for b in books if any(not cp["copyId"].startswith(b["_id"] + "-")
                                 for cp in b.get("copies", []))])

    # -------- loans
    mids = {m["_id"] for m in members}
    bcopies = {b["_id"]: {cp["copyId"] for cp in b.get("copies", [])} for b in books}
    c = Counter(l["_id"] for l in loans)
    add("loans", "Duplicate _id", "_id unique", [l for l in loans if c[l["_id"]] > 1])
    k = lambda l: (str(l["memberId"]).upper(), l["copyId"], parse_date(l["issueDate"]))
    c = Counter(k(l) for l in loans)
    add("loans", "Duplicate loan (same member + copy + issueDate)", "one loan per key",
        [l for l in loans if c[k(l)] > 1])
    add("loans", "memberId has no matching member", "reference must exist",
        [l for l in loans if l["memberId"] not in mids])
    add("loans", "bookId has no matching book", "reference must exist",
        [l for l in loans if l["bookId"] not in bcopies])
    add("loans", "copyId not a copy of bookId", "copy embedded in referenced book",
        [l for l in loans if l["bookId"] in bcopies and l["copyId"] not in bcopies[l["bookId"]]])
    for f in ("issueDate", "returnDate"):
        add("loans", f"{f} not a proper date / non-ISO text", "date type (YYYY-MM-DD)",
            [l for l in loans if l.get(f) is not None and not is_proper_date(l[f])])
    add("loans", "dueDate missing", "required (derivable from policy)",
        [l for l in loans if l.get("dueDate") is None])
    add("loans", "returnDate missing (null)", "allowed: book not returned by snapshot",
        [l for l in loans if l.get("returnDate") is None], "info (valid missing)")
    add("loans", "issueDate outside study period", "2025-01-01 .. 2025-06-30",
        [l for l in loans if not (PERIOD[0] <= parse_date(l["issueDate"]) <= PERIOD[1])])
    add("loans", "dueDate disagrees with policy", "issue + 14 + 7 x renewals",
        [l for l in loans if l.get("dueDate") is not None
         and parse_date(l["dueDate"]) != policy_due(parse_date(l["issueDate"]), len(l["renewals"]))])
    add("loans", "returnDate before issueDate", "returnDate >= issueDate",
        [l for l in loans if l.get("returnDate") is not None
         and parse_date(l["returnDate"]) < parse_date(l["issueDate"])
         and "return_before_issue" not in l.get("qualityFlags", [])])
    add("loans", "  ...of which retained with qualityFlag", "flagged, excluded from duration analysis",
        [l for l in loans if "return_before_issue" in l.get("qualityFlags", [])], "info (flagged)")
    add("loans", "returnDate after snapshot", "returnDate <= 2025-07-01",
        [l for l in loans if l.get("returnDate") is not None and parse_date(l["returnDate"]) > SNAPSHOT])
    add("loans", "renewals more than allowed", f"0..{MAX_RENEWALS}",
        [l for l in loans if len(l.get("renewals", [])) > MAX_RENEWALS])
    add("loans", "status not an allowed value", f"in {sorted(LOAN_STATUS)}",
        [l for l in loans if l.get("status") not in LOAN_STATUS])
    add("loans", "status contradicts dates", "returned <=> returnDate present; overdue <=> due < snapshot",
        [l for l in loans if str(l.get("status")).strip().lower().replace(" ", "_")
         != policy_status(parse_date(l.get("returnDate")),
                          parse_date(l.get("dueDate")) or policy_due(parse_date(l["issueDate"]), len(l["renewals"])))])
    add("loans", "fine wrong type (text)", "number (INR)",
        [l for l in loans if not isinstance(l.get("fine"), (int, float))])
    add("loans", "fine negative", "fine >= 0",
        [l for l in loans if (f := parse_money(l.get("fine"))) is not None and f < 0])
    add("loans", "fine disagrees with policy", "INR 5 x days late (0 if not returned)",
        [l for l in loans if parse_money(l.get("fine")) is not None and parse_money(l["fine"]) >= 0
         and "return_before_issue" not in l.get("qualityFlags", [])
         and parse_money(l["fine"]) != policy_fine(
             parse_date(l.get("dueDate")) or policy_due(parse_date(l["issueDate"]), len(l["renewals"])),
             parse_date(l.get("returnDate")))])
    add("loans", "fine outlier (> INR 300)", "investigate, do not delete",
        [l for l in loans if (parse_money(l.get("fine")) or 0) > 300], "info (investigated)")
    # same physical copy lent twice at the same time
    by_copy = defaultdict(list)
    for l in loans:
        i = parse_date(l["issueDate"])
        r = parse_date(l.get("returnDate"))
        if r is not None and r < i:
            continue                                # flagged elsewhere
        by_copy[l["copyId"]].append((i, r or date(9999, 1, 1), l))
    overlap = []
    for lst in by_copy.values():
        lst.sort(key=lambda t: t[0])
        for a, b in zip(lst, lst[1:]):
            if b[0] <= a[1]:
                overlap.append(b[2])
    add("loans", "same copy on two overlapping loans", "a copy can be lent to one member at a time", overlap)
    return res


def write_checks(rows, path):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["collection", "check", "rule", "type", "count", "examples"])
        w.writeheader()
        w.writerows(rows)


# ================================================================== RUN
members, books, loans = load("members"), load("books"), load("loans")
raw_counts = {"members": len(members), "books": len(books), "loans": len(loans)}
before = run_checks(members, books, loans)
write_checks(before, OUT / "validation_before.csv")

log = []


def step(no, coll, issue, action, reason, ids):
    ids = list(ids)
    log.append({"step": no, "collection": coll, "issue": issue, "action": action,
                "reason": reason, "records_affected": len(ids), "ids": " ".join(sorted(ids))})


# ---------------------------------------------------------------- members
ids = []
for m in members:
    n = " ".join(m["name"].split())
    if n != m["name"]:
        m["name"] = n; ids.append(m["_id"])
step("C01", "members", "name with leading/trailing/double spaces", "trimmed and collapsed spaces",
     "formatting only; meaning unchanged", ids)
ids = []
for m in members:
    e = m["email"].strip().lower()
    if e != m["email"]:
        m["email"] = e; ids.append(m["_id"])
step("C02", "members", "e-mail with capitals or spaces", "trimmed, lower-cased",
     "e-mail addresses are case-insensitive; needed for duplicate detection", ids)
TYPE_MAP = {"student": "student", "stud": "student", "adult": "adult",
            "senior": "senior", "senior citizen": "senior"}
ids = []
for m in members:
    t = TYPE_MAP[m["memberType"].strip().lower()]
    if t != m["memberType"]:
        m["memberType"] = t; ids.append(m["_id"])
step("C03", "members", "memberType spelling/case variants", "mapped to student/adult/senior",
     "controlled vocabulary; mapping table in report", ids)
ids = []
for m in members:
    if isinstance(m["phone"], int):
        m["phone"] = str(m["phone"]); ids.append(m["_id"])
step("C04", "members", "phone stored as number", "converted to 10-character string",
     "phone is an identifier, not a quantity; keeps one type", ids)
ids = []
for m in members:
    if not ISO.match(m["joinDate"]):
        ids.append(m["_id"])
    m["joinDate"] = parse_date(m["joinDate"])
step("C05", "members", "joinDate as DD/MM/YYYY or 'Mon DD, YYYY' text",
     "parsed to a date (all dates now Date type)", "consistent date type for sorting/range queries", ids)
# de-duplicate people by e-mail: keep the earliest registration
groups = defaultdict(list)
for m in members:
    groups[m["email"]].append(m)
member_remap, removed = {}, []
for g in groups.values():
    if len(g) > 1:
        g.sort(key=lambda m: (m["joinDate"], m["_id"]))
        keep = g[0]
        keep["formerIds"] = [d["_id"] for d in g[1:]]
        for d in g[1:]:
            member_remap[d["_id"]] = keep["_id"]; removed.append(d["_id"])
members = [m for m in members if m["_id"] not in member_remap]
step("C06", "members", "same person registered twice (same e-mail)",
     "merged into earliest registration; duplicate ids kept in formerIds",
     "duplicates would double-count members; their loans are re-pointed in C15", removed)

# ---------------------------------------------------------------- books
ids = []
for b in books:
    t = " ".join(b["title"].split())
    if t != b["title"]:
        b["title"] = t; ids.append(b["_id"])
step("C07", "books", "title with extra spaces", "trimmed and collapsed spaces", "formatting only", ids)
GENRE_MAP = {"sci-fi": "Science Fiction", "scifi": "Science Fiction", "science fiction": "Science Fiction",
             "self help": "Self-Help", "selfhelp": "Self-Help", "kids": "Children", "children's": "Children",
             "mystery": "Mystery", "mystery/thriller": "Mystery", "tech": "Technology", "technology": "Technology"}
ids = []
for b in books:
    if b["genre"] not in GENRES:
        b["genre"] = GENRE_MAP[b["genre"].strip().lower()]; ids.append(b["_id"])
step("C08", "books", "genre spelling variants", "mapped to controlled genre list",
     "grouping by genre would otherwise split one genre into several", ids)
ids = []
for b in books:
    if isinstance(b["price"], str):
        b["price"] = parse_money(b["price"]); ids.append(b["_id"])
step("C09", "books", "price stored as text ('₹450', 'Rs. 450', '450')",
     "converted to number (INR)", "numeric type needed for sums/averages", ids)
ids = []
for b in books:
    if b["price"] is not None and b["price"] < 0:
        b["price"] = None; b.setdefault("qualityFlags", []).append("price_invalid_negative")
        ids.append(b["_id"])
step("C10", "books", "negative price", "set to null + qualityFlag",
     "true price unknown; guessing the sign would invent data", ids)
ids = []
for b in books:
    if b["publishedYear"] is not None and b["publishedYear"] > 2025:
        b["publishedYear"] = None; b.setdefault("qualityFlags", []).append("publishedYear_invalid_future")
        ids.append(b["_id"])
step("C11", "books", "publishedYear in the future (2031)", "set to null + qualityFlag",
     "impossible value; true year unknown", ids)
groups = defaultdict(list)
for b in books:
    groups[b["isbn"]].append(b)
book_remap, copy_remap, removed = {}, {}, []
for g in groups.values():
    if len(g) > 1:
        g.sort(key=lambda b: b["_id"])
        keep = g[0]
        keep["formerIds"] = [d["_id"] for d in g[1:]]
        for d in g[1:]:
            book_remap[d["_id"]] = keep["_id"]; removed.append(d["_id"])
            for cp in d["copies"]:
                new = f"{keep['_id']}-C{len(keep['copies']) + 1}"
                copy_remap[cp["copyId"]] = new
                keep["copies"].append({**cp, "copyId": new})
books = [b for b in books if b["_id"] not in book_remap]
step("C12", "books", "same title catalogued twice (same ISBN)",
     "merged: duplicate's copies moved into the original record and renumbered",
     "one title = one document; physical copies are preserved", removed)
step("C13", "books", "price outlier B0137 (INR 18,500)", "RETAINED (no change)",
     "investigated: signed first edition; genuine high value, not an error", ["B0137"])

# ---------------------------------------------------------------- loans
ids = []
for l in loans:
    if l["memberId"] != l["memberId"].upper():
        l["memberId"] = l["memberId"].upper(); ids.append(l["_id"])
step("C14", "loans", "memberId typed in lower case", "upper-cased", "ids are upper-case 'M0000'", ids)
ids = []
for l in loans:
    if l["memberId"] in member_remap:
        l["memberId"] = member_remap[l["memberId"]]; ids.append(l["_id"])
step("C15", "loans", "loan points at a duplicate member id", "re-pointed to the kept member (C06)",
     "keeps the loan and its history after the merge", ids)
ids = []
for l in loans:
    if l["bookId"] in book_remap:
        l["bookId"] = book_remap[l["bookId"]]; l["copyId"] = copy_remap[l["copyId"]]; ids.append(l["_id"])
step("C16", "loans", "loan points at a duplicate book/copy id", "re-pointed to merged book and renumbered copy (C12)",
     "keeps the loan after the merge", ids)
ids = []
for l in loans:
    bad = any(l.get(f) is not None and not ISO.match(l[f]) for f in ("issueDate", "returnDate"))
    if bad:
        ids.append(l["_id"])
    for f in ("issueDate", "dueDate", "returnDate"):
        l[f] = parse_date(l.get(f))
    for r in l["renewals"]:
        r["renewedOn"] = parse_date(r["renewedOn"])
step("C17", "loans", "issueDate/returnDate as DD/MM/YYYY or DD-MM-YYYY text",
     "parsed to a date (all dates now Date type)", "consistent date type", ids)
mids = {m["_id"] for m in members}
bids = {b["_id"] for b in books}
rejected = []
for l in loans:
    reasons = []
    if l["memberId"] not in mids:
        reasons.append("member_not_found")
    if l["bookId"] not in bids:
        reasons.append("book_not_found")
    if reasons:
        rejected.append({**l, "rejectReason": reasons})
rej_ids = {r["_id"] for r in rejected}
loans = [l for l in loans if l["_id"] not in rej_ids]
step("C18", "loans", "memberId or bookId with no matching document (broken reference)",
     "moved to loans_rejected (not deleted)",
     "cannot be repaired: no evidence which member/book was meant", rej_ids)
loans.sort(key=lambda l: l["_id"])
seen, removed = set(), []
for l in loans:
    k = (l["memberId"], l["copyId"], l["issueDate"])
    if k in seen:
        removed.append(l["_id"])
    seen.add(k)
loans = [l for l in loans if l["_id"] not in set(removed)]
step("C19", "loans", "same loan entered twice (member + copy + issueDate)",
     "kept the first (lowest _id), removed the repeat", "a copy cannot be issued twice to the same member on one day", removed)
ids = []
for l in loans:
    if l["dueDate"] is None:
        l["dueDate"] = policy_due(l["issueDate"], len(l["renewals"])); ids.append(l["_id"])
step("C20", "loans", "dueDate missing", "recomputed: issueDate + 14 + 7 x renewals",
     "due date is fully determined by loan policy", ids)
ids = []
for l in loans:
    if l["returnDate"] and l["returnDate"] < l["issueDate"]:
        l.setdefault("qualityFlags", []).append("return_before_issue"); ids.append(l["_id"])
step("C21", "loans", "returnDate earlier than issueDate", "RETAINED with qualityFlag 'return_before_issue'",
     "book was returned (so not deleted) but true date unknown; recorded fine kept; excluded from duration/fine-policy analysis", ids)
ids = []
for l in loans:
    if isinstance(l["fine"], str):
        l["fine"] = parse_money(l["fine"]); ids.append(l["_id"])
step("C22", "loans", "fine stored as text ('25', '₹25')", "converted to number (INR)", "numeric type", ids)
neg, mism = [], []
for l in loans:
    if "return_before_issue" in l.get("qualityFlags", []):
        continue          # days late cannot be computed; recorded fine retained (see C21)
    exp = policy_fine(l["dueDate"], l["returnDate"])
    if l["fine"] != exp:
        (neg if l["fine"] < 0 else mism).append(l["_id"])
        l["fine"] = exp
step("C23a", "loans", "negative fine", "recomputed from policy (INR 5/day late)",
     "fine is fully determined by due and return dates", neg)
step("C23b", "loans", "fine disagrees with policy", "recomputed from policy (INR 5/day late)",
     "fine is fully determined by due and return dates", mism)
spell, contra = [], []
for l in loans:
    s = l["status"].strip().lower().replace(" ", "_")
    if s != l["status"]:
        spell.append(l["_id"])
    exp = policy_status(l["returnDate"], l["dueDate"])
    if s != exp:
        contra.append(l["_id"])
    l["status"] = exp
step("C24a", "loans", "status spelling/case variants", "normalised to returned/on_loan/overdue",
     "controlled vocabulary", spell)
step("C24b", "loans", "status contradicts dates (e.g. 'on_loan' but returnDate present)",
     "status re-derived from returnDate/dueDate", "dates are the stronger evidence", contra)

after = run_checks(members, books, loans)
write_checks(after, OUT / "validation_after.csv")
with (OUT / "cleaning_log.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(log[0]))
    w.writeheader(); w.writerows(log)


# ---------------------------------------------------------------- write clean data (Extended JSON)
def ejson(o):
    if isinstance(o, date):
        return {"$date": f"{o.isoformat()}T00:00:00Z"}
    raise TypeError(type(o))


def order(d, keys):
    return {k: d[k] for k in keys if k in d} | {k: v for k, v in d.items() if k not in keys}


members = [order(m, ["_id", "name", "email", "phone", "memberType", "joinDate", "address", "status"])
           for m in sorted(members, key=lambda x: x["_id"])]
books = sorted(books, key=lambda x: x["_id"])
LKEYS = ["_id", "memberId", "bookId", "copyId", "issueDate", "dueDate", "returnDate",
         "status", "fine", "renewals"]
loans = [order(l, LKEYS) for l in loans]
for name, rows, folder in [("members", members, CLEAN), ("books", books, CLEAN),
                           ("loans", loans, CLEAN), ("loans_rejected", rejected, REJ)]:
    (folder / f"{name}.json").write_text(json.dumps(rows, default=ejson, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

# ---------------------------------------------------------------- reconciliation
dup_loans = len([r for r in log if r["step"] == "C19"][0]["ids"].split())
rec = [
    f"members : raw {raw_counts['members']} - merged duplicates {len(member_remap)} = clean {len(members)}",
    f"books   : raw {raw_counts['books']} - merged duplicates {len(book_remap)} = clean {len(books)}",
    f"copies  : raw {sum(len(b['copies']) for b in load('books'))} = clean {sum(len(b['copies']) for b in books)} (no copy lost in merge)",
    f"loans   : raw {raw_counts['loans']} - rejected {len(rejected)} - duplicate entries {dup_loans} = clean {len(loans)}",
    f"loans check: {raw_counts['loans'] - len(rejected) - dup_loans == len(loans)}",
    f"fine total (clean, INR): {sum(l['fine'] for l in loans)}",
    f"remaining issues after cleaning: {sum(r['count'] for r in after if r['type'] == 'issue')}",
]
(OUT / "reconciliation.txt").write_text("\n".join(rec) + "\n", encoding="utf-8")

print(f"{'check':62s} {'before':>6s} {'after':>6s}")
for b, a in zip(before, after):
    print(f"{b['collection'][:5]} {b['check'][:56]:56s} {b['count']:6d} {a['count']:6d}  {b['type'] if b['type'] != 'issue' else ''}")
print()
for r in log:
    print(f"{r['step']:5s} {r['records_affected']:4d}  {r['issue']}")
print()
print("\n".join(rec))
