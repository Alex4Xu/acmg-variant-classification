#!/usr/bin/env python3
"""Collect ACMG/AMP evidence for ONE germline small variant into a JSON packet.

Standard library only. Public databases only: never pass patient identifiers.
  python3 fetch_evidence.py "NM_000546.6:c.329G>A" -o packet.json
  python3 fetch_evidence.py 17-7676040-C-T --gene TP53 -o packet.json     (GRCh38)
Proxy: set HTTPS_PROXY. Optional: NCBI_API_KEY.
Every source has a status: ok | not_found | failed. "failed" means UNKNOWN, never "absent".
"""
import argparse, datetime, hashlib, html, json, os, re, sys, time, tempfile
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

UA = {"User-Agent": "acmg-variant-classification-skill/1.0", "Accept": "application/json"}
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
VEP = "https://rest.ensembl.org/vep/human/"
GNOMAD = "https://gnomad.broadinstitute.org/api"
CSPEC = "https://cspec.genome.network/cspec/api/svis"
AA = dict(Ala="A", Arg="R", Asn="N", Asp="D", Cys="C", Gln="Q", Glu="E", Gly="G", His="H", Ile="I", Leu="L",
          Lys="K", Met="M", Phe="F", Pro="P", Ser="S", Thr="T", Trp="W", Tyr="Y", Val="V", Ter="*")
CACHE = Path(os.environ.get("ACMG_CACHE", Path(tempfile.gettempdir()) / "acmg-skill-cache"))
CACHE_DAYS = 7
_last = {}


class NotFound(Exception):
    pass


def http(url, params=None, body=None, raw=False, tries=4, timeout=45):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    key = hashlib.sha256((url + json.dumps(body, sort_keys=True)).encode()).hexdigest()
    f = CACHE / key
    if f.exists() and time.time() - f.stat().st_mtime < CACHE_DAYS * 86400:
        data = f.read_bytes()
        return data if raw else json.loads(data)
    host = urllib.parse.urlsplit(url).hostname
    real = url
    if host.startswith("eutils") and os.environ.get("NCBI_API_KEY"):
        real += "&api_key=" + os.environ["NCBI_API_KEY"]
    err = None
    for n in range(tries):
        wait = 0.4 - (time.time() - _last.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        _last[host] = time.time()
        try:
            h = dict(UA, Accept="*/*") if raw else dict(UA)
            if body is not None:
                h["Content-Type"] = "application/json"
            q = urllib.request.Request(real, data=json.dumps(body).encode() if body is not None else None, headers=h)
            data = urllib.request.urlopen(q, timeout=timeout).read()
            if not raw:
                json.loads(data)
            CACHE.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(".%d" % os.getpid())
            tmp.write_bytes(data)
            tmp.replace(f)
            return data if raw else json.loads(data)
        except urllib.error.HTTPError as e:
            err = "HTTP %d" % e.code
            if e.code in (400, 404):
                raise NotFound(err + " " + e.read()[:200].decode("utf8", "replace"))
            if e.code < 500 and e.code not in (408, 429):
                break
            time.sleep(1.5 * (n + 1) * (3 if e.code == 429 else 1))
        except Exception as e:  # network, timeout, bad JSON
            err = type(e).__name__
            time.sleep(1.5 * (n + 1))
    raise RuntimeError(err)


def guard(fn, *a):
    """Run one source. Keep 'not found' and 'query failed' apart."""
    try:
        r = fn(*a)
        r.setdefault("status", "ok")
        return r
    except NotFound as e:
        return {"status": "not_found", "note": str(e)[:300]}
    except Exception as e:
        return {"status": "failed", "note": "%s: %s" % (type(e).__name__, str(e)[:200])}


# ---------- identity ----------
def parse(text):
    t = text.strip().replace("\u2013", "-")
    m = re.match(r"^(?:chr)?([0-9]{1,2}|X|Y)[-: ](\d+)[-: ]([ACGT]+)[->: ]+([ACGT]+)$", t, re.I)
    if m:
        return {"kind": "vcf", "loc": "-".join([m[1].upper(), m[2], m[3].upper(), m[4].upper()])}
    m = re.match(r"^(N[MR]_\d+(?:\.\d+)?|ENST\d+(?:\.\d+)?)(?:\(([A-Za-z0-9-]+)\))?:\s*([cn]\.\S+)", t)
    if m:
        return {"kind": "hgvs", "transcript": m[1], "gene": m[2], "hgvs": m[3]}
    raise SystemExit("Input must be NM_x.y:c.… (or ENST) or GRCh38 chrom-pos-ref-alt")


def left_align(loc):
    """HGVS places indels at the 3' end of a repeat; gnomAD uses the leftmost position. Without this a common indel looks absent."""
    c, p, r, a = loc.split("-")
    p = int(p)
    if len(r) == len(a):
        return loc
    lo = max(1, p - 300)
    seq = http("https://rest.ensembl.org/sequence/region/human/%s:%d..%d:1" % (c, lo, p + len(r)), dict(coord_system_version="GRCh38"))["seq"].upper()
    if seq[p - lo:p - lo + len(r)] != r:
        raise RuntimeError("reference sequence mismatch at " + loc)
    while True:
        if r and a and r[-1] == a[-1] and (len(r) > 1 and len(a) > 1 or p - 1 >= lo):
            r, a = r[:-1], a[:-1]
            if not r or not a:
                p -= 1
                b = seq[p - lo]
                r, a = b + r, b + a
        else:
            break
    while len(r) > 1 and len(a) > 1 and r[0] == a[0]:
        r, a, p = r[1:], a[1:], p + 1
    return "%s-%d-%s-%s" % (c, p, r, a)


def from_clinvar(name):
    """Resolve names VEP cannot parse (e.g. c.528GAA[1]) through the ClinVar canonical SPDI."""
    ids = http(EUTILS + "esearch.fcgi", dict(db="clinvar", retmode="json", retmax=5, term='"%s"' % name))["esearchresult"]["idlist"]
    res = _summ(ids) if ids else {}
    for i in ids:
        d = res[i]
        if re.sub(r"\([^)]*\)", "", d["title"]).split(" ")[0] == name and len(d.get("variation_set", [])) == 1:
            ac, pos, r, a = d["variation_set"][0]["canonical_spdi"].split(":")
            n = int(ac.split(".")[0][3:])
            chrom = {23: "X", 24: "Y"}.get(n, str(n))
            while r and a and r[-1] == a[-1]:  # trim the shared suffix first: gives the left-aligned change
                r, a = r[:-1], a[:-1]
            k = 0
            while k < min(len(r), len(a)) and r[k] == a[k]:
                k += 1
            r, a, pos = r[k:], a[k:], int(pos) + k
            return "region/%s:%d-%d:1/%s" % (chrom, pos + 1, pos + len(r), a or "-")
    raise NotFound("Unable to parse the HGVS name; no exact ClinVar title either")


def annotate(q):
    opts = dict(refseq=1, hgvs=1, mane=1, numbers=1, vcf_string=1, canonical=1, protein=1, domains=1,
                AlphaMissense=1, SpliceAI=1, CADD=1, REVEL=1)
    notes = []
    if q["kind"] == "vcf":
        c, p, r, a = q["loc"].split("-")
        # VEP region alleles exclude the shared anchor base
        if len(r) != len(a) and r[0] == a[0]:
            p, r, a = int(p) + 1, r[1:] or "-", a[1:] or "-"
        p = int(p)
        end = p + len(r) - 1 if r != "-" else p - 1
        data = http(VEP + "region/%s:%d-%d:1/%s" % (c, p, end, a), opts)
    else:
        if q["transcript"].startswith("ENST"):
            opts.pop("refseq")
        name = q["transcript"] + ":" + q["hgvs"]
        try:
            data = http(VEP + "hgvs/" + urllib.parse.quote(name), opts)
        except NotFound:
            bare = q["transcript"].split(".")[0] + ":" + q["hgvs"]
            try:
                data = http(VEP + "hgvs/" + urllib.parse.quote(bare), opts)
                notes.append("Transcript version %s not available in VEP; unversioned accession used. Verify equivalence." % q["transcript"])
            except NotFound:
                data = http(VEP + from_clinvar(name), opts)
                notes.append("Name resolved through ClinVar: compare c_hgvs with your input.")
    v = data[0]
    ts = v.get("transcript_consequences", [])
    want = q.get("transcript", "").split(".")[0]
    pick = [t for t in ts if want and t["transcript_id"].split(".")[0] == want]
    if not pick:
        g = [t for t in ts if not q.get("gene") or t.get("gene_symbol") == q["gene"]]
        pick = [t for t in g if t.get("mane_select")] or [t for t in g if t.get("canonical")] or g
    if not pick:
        raise NotFound("no transcript consequence")
    t = pick[0]
    loc = v.get("vcf_string")
    loc = loc[0] if isinstance(loc, list) else loc
    if loc and re.fullmatch(r"[0-9XY]+-\d+-[ACGT]+-[ACGT]+", loc):
        loc = left_align(loc)
    if q["kind"] == "hgvs" and re.search(r"\d[ACGT]>[ACGT]$", q["hgvs"]) and t.get("used_ref") and t.get("given_ref") and t["used_ref"] != t["given_ref"]:
        notes.append("REFERENCE MISMATCH: given %s, transcript has %s. Stop and check the HGVS." % (t["given_ref"], t["used_ref"]))
    if not t.get("mane_select"):
        notes.append("Not the MANE Select transcript. Check which transcript is disease-relevant.")
    sp = t.get("spliceai") or {}
    ds = [sp[k] for k in ("DS_AG", "DS_AL", "DS_DG", "DS_DL") if sp.get(k) is not None]
    am = t.get("alphamissense") or {}
    out = dict(status="ok", gene=t.get("gene_symbol") or q.get("gene"), transcript=t["transcript_id"],
               c_hgvs=(t.get("hgvsc") or "").split(":")[-1] or q.get("hgvs"),
               p_hgvs=html.unescape(urllib.parse.unquote((t.get("hgvsp") or "").split(":")[-1])) or None,
               grch38=loc, consequence=t.get("consequence_terms", []), exon=t.get("exon"), intron=t.get("intron"),
               protein_position=t.get("protein_start"), mane_select=bool(t.get("mane_select")),
               cds_position=t.get("cds_start"),
               domains=sorted({d["db"] + ":" + d["name"] for d in t.get("domains", []) if d.get("db") in ("Pfam", "SMART", "PROSITE_profiles", "CDD")})[:8],
               predictions=dict(AlphaMissense=am.get("am_pathogenicity"), CADD=t.get("cadd_phred"), REVEL=t.get("revel"),
                                SpliceAI_max=max(ds) if ds else None),
               other_transcript_consequences=sorted({"%s %s" % (x["transcript_id"], ",".join(x["consequence_terms"])) for x in ts
                                                     if x is not t and x.get("gene_symbol") == t.get("gene_symbol") and x["consequence_terms"] != t["consequence_terms"]})[:6],
               notes=notes)
    return out


def aliases(ident):
    """Names used in papers: c. and p. forms, one- and three-letter."""
    out = []
    c = ident.get("c_hgvs") or ""
    if c:
        out += [c, c[2:]]
        out += [c.replace(">", "->"), c[2:].replace(">", "->")]
        m = re.match(r"c\.(\S*?(?:del|dup))[ACGT]*$", c)
        if m:
            out += ["c." + m[1], m[1]]
    p = (ident.get("p_hgvs") or "").replace("p.", "").strip("()")
    m = re.match(r"^([A-Z][a-z]{2})(\d+)([A-Z][a-z]{2}|=|Ter|\*)(fs\S*)?$", p)
    if m and m[3] != "=":
        a, n, b, fs = m[1], m[2], "Ter" if m[3] == "*" else m[3], m[4]
        if fs:
            out += [a + n + b + "fs", a + n + "fs", AA.get(a, "?") + n + "fs", AA.get(a, "?") + n + AA.get(b, "?") + "fs"]
        else:
            ends = ["Ter", "*", "X", "Stop"] if b == "Ter" else [b]
            out += [a + n + e for e in ends]
            out += [AA.get(a, "?") + n + e for e in (["*", "X"] if b == "Ter" else [AA.get(b, "?")])]
    elif p and "=" not in p:
        out.append(p)
    seen = []
    for x in out:
        if x and "?" not in x and len(x) >= 4 and x not in seen:
            seen.append(x)
    return seen


def alias_regex(names):
    return re.compile("|".join(r"(?<![A-Za-z0-9])(?:p\.\(?|c\.)?%s(?![A-Za-z0-9])" % re.escape(n).replace(r"\ ", r"\s*") for n in sorted(names, key=len, reverse=True)))


# ---------- databases ----------
def gnomad(loc):
    q = """query($id:String!){variant(variantId:$id,dataset:gnomad_r4){variant_id flags
      exome{ac an filters} genome{ac an filters}
      joint{ac an homozygote_count hemizygote_count faf95{popmax popmax_population} populations{id ac an homozygote_count hemizygote_count}}
      in_silico_predictors{id value flags}}}"""
    r = http(GNOMAD, body={"query": q, "variables": {"id": loc}})
    v = (r.get("data") or {}).get("variant")
    c, p = loc.split("-")[:2]
    if not v:
        msg = "; ".join(e.get("message", "") for e in r.get("errors", []))
        if "not found" not in msg.lower():
            raise RuntimeError(msg or "empty response")
        cov = {}
        try:
            z = http(GNOMAD, body={"query": "{region(chrom:\"%s\",start:%s,stop:%s,reference_genome:GRCh38){coverage(dataset:gnomad_r4){exome{pos over_20} genome{pos over_20}}}}" % (c, p, p)})
            for k, rows in z["data"]["region"]["coverage"].items():
                if rows:
                    cov[k] = rows[0]["over_20"]
        except Exception:
            cov = {}
        good = any((x or 0) >= (0.5 if c in "XY" else 0.8) for x in cov.values())  # hemizygous males lower X/Y depth
        return dict(status="not_found", dataset="gnomad_r4", fraction_samples_over_20x=cov,
                    absence_is_reliable=good, note="Not observed." if good else "Not observed, but coverage is low or unknown: absence is NOT established.")
    j = v.get("joint") or {}
    an = j.get("an") or 0
    f = j.get("faf95") or {}
    pops = []
    for x in j.get("populations") or []:
        if x["ac"] and x["an"] and re.fullmatch("[a-z]{3}", x["id"]):
            pops.append(dict(id=x["id"], ac=x["ac"], an=x["an"], af=float("%.3g" % (x["ac"] / x["an"])), hom=x["homozygote_count"], hemi=x["hemizygote_count"]))
    flags = list(v.get("flags") or []) + sorted({y for k in ("exome", "genome") for y in ((v.get(k) or {}).get("filters") or [])})
    return dict(dataset="gnomad_r4", ac=j.get("ac"), an=an, af=float("%.4g" % (j["ac"] / an)) if an else None,
                homozygotes=j.get("homozygote_count"), hemizygotes=j.get("hemizygote_count"),
                grpmax_faf95=f.get("popmax"), grpmax_population=f.get("popmax_population"),
                populations=sorted(pops, key=lambda x: -x["af"]), filters=flags,
                predictors={x["id"]: x["value"] for x in v.get("in_silico_predictors") or []})


def scores(ident):
    """REVEL and BayesDel (no AF) from dbNSFP through MyVariant.info. dbNSFP: non-commercial use."""
    c, p, r, a = ident["grch38"].split("-")
    if len(r) != 1 or len(a) != 1 or "missense_variant" not in ident["consequence"]:
        return dict(status="ok", note="Missense SNV only")
    d = http("https://myvariant.info/v1/variant/chr%s:g.%s%s>%s" % (c, p, r, a), dict(assembly="hg38", fields="dbnsfp.revel.score,dbnsfp.bayesdel.no_af.score")).get("dbnsfp") or {}
    one = lambda x: (max(float(v) for v in x if v is not None) if isinstance(x, list) else x)
    return dict(REVEL=one((d.get("revel") or {}).get("score")), BayesDel_noAF=one(((d.get("bayesdel") or {}).get("no_af") or {}).get("score")),
                note="dbNSFP via MyVariant.info, highest transcript value; non-commercial licence")


def constraint(gene):
    r = http(GNOMAD, body={"query": "{gene(gene_symbol:%s,reference_genome:GRCh38){gnomad_constraint{pli oe_lof_upper mis_z oe_mis_upper}}}" % json.dumps(gene)})
    g = (r.get("data") or {}).get("gene")
    if not g:
        raise NotFound("gene")
    return dict(g.get("gnomad_constraint") or {}, note="LOEUF=oe_lof_upper. Low pLI does not exclude LoF disease in recessive genes.")


def _summ(ids):
    return http(EUTILS + "esummary.fcgi", dict(db="clinvar", retmode="json", id=",".join(ids)))["result"]


def _short(d):
    g = d.get("germline_classification") or {}
    return dict(id=d["uid"], title=d["title"], classification=g.get("description"), review_status=g.get("review_status"),
                last_evaluated=(g.get("last_evaluated") or "")[:10])


def clinvar(ident, hide):
    c = ident["c_hgvs"]
    tx = ident["transcript"].split(".")[0]
    ids = http(EUTILS + "esearch.fcgi", dict(db="clinvar", retmode="json", retmax=20, term='%s[gene] AND "%s"' % (ident["gene"], c)))["esearchresult"]["idlist"]
    hit = None
    if ids:
        res = _summ(ids)
        for i in ids:
            d = res[i]
            for v in d.get("variation_set", []):
                locs = [x for x in v.get("variation_loc", []) if x.get("assembly_name") == "GRCh38"]
                if (len(d["variation_set"]) == 1 and ((tx in d["title"] and (":" + c + " ") in d["title"] + " ") or
                        any(ident["grch38"] and "-".join([x["chr"], x["start"]]) == "-".join(ident["grch38"].split("-")[:2]) and v["canonical_spdi"].endswith(":" + ident["grch38"].split("-")[3]) and len(ident["grch38"].split("-")[2]) == 1 for x in locs))):
                    hit = d
    if not hit:
        raise NotFound("no ClinVar record matched; absence from ClinVar is not evidence")
    links = http(EUTILS + "elink.fcgi", dict(dbfrom="clinvar", db="pubmed", retmode="json", id=hit["uid"]))
    pm = sorted({str(p) for s in links.get("linksets", []) for b in s.get("linksetdbs", []) if b["linkname"] == "clinvar_pubmed" for p in b["links"]}, key=int, reverse=True)
    out = _short(hit)
    if hide:
        out = dict(id=out["id"], title=out["title"], classification="HIDDEN", review_status="HIDDEN")
    out["submissions"] = None if hide else len((hit.get("supporting_submissions") or {}).get("scv", []))
    out["linked_pmids"] = pm
    out["note"] = "Context only. ClinVar labels are not criteria (PP5/BP6 are retired)."
    return out


def neighbours(ident, vid):
    """Other ClinVar variants at the same residue: leads for PS1 / PM5."""
    m = re.match(r"p\.\(?([A-Z][a-z]{2})(\d+)([A-Z][a-z]{2})\)?$", ident.get("p_hgvs") or "")
    if not m or m[3] == "Ter":
        return dict(status="ok", variants=[], note="Not a missense variant")
    ids = http(EUTILS + "esearch.fcgi", dict(db="clinvar", retmode="json", retmax=40, term='%s[gene] AND "%s%s"' % (ident["gene"], m[1], m[2])))["esearchresult"]["idlist"]
    rows = []
    if ids:
        res = _summ(ids)
        for i in ids:
            t = res[i]["title"]
            if i != vid and re.search(r"\(p\.%s%s[A-Z][a-z]{2}\)" % (m[1], m[2]), t) and "Ter)" not in t:
                s = _short(res[i])
                s["same_amino_acid_change"] = "%s%s%s)" % (m[1], m[2], m[3]) in t
                rows.append(s)
    return dict(variants=rows, note="PS1/PM5 need the comparator to be P/LP on independent evidence, plus a splice check.")


def lof_context(gene):
    n = {}
    for k, term in (("pathogenic_nonsense_or_frameshift", '("nonsense"[molecular consequence] OR "frameshift variant"[molecular consequence])'),
                    ("pathogenic_missense", '"missense variant"[molecular consequence]')):
        n[k] = int(http(EUTILS + "esearch.fcgi", dict(db="clinvar", retmode="json", retmax=0, term='%s[gene] AND %s AND ("clinsig pathogenic"[prop] OR "clinsig likely pathogenic"[prop])' % (gene, term)))["esearchresult"]["count"])
    n["benign_missense"] = int(http(EUTILS + "esearch.fcgi", dict(db="clinvar", retmode="json", retmax=0, term='%s[gene] AND "missense variant"[molecular consequence] AND ("clinsig benign"[prop] OR "clinsig likely benign"[prop])' % gene))["esearchresult"]["count"])
    n["note"] = "ClinVar record counts, all submitters. Supports the PVS1 gene-level gate and PP2/BP1 discussion; not proof."
    return n


def cspec(gene, disease=None):
    data = http(CSPEC, timeout=90)["data"]
    found = []
    for svi in data:
        if svi.get("status") != "Released":
            continue
        for rs in svi.get("ruleSets", []):
            if gene in [g.get("label") for g in rs.get("genes", [])]:
                found.append((svi, rs))
    if not found:
        raise NotFound("no released ClinGen specification for this gene; use generic ACMG/AMP + SVI")
    out = []
    for svi, rs in found:
        full = http(rs["@id"])
        full = full.get("data", full)
        crit = {}
        for c in full.get("criteriaCodes", []):
            if str(c.get("applicability", "")).lower() == "not applicable":
                crit[c["label"]] = "NOT APPLICABLE"
                continue
            s = {}
            for e in c.get("evidenceStrengths", []):
                d = html.unescape(e.get("description") or "").replace("\\", "")
                d = re.sub(r"\s+", " ", re.sub(r"</?[a-zA-Z][^>]*>", " ", d)).strip()
                if d and d.lower().strip(" .") not in ("not applicable", "n/a"):
                    s[e["label"]] = d[:1400]
            crit[c["label"]] = s or "NOT APPLICABLE"
        off = sorted(k for k, x in crit.items() if x == "NOT APPLICABLE")
        crit = {k: crit[k] for k in sorted(crit) if k not in off}
        dis = [dict(id=d.get("label"), moi=[m.get("@label") for m in d.get("modeOfInheritance", [])]) for g in full.get("genes", rs.get("genes", [])) if g.get("label") == gene for d in g.get("diseases", [])]
        out.append(dict(id=str(svi.get("svi_id") or svi.get("@id", "")).rsplit("/", 1)[-1], title=svi.get("label") or svi.get("title"), version=svi.get("version"),
                        diseases=dis, criteria=crit, do_not_use=off, rule_set=rs["@id"]))
    return dict(specifications=out, note="Overrides generic thresholds when gene, disease and inheritance match.")


# ---------- literature ----------
def _text(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " ", x))).strip()


def passages(xml, rx, limit):
    """Paragraphs and table rows naming the variant. Table rows keep the caption and header."""
    s = xml.decode("utf8", "replace")
    s = re.sub(r"<ref-list.*?</ref-list>", " ", s, flags=re.S)
    out, used = [], 0
    for tw in re.findall(r"<table-wrap.*?</table-wrap>", s, flags=re.S):
        rows = re.findall(r"<tr.*?</tr>", tw, flags=re.S)
        cells = lambda r: " | ".join(_text(c) for c in re.findall(r"<t[dh][^>]*?(?:/>|>.*?</t[dh]>)", r, flags=re.S))
        hits = [cells(r) for r in rows if rx.search(_text(r))][:4]
        if hits:
            cap = re.search(r"<caption.*?</caption>", tw, flags=re.S)
            head = cells(rows[0]) if rows else ""
            out.append("TABLE %s || HEADER %s || ROW %s" % (_text(cap[0])[:200] if cap else "", head[:400], " || ROW ".join(h[:600] for h in hits)))
    body = re.sub(r"<table-wrap.*?</table-wrap>", " ", s, flags=re.S)
    for p in re.findall(r"<(?:p|title)[ >].*?</(?:p|title)>", body, flags=re.S):
        t = _text(p)
        m = rx.search(t)
        if m:
            a = max(0, m.start() - 450)
            out.append(("…" if a else "") + t[a:m.end() + 550])
    keep = []
    for t in out:
        if t not in keep and used < limit:
            keep.append(t[:1500])
            used += len(keep[-1])
    return keep


CODES = re.compile(r"\b(?:PVS1|PS[1-4]|PM[1-6]|PP[1-5]|BA1|BS[1-4]|BP[1-7])(?:\b|_)")


def search_epmc(gene, names, linked):
    q = '"%s" AND (%s)' % (gene, " OR ".join('"%s"' % n for n in names if len(n) >= 5 or not n.isalnum())[:900] or '"%s"' % names[0])
    r = http(EPMC + "search", dict(query=q, format="json", pageSize=60, resultType="core"), tries=2, timeout=30)
    hits = {h["pmid"]: h for h in r.get("resultList", {}).get("result", []) if h.get("pmid")}
    found = set(hits)
    miss = [p for p in linked if p not in hits]
    for k in range(0, min(len(miss), 120), 40):
        z = http(EPMC + "search", dict(query="SRC:MED AND (%s)" % " OR ".join("EXT_ID:" + p for p in miss[k:k + 40]), format="json", pageSize=60, resultType="core"), tries=2, timeout=30)
        hits.update({h["pmid"]: h for h in z.get("resultList", {}).get("result", []) if h.get("pmid")})
    rows = [dict(pmid=p, pmcid=h.get("pmcid"), year=h.get("pubYear"), title=_text(h.get("title") or ""), abstract=_text(h.get("abstractText") or ""),
                 open_access=h.get("isOpenAccess") == "Y" or h.get("inEPMC") == "Y", text_search_hit=p in found) for p, h in hits.items()]
    return "Europe PMC", q, r.get("hitCount"), rows


def search_ncbi(gene, names, linked):
    """Fallback: PMC full-text search plus PubMed."""
    q = '%s AND (%s)' % (gene, " OR ".join('"%s"' % n for n in names if len(n) >= 5 or not n.isalnum()) or '"%s"' % names[0])
    pmc = http(EUTILS + "esearch.fcgi", dict(db="pmc", term=q, retmode="json", retmax=40))["esearchresult"]
    med = http(EUTILS + "esearch.fcgi", dict(db="pubmed", term=q, retmode="json", retmax=40))["esearchresult"]
    ids, link = set(med.get("idlist", [])), {}
    if pmc.get("idlist"):
        z = http(EUTILS + "esummary.fcgi", dict(db="pmc", id=",".join(pmc["idlist"]), retmode="json"))["result"]
        for i in pmc["idlist"]:
            for a in z.get(i, {}).get("articleids", []):
                if a.get("idtype") == "pmid" and str(a.get("value")) not in ("0", ""):
                    link[str(a["value"])] = "PMC" + i
    found = ids | set(link)
    every = sorted(found | set(linked[:120]), key=int, reverse=True)
    rows = []
    for k in range(0, len(every), 100):
        x = http(EUTILS + "efetch.fcgi", dict(db="pubmed", id=",".join(every[k:k + 100]), retmode="xml"), raw=True).decode("utf8", "replace")
        for a in re.findall(r"<PubmedArticle>.*?</PubmedArticle>", x, flags=re.S):
            p = re.search(r"<PMID[^>]*>(\d+)", a)[1]
            c = re.search(r'IdType="pmc">(PMC\d+)', a.split("<ReferenceList>")[0])
            y = re.search(r"<PubDate>.*?(\d{4})", a, flags=re.S)
            t = re.search(r"<ArticleTitle.*?</ArticleTitle>", a, flags=re.S)
            rows.append(dict(pmid=p, pmcid=link.get(p) or (c[1] if c else None), year=y[1] if y else None, title=_text(t[0]) if t else "",
                             abstract=" ".join(_text(b) for b in re.findall(r"<AbstractText.*?</AbstractText>", a, flags=re.S)),
                             open_access=bool(link.get(p) or c), text_search_hit=p in found))
    return "NCBI PMC + PubMed", q, len(found), rows


_down = {}


def fulltext(pmcid, first):
    order = [("Europe PMC", lambda: http(EPMC + pmcid + "/fullTextXML", raw=True, tries=1, timeout=20)),
             ("NCBI", lambda: http(EUTILS + "efetch.fcgi", dict(db="pmc", id=pmcid[3:], retmode="xml"), raw=True, tries=2, timeout=30))]
    if first != "Europe PMC":
        order = order[1:]
    for name, fn in order:
        if _down.get(name, 0) >= 2:  # stop waiting for a server that is down
            continue
        try:
            x = fn()
            _down[name] = 0
            if b"<body" in x:
                return x
        except NotFound:
            pass
        except RuntimeError:
            _down[name] = _down.get(name, 0) + 1
    return None


def literature(ident, linked, papers, chars, hide):
    names = aliases(ident)
    if not names:
        raise NotFound("no searchable alias")
    rx = alias_regex(names)
    failed = None
    try:
        engine, q, count, rows = search_epmc(ident["gene"], names, linked)
    except RuntimeError as e:
        failed = "Europe PMC: %s; NCBI used instead" % e
        engine, q, count, rows = search_ncbi(ident["gene"], names, linked)
    for x in rows:
        x["in_abstract"] = bool(rx.search(x["abstract"] + " " + x["title"]))
        x["clinvar_linked"] = x["pmid"] in linked
    # abstract hits first, then full-text search hits, then ClinVar-linked papers
    rows.sort(key=lambda x: (-x["in_abstract"], -(x["text_search_hit"] and x["clinvar_linked"]), -x["text_search_hit"], -int(x["year"] or 0)))
    shown, queue, errors = [], [], []
    opened, start = 0, time.time()
    for x in rows:
        x["passages"] = []
        full = None
        if x["pmcid"] and x["open_access"] and opened < papers * 2 and len(shown) < papers and time.time() - start < 150:
            opened += 1
            xml = fulltext(x["pmcid"], engine)
            full = xml is not None
            if full:
                x["passages"] = passages(xml, rx, chars)
                if hide:
                    x["passages"] = [t for t in x["passages"] if not CODES.search(t)]
                for i, t in enumerate(x["passages"]):
                    if CODES.search(t):
                        x["passages"][i] = "[contains another group's ACMG codes: use the underlying data, not the codes] " + t
            else:
                errors.append(x["pmid"])
        if (x["passages"] or x["in_abstract"]) and len(shown) < papers:
            m = rx.search(x["abstract"])
            a = x["abstract"]
            shown.append(dict(pmid=x["pmid"], year=x["year"], title=x["title"], abstract=a[:1500] if not m or m.end() < 1500 else a[max(0, m.start() - 700):m.end() + 700],
                              passages=x["passages"], full_text_read=bool(full)))
        else:
            queue.append(dict(pmid=x["pmid"], year=x["year"], title=x["title"][:160],
                              why="full text read, variant not named (check supplement)" if full else "full text not open or not read" if not (x["pmcid"] and x["open_access"]) or full is False else "beyond paper limit"))
    known = {x["pmid"] for x in rows}
    return dict(engine=engine, engine_note=failed, query=q, aliases=names, text_hits=count, papers=shown, unread_queue=queue[:40], unread_total=len(queue),
                unresolved_pmids=[p for p in linked if p not in known][:40], full_text_unavailable=errors[:40],
                note="Passages are verbatim source text, not conclusions. Same name can refer to another gene or transcript: check. unread_queue may hold decisive cases.")


# ---------- generic, computed leads ----------
def leads(ident, gn, con):
    """Deterministic GENERIC suggestions. A matching ClinGen specification overrides them."""
    out = []
    add = lambda code, why, src: out.append(dict(code=code, why=why, source=src))
    cons = set(ident["consequence"])
    if gn["status"] == "ok" and not gn["filters"]:
        faf = gn["grpmax_faf95"] or 0
        big = [p for p in gn["populations"] if p["an"] >= 2000 and p["ac"] >= 5 and p["af"] > 0.05 and p["id"] not in ("asj", "fin", "ami", "mid")]
        if faf > 0.05 or big:
            add("BA1", "filtering AF %.4g > 0.05" % faf, "gnomAD")
        elif faf < 1e-4 and (gn["af"] or 0) < 1e-4:
            add("PM2_Supporting", "AF %.3g, grpmax FAF %.3g; confirm against disease-specific threshold" % (gn["af"] or 0, faf), "gnomAD")
        else:
            add("BS1?", "grpmax FAF %.4g: compare with the disease-specific maximum credible AF; no generic cut-off exists" % faf, "gnomAD")
    elif gn["status"] == "not_found" and gn.get("absence_is_reliable"):
        add("PM2_Supporting", "not observed in gnomAD v4 with adequate coverage", "gnomAD")
    pr = ident["predictions"]
    sp = pr["SpliceAI_max"]
    canonical = cons & {"splice_acceptor_variant", "splice_donor_variant"}
    if "missense_variant" in cons:
        done = False
        for tool, table in (("REVEL", ((0.932, "PP3_Strong"), (0.773, "PP3_Moderate"), (0.644, "PP3_Supporting"), (0.016, "BP4_Strong"), (0.183, "BP4_Moderate"), (0.290, "BP4_Supporting"))),
                            ("AlphaMissense", ((0.990, "PP3_Strong"), (0.906, "PP3_Moderate"), (0.792, "PP3_Supporting"), (None, None), (0.099, "BP4_Moderate"), (0.169, "BP4_Supporting")))):
            s = pr.get(tool)
            if s is None or done:
                continue
            done = True
            code = next((c for t, c in table[:3] if s >= t), None) or next((c for t, c in table[3:] if t is not None and s <= t), None)
            if code and code.startswith("BP4") and (sp or 0) >= 0.2:
                code = None
            add(code or "no PP3/BP4", "%s %.3f (one pre-chosen tool; do not add others)" % (tool, s), "VEP")
        if (sp or 0) >= 0.2:
            add("PP3_Supporting", "SpliceAI %.2f ≥0.2: possible splice effect (do not count PP3 twice)" % sp, "VEP")
    elif sp is not None and not canonical and not cons & {"stop_gained", "frameshift_variant"}:
        add("PP3_Supporting" if sp >= 0.2 else "BP4_Supporting" if sp <= 0.1 else "no PP3/BP4", "SpliceAI max %.2f" % sp, "VEP")
        intr = re.search(r"\d([+-])(\d+)", ident["c_hgvs"] or "")
        deep = intr and ((intr[1] == "+" and int(intr[2]) >= 7) or (intr[1] == "-" and int(intr[2]) >= 21))
        if sp <= 0.1 and ((cons & {"synonymous_variant"} and "splice_region_variant" not in cons) or deep):
            add("BP7_Supporting", "silent/deep-intronic variant without predicted splice effect", "VEP")
    if cons & {"stop_gained", "frameshift_variant"} or canonical:
        n = [int(x) for x in re.findall(r"\d+", (ident["exon"] or ident["intron"] or ""))][:3:1]
        where = ident["exon"] or ("intron " + str(ident["intron"]))
        last = bool(ident["exon"]) and len(n) >= 2 and n[-2] == n[-1]
        pen = bool(ident["exon"]) and len(n) >= 2 and n[-2] == n[-1] - 1
        add("PVS1?", "null variant, %s; %s. Needs LoF as disease mechanism, then the PVS1 tree" % (where, "last exon: NMD escape likely, reduce strength" if last else "penultimate exon: check last 50 nt" if pen else "NMD expected" if ident["exon"] else "check exon skipping/frame"), "VEP")
    if "start_lost" in cons:
        add("PVS1?", "start-loss: at most Moderate", "VEP")
    if cons & {"inframe_deletion", "inframe_insertion"}:
        add("PM4?", "in-frame length change; not in repeats", "VEP")
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("variant")
    a.add_argument("--gene")
    a.add_argument("--disease", default=None, help="disease under evaluation")
    a.add_argument("--inheritance", default=None)
    a.add_argument("--papers", type=int, default=10, help="papers shown with text")
    a.add_argument("--chars", type=int, default=2600, help="max characters per paper")
    a.add_argument("--hide-assertions", action="store_true", help="blind mode: hide this variant's ClinVar label and passages listing ACMG codes")
    a.add_argument("-o", "--output")
    o = a.parse_args()
    q = parse(o.variant)
    q["gene"] = q.get("gene") or o.gene
    ident = guard(annotate, q)
    pk = dict(input=o.variant, retrieved=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
              context=dict(disease=o.disease, inheritance=o.inheritance), identity=ident)
    if ident["status"] == "ok" and ident["gene"] and ident["grch38"]:
        g = ident["gene"]
        pk["gnomad"] = guard(gnomad, ident["grch38"])
        pr = ident["predictions"]
        for k, n in (("revel_max", "REVEL"),):
            if pr.get(n) is None and (pk["gnomad"].get("predictors") or {}).get(k):
                pr[n] = float(pk["gnomad"]["predictors"][k])
        pk["extra_scores"] = guard(scores, ident)
        for n in ("REVEL", "BayesDel_noAF"):
            if pr.get(n) is None:
                pr[n] = pk["extra_scores"].get(n)
        pk["constraint"] = guard(constraint, g)
        pk["clinvar"] = guard(clinvar, ident, o.hide_assertions)
        pk["same_residue"] = guard(neighbours, ident, pk["clinvar"].get("id"))
        pk["gene_context"] = guard(lof_context, g)
        pk["specification"] = guard(cspec, g)
        pk["literature"] = guard(literature, ident, pk["clinvar"].get("linked_pmids", []), o.papers, o.chars, o.hide_assertions)
        pk["generic_leads"] = leads(ident, pk["gnomad"], pk["constraint"])
        pk["failed_sources"] = [k for k, v in pk.items() if isinstance(v, dict) and v.get("status") == "failed"]
    else:
        pk["failed_sources"] = ["identity"]
        pk["stop"] = "Variant identity not resolved. Do not classify."
    s = json.dumps(pk, ensure_ascii=False, indent=1)
    if o.output:
        Path(o.output).write_text(s, encoding="utf-8")
        print(json.dumps(dict(output=o.output, identity={k: ident.get(k) for k in ("status", "gene", "transcript", "c_hgvs", "p_hgvs", "grch38", "notes")},
                              status={k: v["status"] for k, v in pk.items() if isinstance(v, dict) and "status" in v}, failed_sources=pk["failed_sources"],
                              papers=len(pk.get("literature", {}).get("papers", [])), bytes=len(s)), ensure_ascii=False, indent=1))
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(s)


if __name__ == "__main__":
    main()
