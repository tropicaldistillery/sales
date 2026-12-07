"""National accounts by month: tie VIP monthly account cases to the locations already in national.csv.

  python3 tools/national_monthly.py tools/national_locations.csv vip_months.txt work/national.csv work/national_monthly.csv work/meta.json

vip_months.txt: lines "state|account|address|city|m1|...|m12" (physical cases, all brands, Jan-Dec this year), from VIP's
  "Lost Accounts - Mar-Apr vs Oct-Nov" report with Rolling 1-month columns over a one-year span (run WITHOUT saving).
Matching: account + city + state. Several outlets with the same name in a city are split by the street address in
  national_locations.csv, then by closest YTD cases. Run it after national.csv is refreshed.
"""
import csv, itertools, json, os, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from national import akey

M = [f"m{i:02d}" for i in range(1, 13)]


def main(loc_path, vip_path, nat_path, out_path, meta_path):
    addr = {(l["chain"], l["location"]): akey(l["address"], l["state"].strip()) for l in csv.DictReader(open(loc_path, encoding="utf-8"))}
    vip = defaultdict(list)
    for line in open(vip_path, encoding="utf-8"):
        c = line.rstrip("\n").split("|")
        if len(c) == 16:
            vip[(c[1], c[3].upper(), c[0])].append((c[2], [float(x or 0) for x in c[4:]]))
    ytd, groups = defaultdict(float), defaultdict(list)
    for r in csv.DictReader(open(nat_path, encoding="utf-8")):
        if not r["account"]:
            continue
        k, t = (r["chain"], r["state"], r["location"]), (r["account"], r["city"].upper(), r["state"])
        ytd[(t, k)] += float(r["ytd"] or 0)
        if k not in groups[t]:
            groups[t].append(k)
    agg, want, missing = defaultdict(lambda: [0.0] * 12), defaultdict(float), []
    for (t, k), v in ytd.items():
        want[k] += v
    for t, ks in groups.items():
        outs, left = list(vip.get(t, [])), list(ks)
        pick = {}
        if len(ks) == 1:
            pick[ks[0]], left = outs, []
        for k in list(left):
            m = [o for o in outs if akey(o[0], t[2]) == addr.get((k[0], k[2]))]
            if len(m) == 1:
                pick[k] = m
                outs.remove(m[0])
                left.remove(k)
        if left and outs:
            pad = outs + [("", [0.0] * 12)] * max(0, len(left) - len(outs))
            best = min(itertools.permutations(pad, len(left)), key=lambda p: sum(abs(sum(o[1]) - ytd[(t, k)]) for k, o in zip(left, p)))
            pick.update({k: [o] for k, o in zip(left, best)})
        for k in ks:
            if not pick.get(k) and ytd[(t, k)] > 0:
                missing.append((k, ytd[(t, k)]))
            for _, v in pick.get(k, []):
                agg[k] = [a + b for a, b in zip(agg[k], v)]
    rows = [dict(chain=k[0], state=k[1], location=k[2], **{m: int(round(x)) for m, x in zip(M, v)}) for k, v in sorted(agg.items()) if any(v)]
    cols = ["chain", "state", "location"] + M
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    meta = json.load(open(meta_path, encoding="utf-8"))
    meta.setdefault("_types", {})["national_monthly"] = {c: "int" if c in M else "str" for c in cols}
    json.dump(meta, open(meta_path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    s = defaultdict(lambda: [0, 0])
    for k, v in want.items():
        s[k[0]][0] += v
        s[k[0]][1] += sum(agg[k]) if k in agg else 0
    for ch, (a, b) in sorted(s.items()):
        print(f"{ch:28s} YTD {a:6.0f}  months {b:6.0f}  diff {b - a:+.0f}")
    if missing:
        print("NO MONTHLY ROW:", missing)


if __name__ == "__main__":
    main(*sys.argv[1:6])
