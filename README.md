# ACMG Variant Classification Skill

An agent skill for germline SNV / small-indel classification with ACMG/AMP 2015 and ClinGen rules. The script collects the evidence, the model reads it, and a second script does the scoring.

> **Research use only.** In our blind test about 57% of suggested classes matched the expert panel exactly. Do not use it for clinical sign-out.
> Never enter patient identifiers.

v0.5.0 · Under evaluation · MIT

## What it does

- Queries ClinVar, gnomAD v4, ClinGen specifications (CSpec), Ensembl VEP, Europe PMC / PubMed / PMC. No API key needed.
- Reads open-access full text and returns the exact paragraph or **case-table row** that names the variant.
- Uses the ClinGen gene-specific rules when they exist.
- Checks that every quote is really in the evidence packet; computes points and the 2015 Table 5 class.
- Says which patient or family data would change the class. Keeps "query failed" separate from "not found".

Not covered: CNV, somatic, mitochondrial variants, clinical sign-out.

## Install

Needs Python 3.8+ (standard library only) and internet access.

Download the ZIP (Code → Download ZIP) or clone, and put the folder in your agent's skills directory, named `acmg-variant-classification`, with `SKILL.md` directly inside.

```bash
git clone https://github.com/Alex4Xu/acmg-variant-classification.git
```

Tested in Hermes Agent with DeepSeek-Flash. Other agents that read `SKILL.md` should work but have not been tested.

## Use

Ask in plain language. Replies follow the language of the question.

> Classify NM_000546.6(TP53):c.524G>A for Li-Fraumeni syndrome, autosomal dominant.

Or run the scripts yourself:

```bash
python3 scripts/fetch_evidence.py "NM_000546.6:c.524G>A" --disease "Li-Fraumeni syndrome" --inheritance AD -o packet.json
python3 scripts/score.py evidence.json --packet packet.json
python3 scripts/score.py --codes "PVS1,PM2_Supporting,PM3"
python3 -m unittest discover -s tests
```

Behind a proxy set `HTTPS_PROXY`.

## Evaluation

60 expert-panel variants, 12 per class, answers sealed until all outputs were stored. DeepSeek-Flash, thinking on:

| | Exact five-class match | P/LP ↔ B/LB reversed |
|---|---:|---:|
| Model alone | 16/60 (27%) | 6 |
| Evidence packet, no skill | 35/60 (58%) | 0 |
| This skill | 34/60 (57%) | 0 |

**The gain comes from evidence retrieval. The written instructions did not raise accuracy further**; they add traceability. With thinking turned off, and with a local Qwen4 35B, results with the instructions were lower than with the packet alone (Qwen 26 vs 34 of 60), so **turn thinking on**.

Details, other models and limitations: [docs/EVALUATION.md](docs/EVALUATION.md).

## Known limits

- Public sources rarely contain phenotype, segregation or phase data, so P is often under-called as LP, and LP as VUS.
- Supplementary files and paywalled papers are not read. Unread papers are listed.
- Some specifications need data we do not fetch (for example TP53 functional datasets, aGVGD).

## Data sources and licences

No database content is bundled. ClinGen and gnomAD: CC0, please cite. dbNSFP (REVEL, BayesDel via MyVariant.info), SpliceAI and other predictors carry their own terms, several for **non-commercial use only**; commercial users must check them. Follow NCBI, Ensembl and Europe PMC usage policies.
