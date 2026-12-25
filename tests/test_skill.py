"""python3 -m unittest discover -s tests   (offline)"""
import json, re, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_evidence as F
import score as S


class Score(unittest.TestCase):
    def cls(self, codes):
        return S.grade(codes)["points_class"]

    def test_combinations(self):
        for codes, want in [(["PVS1", "PM2"], "Likely Pathogenic"), (["PVS1", "PM2", "PP4"], "Pathogenic"), (["PVS1", "PS3"], "Pathogenic"),
                            (["PM2"], "Uncertain Significance"), (["BA1"], "Benign"), (["BS1", "BP4"], "Likely Benign"), (["BS1", "BS2"], "Benign"),
                            (["BP4"], "Uncertain Significance"), (["BP4", "BP7"], "Likely Benign"), (["BP4_Moderate"], "Likely Benign"),
                            (["PM2_Supporting", "BP4", "BP7"], "Likely Benign"), ([], "Uncertain Significance")]:
            self.assertEqual(self.cls(codes), want, codes)

    def test_pm2_default_supporting(self):
        self.assertEqual(S.parse_code("PM2"), ("PM2", 1))
        self.assertEqual(S.parse_code("PM2_Moderate"), ("PM2", 2))

    def test_spelling(self):
        for t in ("PM3_VeryStrong", "PM3_Very Strong", "pm3 very strong".upper(), "PM3_Very"):
            self.assertEqual(S.parse_code(t), ("PM3", 8), t)
        self.assertEqual(S.parse_code("PVS1_Strong (RNA)"), ("PVS1", 4))
        self.assertEqual(S.parse_code("BA1_StandAlone"), ("BA1", -8))

    def test_rejects(self):
        for t in ("PP5", "BP6", "PM9", "PX1", "PM2_Huge", "BA1_Strong", "", None):
            with self.assertRaises(ValueError, msg=t):
                S.parse_code(t)

    def test_caps_and_duplicates(self):
        self.assertEqual(S.grade(["PM1", "PP3_Strong"])["total"], 4)
        self.assertEqual(S.grade(["PP1_Strong", "PP4_Strong"])["total"], 5)
        self.assertEqual(S.grade(["PM2", "PM2"])["total"], 1)

    def test_quotes_and_dependence(self):
        pk = {"gnomad": {"grpmax_faf95": 2.8e-07}, "literature": {"papers": [{"abstract": 'Patient 7 carried "c.10A>G" in trans.'}]}}
        ev = {"specification": "generic", "evidence": [
            {"code": "PVS1", "quote": '"grpmax_faf95": 2.8e-07', "certainty": "clear"},
            {"code": "PM3", "quote": "Patient 7 carried \"c.10A>G\" in trans.", "certainty": "clear"},
            {"code": "PS3", "quote": "enzyme activity was abolished", "certainty": "clear"}, {"code": "PP5", "quote": "x"}]}
        r = S.assess(ev, pk)
        self.assertEqual([e["quote_in_packet"] for e in r["evidence"]], [True, True, False])
        self.assertEqual(r["points"], 14)
        self.assertEqual(S.grade(["PVS1", "PM3"])["total"], 10)
        self.assertFalse(any("PP5" in c for c in r["codes"]))
        self.assertTrue(any("PS3" in x and "not found" in x for x in r["needs_human_review"]))

    def test_next_steps(self):
        n = S.next_steps(["PVS1_VeryStrong", "PM2_Supporting"])
        self.assertIn("PP4_Supporting -> Pathogenic", n)
        self.assertFalse(any(x.startswith("PM2") for x in n))

    def test_failed_source_is_reported(self):
        r = S.assess({"evidence": []}, {"failed_sources": ["gnomad"]})
        self.assertFalse(r["stable"])
        self.assertTrue(any("gnomad" in x for x in r["needs_human_review"]))

    def test_cli_bad_json(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.json"
            f.write_text("{not json", encoding="utf-8")
            r = subprocess.run([sys.executable, str(ROOT / "scripts/score.py"), str(f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("error", json.loads(r.stdout))


class Fetch(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(F.parse("NM_000546.6(TP53):c.329G>A")["gene"], "TP53")
        self.assertEqual(F.parse("chr17:7676040:C:T")["loc"], "17-7676040-C-T")
        self.assertEqual(F.parse("17-7676040-C-T")["kind"], "vcf")
        for bad in ("TP53 R110H", "c.329G>A", ""):
            with self.assertRaises(SystemExit):
                F.parse(bad)

    def test_left_align(self):
        ref = "GATTCTTCTTCAG"  # starts at position 101; TTC repeat 104-112
        old, F.http = F.http, lambda url, params=None, **k: {"seq": ref[int(re.search(r":(\d+)\.\.", url)[1]) - 101:int(re.search(r"\.\.(\d+)", url)[1]) - 100]} if int(re.search(r":(\d+)\.\.", url)[1]) >= 101 else {"seq": "N" * (101 - int(re.search(r":(\d+)\.\.", url)[1])) + ref[:int(re.search(r"\.\.(\d+)", url)[1]) - 100]}
        try:
            self.assertEqual(F.left_align("1-108-CTTC-C"), "1-102-ATTC-A")
            self.assertEqual(F.left_align("1-103-T-G"), "1-103-T-G")
        finally:
            F.http = old

    def test_aliases(self):
        a = F.aliases(dict(c_hgvs="c.884C>G", p_hgvs="p.Ser295Ter"))
        for x in ("c.884C>G", "Ser295*", "S295X", "S295*"):
            self.assertIn(x, a)
        rx = F.alias_regex(F.aliases(dict(c_hgvs="c.329G>A", p_hgvs="p.Arg110His")))
        for t in ("the R110H mutant", "p.(Arg110His)", "c.329G>A;", "p.R110H"):
            self.assertTrue(rx.search(t), t)
        for t in ("c.1329G>A", "GR110H", "R110HX", "Arg110Cys"):
            self.assertFalse(rx.search(t), t)
        self.assertIn("Leu731Serfs", F.aliases(dict(c_hgvs="c.2191del", p_hgvs="p.Leu731SerfsTer7")))

    def test_table_rows(self):
        x = b"<body><table-wrap><caption><p>Cases</p></caption><table><tr><th>ID</th><th>Variant</th></tr><tr><td>P1</td><td>c.329G&gt;A</td></tr><tr><td>P2</td><td>c.1A&gt;G</td></tr></table></table-wrap><p>We saw R110H twice.</p></body><ref-list><p>R110H cited</p></ref-list>"
        out = F.passages(x, F.alias_regex(["c.329G>A", "R110H"]), 3000)
        self.assertEqual(len(out), 2)
        self.assertIn("P1 | c.329G>A", out[0])
        self.assertNotIn("P2", out[0])

    def test_guard_keeps_failure_and_absence_apart(self):
        def nf():
            raise F.NotFound("x")

        def bad():
            raise RuntimeError("timeout")
        self.assertEqual(F.guard(nf)["status"], "not_found")
        self.assertEqual(F.guard(bad)["status"], "failed")

    def ident(self, **k):
        return dict(dict(consequence=["missense_variant"], c_hgvs="c.1A>G", exon="3/9", intron=None,
                         predictions=dict(REVEL=None, AlphaMissense=None, CADD=None, SpliceAI_max=0.0)), **k)

    def test_leads(self):
        bad = dict(status="failed")
        self.assertEqual(F.leads(self.ident(), bad, {}), [])
        low = dict(status="not_found", absence_is_reliable=False)
        self.assertEqual(F.leads(self.ident(), low, {}), [])
        i = self.ident(predictions=dict(REVEL=0.95, AlphaMissense=0.05, SpliceAI_max=0))
        codes = [x["code"] for x in F.leads(i, low, {})]
        self.assertEqual(codes, ["PP3_Strong"])
        i = self.ident(consequence=["stop_gained"], exon="9/9")
        self.assertIn("last exon", F.leads(i, low, {})[0]["why"])
        i = self.ident(consequence=["stop_gained"], exon="8/9")
        self.assertIn("penultimate", F.leads(i, low, {})[0]["why"])


class Package(unittest.TestCase):
    def test_frontmatter(self):
        t = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        fm = t.split("---")[1]
        self.assertRegex(fm, r"\nname: acmg-variant-classification\n")
        d = re.search(r"\ndescription: (.*)\n", fm)[1]
        self.assertLessEqual(len(d), 1024)
        self.assertLess(len(t.splitlines()), 200)
        for f in re.findall(r"(?:references|scripts)/[\w-]+\.(?:md|py)", t):
            self.assertTrue((ROOT / f).exists(), f)

    def test_no_local_or_secret_text(self):
        for f in ROOT.rglob("*"):
            if f.is_file() and f.suffix in (".md", ".py", ".json", ".yml") and ".git" not in f.parts and f.name != "test_skill.py":
                t = f.read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"/home/\w+/|/ssd/|[A-Z]:\\Users|sk-[A-Za-z0-9]{16}|ghp_\w{20}", t), str(f))


if __name__ == "__main__":
    unittest.main()
