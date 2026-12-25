---
name: acmg-variant-classification
description: Classify a germline SNV or small indel with ACMG/AMP 2015 and ClinGen rules. Collects ClinVar, gnomAD, ClinGen specification and full-text literature evidence, then computes a suggested class with traceable quotes. Use when the user gives an HGVS variant (e.g. NM_000546.6:c.329G>A) or asks for ACMG 变异分级, 变异评级, 致病性评估, VUS review, or evidence codes such as PVS1/PM2/PS3. Not for CNV, somatic or mitochondrial variants.
license: MIT
compatibility: Python 3.8+ (standard library only) and internet access to NCBI, Ensembl, gnomAD, ClinGen and Europe PMC.
metadata:
  version: "1.0.0-beta.2"
  author: Alex4Xu and contributors
---

# ACMG/AMP variant classification

You read evidence. The scripts fetch data and do the arithmetic. **Never compute the class yourself and never cite anything that is not in the packet.** Answer in the user's language.

Research use only. Do not send names, IDs, dates of birth or other patient identifiers to any script or website.

## Workflow (one variant at a time)

Run commands from this skill's directory (or use absolute script paths). On Windows use `python` if `python3` is missing.

**1. Scope.** Germline SNV/small indel only. CNV, somatic, mitochondrial: say this skill does not cover it, name the right standard (CNV: ACMG/ClinGen 2020, Riggs), and stop. **Give no class and no points for these, even if you know the answer.** You need a transcript HGVS or GRCh38 `chrom-pos-ref-alt`. GRCh37 coordinates: ask for HGVS. Ask which disease and inheritance is being assessed; if unknown, use the disease in the ClinGen specification, or the main disease of the gene, and say so. Missing phenotype or family data does not stop classification; it only means PP4, PP1, PS2 and PM6 cannot come from this patient.

**2. Fetch.** Takes 1–4 minutes.
```
python3 scripts/fetch_evidence.py "NM_000546.6:c.329G>A" --disease "Li-Fraumeni syndrome" --inheritance AD -o packet.json
```
Read `packet.json`. If `stop` is present or identity notes say REFERENCE MISMATCH, report that and stop. A source marked `failed` is **unknown**, never "absent": rerun once, then report the gap.

**3. Choose the rules.** If `specification` matches the gene, disease and inheritance, follow its text and strengths exactly; codes in `do_not_use` are forbidden. Otherwise use `references/criteria.md`. `generic_leads` are generic starting points: replace them with the specification's own thresholds.

**4. Go through every group and write `evidence.json`.** Check each: population (BA1 BS1 PM2 BS2) · computation (PP3 BP4 BP7) · variant type (PVS1 PM4 BP3) · residue/region (PS1 PM5 PM1 PP2 BP1) · functional studies (PS3 BS3) · patients and families (PS4 PM3 PS2 PM6 PP1 BS4 PP4 BP2 BP5).
```json
{"specification": "GN009 v2.4",
 "evidence": [
  {"code": "PM2_Supporting", "source": "gnomAD", "quote": "\"grpmax_faf95\": 2.8e-07",
   "reason": "Below the specification cut-off 0.00003", "certainty": "clear"},
  {"code": "PM3", "source": "PMID:12345678", "quote": "patient 7 was compound heterozygous for c.10A>G and c.55del",
   "reason": "1 proband, second allele pathogenic, phase confirmed = 1 point", "certainty": "needs_check"}],
 "considered_not_used": [{"code": "PS3", "reason": "assay had no controls"}]}
```
- `quote`: copy exact text from the packet. The script checks it.
- `certainty`: `clear` when the quoted data meets the rule directly. `needs_check` when you had to assume something (phase, independence of cases, phenotype match, assay validity).
- Write the strength in the code when it is not the default (`PS3_Moderate`, `PVS1_Strong`). One line per criterion.
- Use a criterion only if you can quote the observation it needs. Real but incomplete evidence: lower strength plus `needs_check`. No observation: put it in `considered_not_used`.
- Before scoring, reread each line and ask: is this the exact variant, the right disease, an independent observation, and not already counted under another code? Remove it if not.

**5. Score.**
```
python3 scripts/score.py evidence.json --packet packet.json
```
If a quote is not found or a code is dropped, fix `evidence.json` and rerun. Do not edit the class.

`patient_data_that_would_change_class` lists patient or family facts that would move the class. In blind tests this was the main gap: public sources rarely contain them. Ask the user about the top one or two (matching phenotype? parents tested? second allele and phase?) and rescore if they answer.

**6. Report**, following `references/report.md`: suggested class, points, evidence table with sources, items for human review, what would change the class. Give a class even when items need review, and label it "research suggestion" in the user's language. Do not replace the class with "cannot determine" unless identity failed.

## Rules most often broken

1. **ClinVar labels are not evidence.** PP5 and BP6 are retired. ACMG codes printed in a paper or expert table are also labels: use the data behind them. If your class differs from ClinVar, explain; do not change codes to match.
2. **PM2 is Supporting** unless the specification says otherwise. Not observed counts only when `absence_is_reliable` is true.
3. **One computational tool only.** Use the specification's tool, otherwise the first available of REVEL, AlphaMissense. No PP3 for null variants scored with PVS1.
4. **PVS1 needs loss of function as the disease mechanism** and the decision tree in `references/criteria.md`. Not every truncation is PVS1.
5. **The variant's own reports cannot support its PS1 or PM5.** These need a *different* nucleotide change (PS1) or a *different* amino acid at the same residue (PM5). Comparator graded by an expert panel, or P by several agreeing submitters: `clear`. Single submitter or Likely Pathogenic only: PM5_Supporting and `needs_check`. VUS or conflicting: do not use.
6. **A name in a table is not a case.** PS4 needs unrelated patients with the matching phenotype, counted one by one (family, cohort and republished cases once). A row that only lists the variant, a "reported as pathogenic" sentence, or a percentage gives no PS4. For recessive and X-linked disease use PM3 or the specification's rule instead of PS4.
7. **PM3 only for recessive disease**, PS4 mostly for dominant. A healthy heterozygous carrier says nothing against a recessive variant (no BS2).
8. **PS3 needs an assay of this exact variant** with normal and abnormal controls. No controls: no PS3.
9. **Alias traps.** A passage may name the same change in another gene or older numbering. Check gene and transcript before using it.
10. **Pathogenicity, patient status and reproductive risk are three separate answers.** For carrier screening see `references/carrier-screening.md`.

## If the script cannot run

Without Python or internet, say so. Ask the user for the data, apply `references/criteria.md`, and add points by hand using its table. State that quotes were not checked automatically.
