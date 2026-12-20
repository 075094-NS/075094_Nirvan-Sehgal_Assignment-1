"""
generate_data.py
----------------
Generates a SYNTHETIC dataset for a fictional community library
("CityReads Community Library", Pune). No record describes a real person,
book or transaction. All names, e-mails (@example.com), phone numbers,
ISBNs and titles are randomly generated.

Output (raw, deliberately "messy" export):
    data/raw/members.json
    data/raw/books.json
    data/raw/loans.json
    data/raw/generation_manifest.json   <- what noise was injected, and how much

Run:  python scripts/generate_data.py
The random seed is fixed (SEED = 2025), so every run produces identical files.

Generation happens in two stages:
  Stage 1  - generate CLEAN, internally consistent records using the domain rules.
  Stage 2  - inject realistic data-entry problems (documented below) so that the
             cleaning and validation steps have something real to find.
             Every injected problem is listed in generation_manifest.json.
"""

import json
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 2025
random.seed(SEED)

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- domain rules
SNAPSHOT = date(2025, 7, 1)          # data extracted on this date
LOAN_START = date(2025, 1, 2)        # first loan in the period
LOAN_END = date(2025, 6, 30)         # last loan in the period
LOAN_DAYS = 14                       # standard loan period
RENEWAL_DAYS = 7                     # each renewal adds 7 days
MAX_RENEWALS = 2
FINE_PER_DAY = 5                     # INR per day returned late

N_MEMBERS = 150
N_BOOKS = 200
N_LOANS = 1100

FIRST = ["Aarav", "Vivaan", "Aditya", "Arjun", "Sai", "Reyansh", "Krishna", "Ishaan",
         "Rohan", "Kabir", "Ananya", "Diya", "Saanvi", "Aadhya", "Kavya", "Isha",
         "Meera", "Priya", "Neha", "Riya", "Tanvi", "Sneha", "Pooja", "Rahul",
         "Amit", "Suresh", "Lakshmi", "Farhan", "Zoya", "Gurpreet", "Joseph", "Maria"]
LAST = ["Sharma", "Patil", "Kulkarni", "Deshpande", "Iyer", "Nair", "Reddy", "Gupta",
        "Joshi", "Shaikh", "Fernandes", "Singh", "Mehta", "Bhosale", "Pawar", "Rao",
        "Menon", "Chavan", "Kapoor", "Das"]
AREAS = [("Kothrud", "411038"), ("Aundh", "411007"), ("Baner", "411045"),
         ("Hadapsar", "411028"), ("Shivajinagar", "411005"), ("Viman Nagar", "411014"),
         ("Wakad", "411057"), ("Kharadi", "411014")]
GENRES = ["Fiction", "Science Fiction", "Mystery", "Biography", "History",
          "Science", "Children", "Self-Help", "Technology", "Poetry"]
ADJ = ["Silent", "Hidden", "Last", "Golden", "Broken", "Distant", "Quiet", "Burning",
       "Lost", "Endless", "Paper", "Crimson", "Northern", "Forgotten", "Hollow", "Winter"]
NOUN = ["River", "Garden", "Signal", "Monsoon", "Archive", "Harbour", "Orbit", "Lantern",
        "Market", "Kingdom", "Machine", "Letters", "Valley", "Promise", "Compass", "Tide"]
SHELVES = [f"{c}{n}" for c in "ABCDEF" for n in range(1, 7)]


def rdate(a: date, b: date) -> date:
    return a + timedelta(days=random.randint(0, (b - a).days))


def isbn13() -> str:
    body = "978" + "".join(str(random.randint(0, 9)) for _ in range(9))
    s = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(body))
    return body + str((10 - s % 10) % 10)


def phone() -> str:
    return random.choice("9876") + "".join(str(random.randint(0, 9)) for _ in range(9))


# ===================================================================== STAGE 1
# ---- members
members = []
used_emails = set()
for i in range(1, N_MEMBERS + 1):
    f, l = random.choice(FIRST), random.choice(LAST)
    while True:
        email = f"{f.lower()}.{l.lower()}{random.randint(1, 99)}@example.com"
        if email not in used_emails:
            used_emails.add(email)
            break
    area, pin = random.choice(AREAS)
    members.append({
        "_id": f"M{i:04d}",
        "name": f"{f} {l}",
        "email": email,
        "phone": phone() if random.random() > 0.10 else None,   # ~10% chose not to give a phone
        "memberType": random.choices(["student", "adult", "senior"], [45, 40, 15])[0],
        "joinDate": rdate(date(2019, 1, 1), date(2024, 12, 31)),
        "address": {"area": area, "city": "Pune", "pincode": pin},
        "status": "active" if random.random() > 0.05 else "suspended",
    })

# ---- books (authors and physical copies are EMBEDDED)
author_pool = [f"{random.choice(FIRST)} {random.choice(LAST)}" for _ in range(90)]
books = []
used_titles = set()
for i in range(1, N_BOOKS + 1):
    while True:
        t = f"The {random.choice(ADJ)} {random.choice(NOUN)}"
        if random.random() < 0.4:
            t += f" of {random.choice(AREAS)[0]}"
        if t not in used_titles:
            used_titles.add(t)
            break
    n_auth = random.choices([1, 2, 3], [75, 20, 5])[0]
    bid = f"B{i:04d}"
    books.append({
        "_id": bid,
        "isbn": isbn13(),
        "title": t,
        "authors": [{"name": a} for a in random.sample(author_pool, n_auth)],
        "genre": random.choice(GENRES),
        "publishedYear": random.choices(
            [random.randint(1950, 1999), random.randint(2000, 2024)], [25, 75])[0],
        "price": random.randint(15, 150) * 10,              # INR, whole rupees
        "copies": [{"copyId": f"{bid}-C{c}",
                    "shelf": random.choice(SHELVES),
                    "condition": random.choices(["good", "fair", "worn"], [60, 30, 10])[0]}
                   for c in range(1, random.choices([1, 2, 3, 4], [35, 35, 20, 10])[0] + 1)],
    })
# one genuine high-value outlier: a rare signed first edition
books[136]["price"] = 18500
books[136]["title"] = "The Golden Archive (Signed First Edition)"

# ---- loans (REFERENCE members and books)
copy_free_from = {c["copyId"]: LOAN_START for b in books for c in b["copies"]}
all_copies = [(b["_id"], c["copyId"]) for b in books for c in b["copies"]]
loans = []
attempts = 0
while len(loans) < N_LOANS and attempts < 100000:
    attempts += 1
    issue = rdate(LOAN_START, LOAN_END)
    book_id, copy_id = random.choice(all_copies)
    if copy_free_from[copy_id] > issue:
        continue                                   # copy is still out; try again
    m = random.choice(members)
    r = random.choices([0, 1, 2], [75, 18, 7])[0]
    due = issue + timedelta(days=LOAN_DAYS + RENEWAL_DAYS * r)
    # renewal k happens 0-3 days before the due date that was in force at that time
    renewals = [{"renewedOn": issue + timedelta(days=LOAN_DAYS + RENEWAL_DAYS * k - random.randint(0, 3))}
                for k in range(r)]
    earliest_return = (renewals[-1]["renewedOn"] - issue).days + 1 if renewals else 2
    p = random.random()
    if p < 0.70:
        ret = issue + timedelta(days=random.randint(earliest_return, (due - issue).days))
    elif p < 0.95:
        ret = due + timedelta(days=random.randint(1, 20))
    elif p < 0.99:
        ret = due + timedelta(days=random.randint(21, 60))
    else:
        ret = due + timedelta(days=random.randint(90, 130))
    if random.random() < 0.02:          # lost / not yet returned
        ret = None
    if ret is not None and ret >= SNAPSHOT:
        ret = None                      # not returned by the extraction date
    copy_free_from[copy_id] = (ret + timedelta(days=1)) if ret else date(2100, 1, 1)
    fine = FINE_PER_DAY * max(0, (ret - due).days) if ret else 0
    status = "returned" if ret else ("overdue" if due < SNAPSHOT else "on_loan")
    loans.append({
        "memberId": m["_id"], "bookId": book_id, "copyId": copy_id,
        "issueDate": issue, "dueDate": due, "returnDate": ret,
        "status": status, "fine": fine, "renewals": renewals,
    })
loans.sort(key=lambda x: (x["issueDate"], x["copyId"]))
for i, l in enumerate(loans, 1):
    l["_id"] = f"L{i:05d}"
    loans[i - 1] = {"_id": l.pop("_id"), **l}

# ===================================================================== STAGE 2
manifest = {"seed": SEED, "snapshot": SNAPSHOT.isoformat(), "injected": {}}


def note(key, ids):
    manifest["injected"][key] = {"count": len(ids), "ids": sorted(ids)}


def pick(pool, k, taken):
    """choose k records not already used by another injection (keeps counts clean)"""
    cand = [x for x in pool if x["_id"] not in taken]
    out = random.sample(cand, k)
    taken.update(x["_id"] for x in out)
    return out


def fmt_dmy(d, sep="/"):
    return d.strftime(f"%d{sep}%m{sep}%Y")


# ---- members noise
taken = set()
# duplicates: same person registered twice (email typed with different case/space)
dups = []
for k, orig in enumerate(pick(members, 6, taken), start=N_MEMBERS + 1):
    d = json.loads(json.dumps(orig, default=str))
    d["_id"] = f"M{k:04d}"
    d["email"] = random.choice([orig["email"].upper(), " " + orig["email"].title(),
                                orig["email"].capitalize() + " "])
    d["joinDate"] = rdate(date(2025, 1, 1), date(2025, 3, 31))   # registered again later
    dups.append(d)
note("member_duplicates_same_email", [d["_id"] for d in dups])
variants = {"student": ["Student", "STUDENT", "stud"], "adult": ["Adult ", "ADULT"],
            "senior": ["Senior Citizen", "SENIOR"]}
ids = []
for m in pick(members, 12, taken):
    m["memberType"] = random.choice(variants[m["memberType"]]); ids.append(m["_id"])
note("member_type_spelling_variants", ids)
ids = []
for m in pick([m for m in members if m["phone"]], 8, taken):
    m["phone"] = int(m["phone"]); ids.append(m["_id"])
note("member_phone_stored_as_number", ids)
ids = []
for m in pick(members, 4, taken):
    m["name"] = "  " + m["name"].replace(" ", "  ") + " "; ids.append(m["_id"])
note("member_name_extra_spaces", ids)
ids = []
for m in pick(members, 15, taken):
    m["joinDate"] = random.choice([fmt_dmy(m["joinDate"]), m["joinDate"].strftime("%b %d, %Y")])
    ids.append(m["_id"])
note("member_joinDate_non_iso_format", ids)

# loans of duplicate members: some of the original person's later loans were
# recorded against the duplicate id (realistic: desk staff picked the new card)
dup_of = {d["_id"]: next(m["_id"] for m in members if m["email"] == d["email"].strip().lower())
          for d in dups}
ids = []
for l in loans:
    for dup_id, orig_id in dup_of.items():
        if l["memberId"] == orig_id and l["issueDate"] >= date(2025, 4, 1) and random.random() < 0.7:
            l["memberId"] = dup_id; ids.append(l["_id"])
note("loans_recorded_against_duplicate_member", ids)
members.extend(dups)

# ---- books noise
taken = set()
dbooks = []
for k, orig in enumerate(pick(books[:130], 3, taken), start=N_BOOKS + 1):
    bid = f"B{k:04d}"
    d = json.loads(json.dumps(orig))
    d["_id"] = bid
    d["title"] = orig["title"].upper() if k % 2 else orig["title"] + " "
    d["copies"] = [{"copyId": f"{bid}-C1", "shelf": random.choice(SHELVES), "condition": "good"}]
    dbooks.append(d)
note("book_duplicates_same_isbn", [d["_id"] for d in dbooks])
gvar = {"Science Fiction": ["Sci-Fi", "SciFi", "science fiction"],
        "Self-Help": ["Self Help", "selfhelp"], "Children": ["Kids", "children's"],
        "Mystery": ["mystery", "Mystery/Thriller"], "Technology": ["Tech", "technology"]}
ids = []
for b in pick([b for b in books if b["genre"] in gvar], 14, taken):
    b["genre"] = random.choice(gvar[b["genre"]]); ids.append(b["_id"])
note("book_genre_spelling_variants", ids)
ids = []
for b in pick([b for b in books if b["_id"] != "B0137"], 10, taken):
    p = b["price"]
    b["price"] = random.choice([f"₹{p}", str(p), f"Rs. {p}"]); ids.append(b["_id"])
note("book_price_stored_as_text", ids)
b = pick([b for b in books if b["_id"] != "B0137"], 1, taken)[0]
b["price"] = -b["price"]; note("book_price_negative", [b["_id"]])
b = pick(books, 1, taken)[0]
b["publishedYear"] = 2031; note("book_publishedYear_in_future", [b["_id"]])
ids = []
for b in pick(books, 5, taken):
    b["title"] = b["title"].replace(" ", "  ", 1) + "  "; ids.append(b["_id"])
note("book_title_extra_spaces", ids)
note("book_price_outlier_genuine_not_an_error", ["B0137"])

# loans that were issued on a duplicate book's copy
ids = []
for d in dbooks:
    orig_id = next(b["_id"] for b in books if b["isbn"] == d["isbn"])
    for l in loans:
        if l["bookId"] == orig_id and random.random() < 0.25 and l["issueDate"] >= date(2025, 3, 1):
            # move this loan onto the duplicate record's copy only if that copy is free
            clash = any(x["copyId"] == d["copies"][0]["copyId"] and
                        not (x["returnDate"] and x["returnDate"] < l["issueDate"]
                             or (l["returnDate"] and l["returnDate"] < x["issueDate"]))
                        for x in loans)
            if not clash:
                l["bookId"], l["copyId"] = d["_id"], d["copies"][0]["copyId"]; ids.append(l["_id"])
note("loans_on_duplicate_book_copy", ids)
books.extend(dbooks)

# ---- loans noise
taken = set(manifest["injected"]["loans_recorded_against_duplicate_member"]["ids"]
            + manifest["injected"]["loans_on_duplicate_book_copy"]["ids"])
# exact duplicates (same member, copy, issue date) entered twice with a new id
dl = []
next_id = len(loans) + 1
for l in pick(loans, 10, taken):
    d = dict(l); d["_id"] = f"L{next_id:05d}"; next_id += 1; dl.append(d)
note("loan_duplicate_entries", [d["_id"] for d in dl])
ids = []
for l in pick(loans, 7, taken):
    l["memberId"] = f"M{random.randint(900, 999):04d}"; ids.append(l["_id"])
note("loan_member_reference_broken", ids)
ids = []
for l in pick(loans, 4, taken):
    l["bookId"] = f"B{random.randint(900, 999):04d}"; ids.append(l["_id"])
note("loan_book_reference_broken", ids)
ids = []
for l in pick(loans, 6, taken):
    l["memberId"] = l["memberId"].lower(); ids.append(l["_id"])
note("loan_memberId_lowercase", ids)
ids = []
for l in pick([l for l in loans if l["returnDate"]], 4, taken):
    l["returnDate"] = l["issueDate"] - timedelta(days=random.randint(1, 10)); ids.append(l["_id"])
note("loan_return_before_issue", ids)
ids = []
for l in pick([l for l in loans if l["returnDate"]], 5, taken):
    l["status"] = "on_loan"; ids.append(l["_id"])
note("loan_status_contradicts_returnDate", ids)
ids = []
vmap = {"returned": ["Returned", "RETURNED", "returned "], "on_loan": ["on loan", "On Loan"],
        "overdue": ["Overdue ", "OVERDUE"]}
for l in pick(loans, 30, taken):
    l["status"] = random.choice(vmap[l["status"]]); ids.append(l["_id"])
note("loan_status_spelling_variants", ids)
ids = []
for l in pick([l for l in loans if l["fine"] > 0], 3, taken):
    l["fine"] = -l["fine"]; ids.append(l["_id"])
note("loan_fine_negative", ids)
ids = []
for l in pick([l for l in loans if l["returnDate"]], 6, taken):
    l["fine"] = l["fine"] + random.choice([10, 50, 100]); ids.append(l["_id"])
note("loan_fine_disagrees_with_policy", ids)
ids = []
for l in pick(loans, 10, taken):
    l["fine"] = random.choice([str(l["fine"]), f"₹{l['fine']}"]); ids.append(l["_id"])
note("loan_fine_stored_as_text", ids)
ids = []
for l in pick(loans, 5, taken):
    l["dueDate"] = None; ids.append(l["_id"])
note("loan_dueDate_missing", ids)
ids = []
for l in pick(loans, 40, taken):
    l["issueDate"] = fmt_dmy(l["issueDate"]); ids.append(l["_id"])
note("loan_issueDate_DD/MM/YYYY", ids)
ids = []
for l in pick([l for l in loans if l["returnDate"]], 20, taken):
    l["returnDate"] = fmt_dmy(l["returnDate"], "-"); ids.append(l["_id"])
note("loan_returnDate_DD-MM-YYYY", ids)
loans.extend(dl)
# shuffle so the duplicates are not adjacent (as in a real export)
random.shuffle(loans)


# ---------------------------------------------------------------- write files
def to_json(o):
    if isinstance(o, date):
        return o.isoformat()
    raise TypeError(type(o))


for name, rows in [("members", members), ("books", books), ("loans", loans)]:
    (RAW / f"{name}.json").write_text(
        json.dumps(rows, default=to_json, ensure_ascii=False, indent=1), encoding="utf-8")
manifest["record_counts"] = {"members": len(members), "books": len(books), "loans": len(loans)}
(RAW / "generation_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
print("raw records:", manifest["record_counts"])
for k, v in manifest["injected"].items():
    print(f"  {k:45s} {v['count']}")
