#!/usr/bin/env python3
"""Turn an ACMG/AMP evidence list into a class. The model lists evidence; this script does the arithmetic.

  python3 score.py evidence.json --packet packet.json
  python3 score.py --codes "PVS1,PM2_Supporting,PM3"

evidence.json: {"specification": "GN009 v2.4" or "generic",
  "evidence": [{"code": "PM2_Supporting", "source": "gnomAD", "quote": "verbatim text from the packet",
                "reason": "...", "certainty": "clear" | "needs_check"}]}

Output: a research-grade suggested class (points, Tavtigian 2020), the ACMG 2015 Table 5 result, the class
that remains when unverified items are removed, and items for human review. Not a clinical sign-out.
"""
import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT = {"PVS1": 8, "BA1": -8, **{"PS%d" % i: 4 for i in range(1, 5)}, **{"PM%d" % i: 2 for i in range(1, 7)},
           **{"PP%d" % i: 1 for i in range(1, 5)}, **{"BS%d" % i: -4 for i in range(1, 5)},
           **{"BP%d" % i: -1 for i in (1, 2, 3, 4, 5, 7)}}
DEFAULT["PM2"] = 1  # ClinGen SVI PM2 v1.0: Supporting unless a specification states otherwise
STRENGTH = {"supporting": 1, "moderate": 2, "strong": 4, "verystrong": 8, "very": 8, "standalone": 8, "stand": 8}
NAME = {1: "Supporting", 2: "Moderate", 4: "Strong", 8: "VeryStrong"}
EXCLUSIVE = [("BA1", "BS1", "PM2"), ("PP3", "BP4"), ("PS3", "BS3"), ("PP1", "BS4"), ("PVS1", "PM4")]


def parse_code(text):
    """'PS3_Moderate', 'PM2 supporting', 'PVS1_Strong (RNA)' -> (base, signed points)."""
    t = re.sub(r"\(.*?\)", "", str(text)).strip()
    m = re.fullmatch(r"([PB][VSMPA]S?\d)(?:[_\s-]*([A-Za-z][A-Za-z _-]*))?", t)
    if not m:
        raise ValueError("unknown code: %s" % text)
    base = m[1].upper()
    if base in ("PP5", "BP6"):
        raise ValueError("%s is retired and must not be used" % base)
    if base not in DEFAULT:
        raise ValueError("unknown code: %s" % text)
    if not m[2]:
        return base, DEFAULT[base]
    k = re.sub(r"[^a-z]", "", m[2].lower())
    if k not in STRENGTH or (k.startswith("stand") and base[0] != "B") or (base == "BA1" and not k.startswith("stand")):
        raise ValueError("unknown strength: %s" % text)
    return base, STRENGTH[k] * (1 if DEFAULT[base] > 0 else -1)


def label(base, pts):
    return "BA1" if base == "BA1" else "%s_%s" % (base, NAME[abs(pts)])


def tier(total):
    return ("Pathogenic" if total >= 10 else "Likely Pathogenic" if total >= 6 else "Uncertain Significance" if total >= 0
            else "Likely Benign" if total >= -6 else "Benign")


def table5(items):
    """ACMG/AMP 2015 Table 5 + PVS1+PP=LP (SVI PM2 v1.0), >=2 Very Strong = P, BP4_Moderate = LB (Pejaver 2022)."""
    n = {k: 0 for k in ("pv", "ps", "pm", "pp", "ba", "bs", "bm", "bp")}
    for base, v in items.items():
        n["ba" if base == "BA1" else {8: "pv", 4: "ps", 2: "pm", 1: "pp", -4: "bs", -2: "bm", -1: "bp", -8: "bs"}[v]] += 1
    pv, ps, pm, pp = n["pv"], n["ps"], n["pm"], n["pp"]
    path = (pv >= 2 or (pv and (ps or pm >= 2 or (pm and pp) or pp >= 2)) or ps >= 2
            or (ps and (pm >= 3 or (pm >= 2 and pp >= 2) or (pm and pp >= 4))))
    lp = ((pv and (pm or pp)) or (ps and (pm or pp >= 2)) or pm >= 3 or (pm >= 2 and pp >= 2) or (pm and pp >= 4))
    ben = n["ba"] or n["bs"] >= 2
    lb = (n["bs"] and (n["bp"] or n["bm"])) or n["bp"] >= 2 or n["bm"]
    if (path or lp) and (ben or lb):
        return "Uncertain Significance"
    return "Pathogenic" if path else "Likely Pathogenic" if lp else "Benign" if ben else "Likely Benign" if lb else "Uncertain Significance"


def grade(codes):
    """codes: list of code strings -> dict(total, points_class, table5_class, notes)."""
    items, notes = {}, []
    for c in codes:
        b, v = parse_code(c)
        if b in items:
            notes.append("%s listed twice: strongest kept" % b)
            v = max(items[b], v, key=abs)
        items[b] = v
    for grp in EXCLUSIVE:
        both = [g for g in grp if g in items]
        if len(both) > 1:
            notes.append("check overlap: " + " + ".join(both))
    total = sum(items.values())
    if items.get("PM1", 0) > 0 and items.get("PP3", 0) > 0 and items["PM1"] + items["PP3"] > 4:
        total -= items["PM1"] + items["PP3"] - 4
        notes.append("PM1 + PP3 capped at Strong (4 points)")
    if items.get("PP1", 0) + items.get("PP4", 0) > 5:
        total -= items["PP1"] + items["PP4"] - 5
        notes.append("PP1 + PP4 capped at 5 points")
    if "PVS1" in items and "PP3" in items:
        notes.append("PVS1 with PP3: do not count the same loss-of-function/splice prediction twice")
    pos, neg = any(v > 0 for v in items.values()), any(v < 0 for v in items.values())
    if pos and neg:
        notes.append("pathogenic and benign evidence conflict: explain")
    if "BA1" in items:
        cls = "Benign"
        if pos:
            notes.append("BA1 with pathogenic evidence: check the BA1 exception list and whether the disease model fits")
    elif len(items) == 1 and total == -1:
        cls = "Uncertain Significance"
        notes.append("a single Supporting benign criterion is not enough for Likely Benign (2015 Table 5); some specifications differ")
    else:
        cls = tier(total)
    if total in (5, 9, 10, -7) or (total == -1 and len(items) > 1):
        notes.append("%d points is next to a class boundary: one criterion changes the class" % total)
    t5 = table5(items)
    return dict(codes=[label(b, v) for b, v in items.items()], total=total, points_class=cls, table5_class=t5, notes=notes)


PATIENT = ("PP4", "PP1", "PM3", "PS4", "PS2", "PM6", "BS2", "BS4", "BP2", "BP5")  # need patient, family or lab data


def next_steps(codes):
    """Smallest single patient/family criterion that would change the class."""
    now, have, out = grade(codes)["points_class"], {c.split("_")[0] for c in codes}, []
    for b in PATIENT:
        if b in have:
            continue
        for v in (1, 2, 4):
            c = "%s_%s" % (b, NAME[v])
            new = grade(list(codes) + [c])["points_class"]
            if new != now:
                out.append("%s -> %s" % (c, new))
                break
    return out


def squash(x):
    return re.sub(r"[\s\"'\\]+", "", str(x)).casefold()


def assess(data, packet=None):
    ev = data.get("evidence")
    if not isinstance(ev, list):
        raise ValueError('"evidence" must be a list')
    hay = squash(json.dumps(packet, ensure_ascii=False)) if packet else None
    good, rows, review = [], [], []
    for e in ev:
        code = e.get("code", "")
        try:
            b, v = parse_code(code)
        except ValueError as x:
            review.append("dropped %s: %s" % (code, x))
            continue
        q = str(e.get("quote") or "")
        parts = [squash(p) for p in re.split(r"…|\.\.\.", q) if len(squash(p)) >= 6]
        found = None if hay is None else bool(parts) and all(p in hay for p in parts)
        clear = e.get("certainty") == "clear"
        rows.append(dict(code=label(b, v), source=e.get("source"), reason=e.get("reason"), certainty="clear" if clear else "needs_check", quote_in_packet=found))
        if found is False:
            review.append("%s: quoted text not found in the packet" % label(b, v))
        elif not clear:
            review.append("%s: marked needs_check" % label(b, v))
        good.append((label(b, v), clear and found is not False))
    allc = grade([c for c, _ in good])
    sure = grade([c for c, k in good if k])
    failed = (packet or {}).get("failed_sources") or []
    if failed:
        review.append("sources failed (unknown, not negative): " + ", ".join(failed))
    if packet:
        for s in (packet.get("identity") or {}).get("notes") or []:
            review.append("identity: " + s)
        n = (packet.get("literature") or {}).get("unread_total")
        if n:
            review.append("%d related papers were not read in full" % n)
        if (packet.get("specification") or {}).get("status") == "ok" and str(data.get("specification", "generic")).lower() == "generic":
            review.append("a released ClinGen specification exists for this gene but generic rules were used")
    if allc["points_class"] != allc["table5_class"]:
        review.append("points and 2015 Table 5 disagree: %s vs %s" % (allc["points_class"], allc["table5_class"]))
    if allc["points_class"] != sure["points_class"]:
        review.append("class depends on unverified evidence: %s without it" % sure["points_class"])
    return dict(suggested_class=allc["points_class"], points=allc["total"], table5_class=allc["table5_class"],
                class_from_verified_only=sure["points_class"], stable=allc["points_class"] == sure["points_class"] and not failed,
                codes=allc["codes"], patient_data_that_would_change_class=next_steps(allc["codes"]), evidence=rows, notes=allc["notes"], needs_human_review=review,
                status="RESEARCH SUGGESTION - requires review by a qualified professional before any clinical use")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("evidence", nargs="?")
    a.add_argument("--packet")
    a.add_argument("--codes")
    o = a.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if o.codes:
            r = grade([c for c in re.split(r"[,;]\s*", o.codes) if c.strip()])
        elif o.evidence:
            read = lambda f: json.loads(Path(f).read_text(encoding="utf-8-sig"))
            r = assess(read(o.evidence), read(o.packet) if o.packet else None)
        else:
            a.error("give evidence.json or --codes")
    except (ValueError, AttributeError, OSError) as e:
        print(json.dumps(dict(error=str(e)), ensure_ascii=False))
        sys.exit(2)
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
