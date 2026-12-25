"""Replay ClinGen eRepo expert-applied codes through score.py. Tests combination logic only, not evidence finding.

Download the summary TSV from https://erepo.clinicalgenome.org, then:
  python3 evals/replay_erepo.py erepo.tsv result.json
"""
import collections, csv, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import score
src, out = sys.argv[1], sys.argv[2]
sealed = set(json.loads(Path(sys.argv[3]).read_text())[k]["vid"] for k in json.loads(Path(sys.argv[3]).read_text())) if len(sys.argv) > 3 else set()
short = {"Pathogenic": "P", "Likely Pathogenic": "LP", "Uncertain Significance": "VUS", "Likely Benign": "LB", "Benign": "B"}
side = {"P": 1, "LP": 1, "VUS": 0, "LB": -1, "B": -1}
C = collections.Counter(); conf = {"points": collections.Counter(), "table5": collections.Counter()}
totals = collections.defaultdict(collections.Counter); why = collections.Counter(); bad = collections.Counter(); ex = collections.defaultdict(list); year = collections.defaultdict(collections.Counter)
for x in csv.DictReader(open(src), delimiter="\t"):
    if x["Retracted"] != "false" or x["ClinVar Variation Id"] in sealed:
        C["excluded"] += 1; continue
    codes = [c for c in re.split(r",\s*", x["Applied Evidence Codes (Met)"].strip()) if c]
    if not codes:
        C["no_codes"] += 1; continue
    # eRepo writes a bare code at its 2015 default strength, so bare PM2 = Moderate there
    codes = ["PM2_Moderate" if c == "PM2" else c for c in codes]
    try:
        r = score.grade(codes)
    except ValueError as e:
        C["unparsed"] += 1; bad[str(e)] += 1; continue
    t = short[x["Assertion"]]; C["n"] += 1
    for k in conf:
        g = short[r[k + "_class"]]; conf[k][t, g] += 1
        year[x["Approval Date"][:4]][k] += g == t
        if side[g] * side[t] < 0: C[k + "_opposite"] += 1
    year[x["Approval Date"][:4]]["n"] += 1
    totals[r["total"]][t] += 1
    g = short[r["points_class"]]
    if g != t:
        why[x["Expert Panel"], t, g] += 1
        if len(ex[t, g]) < 4: ex[t, g].append((x["HGNC Gene Symbol"], codes, r["total"], r["notes"]))
res = dict(counts=dict(C), unparsed=bad.most_common(12))
for k, m in conf.items():
    ok = sum(v for (a, b), v in m.items() if a == b)
    res[k] = dict(agree=ok, rate=round(100 * ok / C["n"], 2), by_class={a: "%d/%d" % (m[a, a], sum(v for (p, _), v in m.items() if p == a)) for a in short.values()},
                  confusions={"%s->%s" % p: v for p, v in m.most_common() if p[0] != p[1]})
res["by_year"] = {y: {k: (v if k == "n" else round(100 * v / c["n"], 1)) for k, v in c.items()} for y, c in sorted(year.items()) for c in [c]}
res["class_by_total_near_cutoffs"] = {str(k): dict(totals[k]) for k in sorted(totals) if k in (-7, -6, -2, -1, 0, 5, 6, 9, 10)}
Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(json.dumps(res, ensure_ascii=False, indent=1)); print("TOP PANELS", why.most_common(10))

