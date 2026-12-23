"""Refresh the store list in index.html from https://simba.sg/walk-in.

Standard library only. Unchanged stores keep their pin, notes and links.
Exits with an error, changing nothing, if SIMBA's page looks wrong.

  python scripts/update_stores.py              fetch and update
  python scripts/update_stores.py --file x.html   read a saved page instead
  python scripts/update_stores.py --force      accept an unusually large drop
"""
import argparse, base64, collections, datetime, json, os, pathlib, re, sys, time, urllib.request
from html.parser import HTMLParser

URL = "https://simba.sg/walk-in"
ROOT = pathlib.Path(__file__).resolve().parent.parent
TYPES = {"service centre": "S", "authorised dealer": "D", "courts": "C", "buzz": "B"}
LABEL = {"S": "Service centre", "D": "Authorised dealer", "C": "COURTS store", "B": "Buzz shop"}
COURTS = {"h": "0-6 11:00-22:00", "u": "https://www.courts.com.sg/storelocator/",
          "n": "COURTS’ standard hours for all stores, including public holidays."}
SGT = datetime.timezone(datetime.timedelta(hours=8))


def fail(msg):
    sys.exit("Update stopped, nothing changed: " + msg)


class Tables(HTMLParser):
    """Collects each table's caption and its body rows, keyed by data-label."""
    def __init__(self):
        super().__init__()
        self.tables, self.buf, self.cell, self.row = [], None, None, None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append({"caption": "", "rows": []})
        elif tag == "caption":
            self.buf = []
        elif tag == "tr":
            self.row = {}
        elif tag == "td" and self.row is not None and dict(attrs).get("data-label"):
            self.cell, self.buf = dict(attrs)["data-label"], []
        elif self.buf is not None:
            self.buf.append(" ")

    def handle_data(self, data):
        if self.buf is not None:
            self.buf.append(data)

    def handle_endtag(self, tag):
        text = " ".join("".join(self.buf or []).split())
        if tag == "caption" and self.tables:
            self.tables[-1]["caption"], self.buf = text, None
        elif tag == "td" and self.cell:
            self.row[self.cell], self.cell, self.buf = text, None, None
        elif tag == "tr":
            if self.row and self.tables:
                self.tables[-1]["rows"].append(self.row)
            self.row = None
        elif self.buf is not None:
            self.buf.append(" ")


def fetch():
    req = urllib.request.Request(URL, headers={
        "User-Agent": "simba-map-updater (+https://github.com/clp93/simba-map)", "Accept": "text/html"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8")
        except OSError as e:
            err = e
            if attempt < 2:
                time.sleep(20)
    fail(f"could not load {URL} ({err}).")


def parse(html):
    p = Tables()
    p.feed(html)
    out, seen = [], set()
    for t in p.tables:
        kind = next((v for k, v in TYPES.items() if k in t["caption"].lower()), None)
        if not kind:
            fail(f"unknown table {t['caption']!r} on SIMBA's page.")
        if kind in seen:
            fail(f"two tables for {LABEL[kind]}.")
        seen.add(kind)
        for r in t["rows"]:
            if set(r) != {"Locations", "Postal Code", "Prepaid Service", "Postpaid Service"}:
                fail(f"unexpected columns {sorted(r)}.")
            closed = re.search(r"\s*\(?temporar(?:y|ily) closed\)?", r["Locations"], re.I)
            addr = r["Locations"].replace(closed[0], "").strip() if closed else r["Locations"]
            code = r["Postal Code"].zfill(6)
            if not addr or not re.fullmatch(r"[0-9]{6}", code):
                fail(f"bad row: {r}.")
            s = {"t": kind, "a": addr, "p": code,
                 "pre": int(bool(r["Prepaid Service"])), "post": int(bool(r["Postpaid Service"]))}
            if closed:
                s["x"] = 1
            out.append(s)
    if seen != set(TYPES.values()):
        fail("a store table is missing from SIMBA's page.")
    return out


def postcodes(html):
    z = base64.b64decode(re.search(r'<script id="pc"[^>]*>([^<]*)', html)[1])
    i = p = a = b = 0
    out = {}

    def num():
        nonlocal i
        r = s = 0
        while True:
            c = z[i]; i += 1
            r |= (c & 127) << s; s += 7
            if c < 128:
                return r

    def signed():
        v = num()
        return -(v + 1) // 2 if v & 1 else v // 2
    while i < len(z):
        p += num(); a += signed(); b += signed()
        out[p] = (round(1 + a / 1e4, 5), round(103 + b / 1e4, 5))
    return out


def place(s, codes):
    """Pin a new store by postal code, or by the nearest code in the same district."""
    n = int(s["p"])
    if n in codes:
        s["la"], s["lo"] = codes[n]
        return True
    near = [c for c in codes if c // 10000 == n // 10000]
    if not near:
        return False
    s["la"], s["lo"] = codes[min(near, key=lambda c: abs(c - n))]
    s["n"] = "Pin is approximate: placed using a nearby postal code."
    return True


def norm(a):
    return re.sub(r"[^a-z0-9#/]", "", a.lower())


def merge(old, new, codes):
    log = collections.defaultdict(list)
    name = lambda s: f"{LABEL[s['t']]}: {s['a']}, {s['p']}"
    pool = list(old)
    pair = {}

    def match(key):
        have = collections.defaultdict(list)
        for o in pool:
            have[key(o)].append(o)
        want = collections.defaultdict(list)
        for i, s in enumerate(new):
            if i not in pair:
                want[key(s)].append(i)
        for k, idx in want.items():
            if len(idx) == len(have[k]):  # only pair up when it is unambiguous
                for i, o in zip(idx, have[k]):
                    pair[i] = o
                    pool.remove(o)
    match(lambda s: (s["t"], norm(s["a"]), s["p"]))
    match(lambda s: (s["t"], norm(s["a"])))
    exact = set(pair)
    # one store left in the same building: a new unit number or reworded address
    counts = lambda rows: collections.Counter((s["t"], s["p"]) for s in rows)
    single = {k for k, n in counts(pool).items() if n == 1} & \
             {k for k, n in counts(s for i, s in enumerate(new) if i not in pair).items() if n == 1}
    match(lambda s: (s["t"], s["p"]) if (s["t"], s["p"]) in single else id(s))

    out = []
    for i, s in enumerate(new):
        o = pair.get(i)
        if o and o["p"] == s["p"]:
            r = {**o, "a": s["a"], "pre": s["pre"], "post": s["post"]}
            r.pop("x", None)
            if s.get("x"):
                r["x"] = 1
            if i not in exact and s["t"] == "D":  # may be a different shop: drop its links and hours
                for k in ("g", "h", "u"):
                    r.pop(k, None)
        else:
            r = dict(s)
            if not place(r, codes):
                log["Not on the map (postal code not recognised)"].append(name(s))
                continue
            if o and "g" in o:
                r["g"] = o["g"]
            if s["t"] == "C":
                note = r.get("n")
                r.update(COURTS)
                if note:
                    r["n"] += " " + note
        out.append(r)
        if not o:
            log["Added"].append(name(s))
            continue
        diff = []
        if o["a"] != s["a"] or o["p"] != s["p"]:
            diff.append(f"was “{o['a']}, {o['p']}”")
        for k, w in (("pre", "prepaid"), ("post", "postpaid")):
            if o[k] != s[k]:
                diff.append(("now offers " if s[k] else "no longer offers ") + w)
        if bool(o.get("x")) != bool(s.get("x")):
            diff.append("temporarily closed" if s.get("x") else "open again")
        if diff:
            log["Changed"].append(f"{name(s)} ({'; '.join(diff)})")
    log["Removed"] += [name(o) for o in pool]
    return out, {k: v for k, v in log.items() if v}


def swap(pattern, repl, text, count=1):
    text, n = re.subn(pattern, lambda m: repl, text)
    if n < count:
        fail(f"could not find {pattern!r} to update.")
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    page = ROOT / "index.html"
    html = page.read_text("utf-8")
    block = re.compile(r'(<script id="stores" type="application/json">)(.*?)(</script>)', re.S)
    old = json.loads(block.search(html)[2])
    new = parse(pathlib.Path(args.file).read_text("utf-8") if args.file else fetch())

    was, now = (collections.Counter(s["t"] for s in x) for x in (old, new))
    if not args.force:
        if len(new) < .75 * len(old):
            fail(f"SIMBA lists {len(new)} stores, down from {len(old)}. Check the page, then run with force.")
        for k in was:
            if now[k] < .5 * was[k]:
                fail(f"{LABEL[k]} count fell from {was[k]} to {now[k]}. Check the page, then run with force.")

    stores, log = merge(old, new, postcodes(html))
    d = datetime.datetime.now(SGT)
    today = f"{d.day} {d:%b %Y}"
    rows = ",\n".join(json.dumps(s, ensure_ascii=False, separators=(",", ":")) for s in stores)
    html = block.sub(lambda m: m[1] + "[\n" + rows.replace("<", "\\u003c") + "\n]" + m[3], html)
    html = swap(r"as of \d+ \w+ \d{4}", "as of " + today, html)
    html = swap(r"showing \d+ SIMBA walk-in", f"showing {len(stores)} SIMBA walk-in", html)
    readme = ROOT / "README.md"
    md = readme.read_text("utf-8")
    md = swap(r"last checked \d+ \w+ \d{4}", "last checked " + today, md)
    md = swap(r"\d+ walk-in locations", f"{len(stores)} walk-in locations", md)
    md = swap(r"the \d+ COURTS stores", f"the {sum(s['t'] == 'C' for s in stores)} COURTS stores", md)

    summary = ", ".join(f"{len(v)} {k.split(' (')[0].lower()}" for k, v in log.items()) or "no changes"
    if log:
        path = ROOT / "CHANGELOG.md"
        head = "# Store list changes\n"
        body = path.read_text("utf-8").removeprefix(head) if path.exists() else ""
        entry = f"\n## {today}\n" + "".join(f"\n**{k}**\n\n" + "".join(f"- {x}\n" for x in v) for k, v in log.items())
        path.write_text(head + entry + body, "utf-8")
    page.write_text(html, "utf-8")
    readme.write_text(md, "utf-8")
    print(f"{len(stores)} stores, {summary}")
    for k, v in log.items():
        print(k + ":", *v, sep="\n  ")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"summary={summary}\n")


if __name__ == "__main__":
    main()
