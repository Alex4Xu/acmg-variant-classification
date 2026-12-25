# Generic ACMG/AMP + ClinGen criteria (use when no matching specification exists)

Verified 2026-09-25 against primary full texts (EuropePMC fullTextXML / ClinGen PDFs). Every number below was read from the cited source, not from memory. When a VCEP/CSpec exists for the gene-disease pair, the VCEP value wins.

Status (checked 2026-09-25):
- The ClinGen SVI Working Group was retired in April 2025. The current index is the ClinGen Variant Classification Guidance page: https://clinicalgenome.org/tools/clingen-variant-classification-guidance/
- ACMG/AMP/CAP/ClinGen SVC v4.0 (points-based) is still **forthcoming / in community pilot** (ACMG 2026 pilot poster; no final publication found). Do not sign out under v4 draft rules.

---

## 1. Point scale and combining (Tavtigian 2018/2020; SVI PM2 v1.0)

Points: Supporting 1, Moderate 2, Strong 4, Very Strong 8 (benign negative).
Bands (Tavtigian 2020 Hum Mutat, PMID 32720330, Table 3): Pathogenic ≥10; LP 6–9; VUS 0–5; LB −1 to −6; Benign ≤−7.

Additional combining rule from SVI PM2 v1.0: **1 Very Strong + 1 Supporting = Likely Pathogenic** (Post_P 0.988). This exists so that PVS1 + PM2_Supporting is still LP after PM2 was downgraded. `scripts/score.py` implements it.

Two or more Very Strong criteria (e.g. PVS1 + PS2_VeryStrong or PM3_VeryStrong) are ≥16 points → Pathogenic. Table 5 of the 2015 guideline never enumerated this, so `scripts/score.py` handles it explicitly.

BP4_Moderate (Pejaver 2022) has no Table 5 home. The paper's interim options: (i) BS + BP4_Moderate → LB; (ii) BP4_Moderate alone, or BP4_Moderate + one other BP → LB; or count it as −2 in the point system. `scripts/score.py` applies these rules.

## 2. PP3 / BP4 missense tools (Pejaver 2022 AJHG, PMID 36413997, Table 2; Bergquist 2025 GIM, PMID 40084623, Table 1)

Rules (Pejaver Table 4):
- Pick **one** calibrated tool before seeing its score, preferably before seeing other evidence. Do not build an uncalibrated consensus of several tools.
- Apply the strength of the interval the score falls in (maximum strength is tool-specific).
- **PM1 + PP3 combined is capped at Strong.**
- PM2/BS1 may be combined with PP3/BP4 only when the tool does not use allele frequency (REVEL, BayesDel **noAF**). BayesDel_addAF is NOT the calibrated version.

Thresholds (P = PP3, B = BP4; bracket notation as published):

| Tool | B_VeryStrong | B_Strong | B_Moderate | B_Supporting | P_Supporting | P_Moderate | P_Strong |
|---|---|---|---|---|---|---|---|
| REVEL | ≤0.003 | (0.003,0.016] | (0.016,0.183] | (0.183,0.290] | [0.644,0.773) | [0.773,0.932) | ≥0.932 |
| BayesDel (noAF) | – | – | ≤−0.36 | (−0.36,−0.18] | [0.13,0.27) | [0.27,0.50) | ≥0.50 |
| CADD (phred) | – | ≤0.15 | (0.15,17.3] | (17.3,22.7] | [25.3,28.1) | ≥28.1 | – |
| VEST4 | – | – | ≤0.302 | (0.302,0.449] | [0.764,0.861) | [0.861,0.965) | ≥0.965 |
| MutPred2 | – | ≤0.010 | (0.010,0.197] | (0.197,0.391] | [0.737,0.829) | [0.829,0.932) | ≥0.932 |
| PrimateAI | – | – | ≤0.362 | (0.362,0.483] | [0.790,0.867) | ≥0.867 | – |
| PolyPhen2 | – | – | ≤0.009 | (0.009,0.113] | [0.978,0.999) | ≥0.999 | – |
| SIFT | – | – | ≥0.327 | [0.080,0.327) | (0,0.001] | 0 | – |
| MPC | – | – | – | – | [1.360,1.828) | ≥1.828 | – |
| PhyloP | – | – | ≤0.021 | (0.021,1.879] | [7.367,9.741) | ≥9.741 | – |

Bergquist 2025 (Table 1) adds three tools. It also reports a 3-point level in anticipation of SVC v4; under the current 2015 framework, the "(+3)/(−3)" interval still counts as **Moderate**:

| Tool | B_Strong(−4) | B(−3) | B_Moderate(−2) | B_Supporting(−1) | Indeterminate | P_Supporting(+1) | P_Moderate(+2) | P(+3) | P_Strong(+4) |
|---|---|---|---|---|---|---|---|---|---|
| AlphaMissense | – | ≤0.070 | [0.071,0.099] | [0.100,0.169] | [0.170,0.791] | [0.792,0.905] | [0.906,0.971] | [0.972,0.989] | ≥0.990 |
| ESM1b | – | ≥8.8 | [−3.1,8.7] | [−6.3,−3.2] | [−10.6,−6.4] | [−12.1,−10.7] | [−13.9,−12.2] | [−23.9,−14.0] | ≤−24.0 |
| VARITY_R | ≤0.036 | [0.037,0.063] | [0.064,0.116] | [0.117,0.251] | [0.252,0.674] | [0.675,0.841] | [0.842,0.914] | [0.915,0.964] | ≥0.965 |

(ESM1b is inverted: more negative = more damaging.) Bergquist's recalculated REVEL/BayesDel/MutPred2/VEST4 intervals match Pejaver's within rounding.

Commonly quoted but **wrong** values: REVEL ≥0.7/≤0.3 (a pre-calibration convention, not Pejaver); AlphaMissense 0.564 / 0.34 (developer cut-offs); "AlphaMissense has no validated ACMG threshold" (outdated since Bergquist 2025). ACGS 2024 (UK) uses REVEL <0.4 for BP4. That is a national variant; state it explicitly if you use it.

## 3. Splicing (Walker 2023 AJHG, PMID 37352859)

- SpliceAI (max Δ) **≥0.2 → PP3**; **≤0.1 → BP4**. For variants outside the ±1,2 dinucleotides, both are moderate-level evidence in the calibration; apply the codes at Supporting unless a VCEP says otherwise. Scores between 0.1 and 0.2 get neither code.
- Canonical ±1,2 variants: use the PVS1 tree. **Do not add PP3** for the same splicing prediction.
- RNA/splicing assay data are captured as **PVS1_[strength] (RNA)** by the PVS1 tree, not as PS3. Not applicable if a plausible rescue exists.
- BP7: synonymous variants, and intronic variants at or beyond **+7 / −21**, that also meet BP4 (no predicted splice impact). Not inside the splice region. A silent variant proven to have no splicing effect in vitro gets **BP7_Strong (RNA)**, but only when other coding effects are excluded.
- PS1 can be used for a same-splice-effect variant with an equal or stronger prediction (see Walker Table 2 / VCEP).

## 4. PVS1 (Abou Tayoun 2018 Hum Mutat, PMID 30192042; Figure 1 + text)

Gene-level gate (Table 1):
- Full tree: gene-disease validity Strong/Definitive, **≥3 LoF variants classified Pathogenic without PVS1**, and **>10% of phenotype-associated variants are LoF** (spread across >1 exon unless the gene is single-exon).
- Downgrade **one** level: validity ≥Moderate AND ≥2 LoF variants associated with the phenotype AND a null mouse model recapitulates the phenotype.
- Downgrade **two** levels: validity ≥Moderate AND (≥2 LoF variants OR a null mouse model).
- No evidence that LoF causes the disease → no PVS1 at any strength.

Variant-level (tree):
- Nonsense/frameshift **predicted to undergo NMD** (PTC not in the 3′-most exon or the 3′-most 50 nt of the penultimate exon) AND the exon is in the biologically relevant transcript(s) → **PVS1**. If the exon is absent from relevant transcripts, or LoF variants in that exon are frequent in the population → **no PVS1 at any strength**.
- **NMD not predicted**: truncated/altered region critical to function → **PVS1_Strong**. Role unknown: first, if LoF variants in the exon are frequent in the population or the exon is absent from relevant transcripts → **N/A**. Otherwise, >10% of protein removed → **PVS1_Strong**; <10% → **PVS1_Moderate**.
- Canonical ±1,2 splice: predict the outcome (exon skipping / cryptic site). Frameshift + NMD in a relevant exon → PVS1. In-frame → PVS1_Strong if the region is critical, else follow the >10% rule. There must be no strong cryptic site within ±20 nt that could restore in-frame splicing. No PP3.
- Deletions: full-gene deletion → PVS1 (and Pathogenic is warranted for a known HI gene absent conflict). Exon deletions follow the frame/NMD logic above.
- Duplications: proven in tandem + frameshift/NMD → PVS1. **Presumed** in tandem + frameshift/NMD → **PVS1_Strong**. Proven not in tandem, or unknown length/frame effect → no PVS1.
- Initiation codon: SVI generally does **not** support PVS1/PVS1_Strong. ≥1 pathogenic variant upstream of the closest potential in-frame start → **PVS1_Moderate**; none → **PVS1_Supporting**. An alternative functional start used by another relevant transcript → N/A.
- Editable tree: https://clinicalgenome.org/docs/clingen-svi-pvs1-decision-tree-editable/

## 5. PS3 / BS3 functional (Brnich 2019 Genome Med, PMID 31892348)

Four steps: define mechanism → assay class applicable → validate this specific assay instance → apply.
- Without both normal and abnormal controls, or without replicates → no functional evidence.
- Controls + replicates but **≤10 validation variants** (or an established kit/class lacking documented controls) → **PS3_Supporting / BS3_Supporting**.
- **≥11 total validation controls** (pathogenic + benign mix), no formal statistics → **PS3_Moderate / BS3_Moderate**.
- Formal OddsPath: >2.1 PS3_Supporting; >4.3 PS3_Moderate; >18.7 PS3; >350 PS3_VeryStrong; <0.48 BS3_Supporting; <0.23 BS3_Moderate; <0.053 BS3 (benign capped at Strong). 0.48–2.1 is indeterminate.
- Brnich asks VCEPs **not** to cap strength by assay class. "PS3 capped at Moderate (SVI 2024)" is not a ClinGen rule; the cap is set by control count / OddsPath.

## 6. PS2 / PM6 de novo (SVI v1.1)

Label: confirmed parental relationships → **PS2_x**; assumed/unconfirmed → **PM6_x**. Points per de novo proband:

| Phenotype | Confirmed parentage | Assumed parentage |
|---|---|---|
| Highly specific for the gene | 2 | 1 |
| Consistent, not highly specific | 1 | 0.5 |
| Consistent, not specific, high genetic heterogeneity | 0.5 | 0.25 |
| Not consistent | 0 | 0 |

Summed points → strength: **0.5 Supporting; 1 Moderate; 2 Strong; 4 Very Strong**. (These points are not Tavtigian points.) Parents not tested for the variant or for parentage → 0 points.
Parentage: ACGS 2024 treats trio ES/GS with a relationship/Mendelian-consistency check as confirmed maternity and paternity. Record which check was done. The de novo event must normally be in the **proband being interpreted**.

Additional SVI v1.1 rules (re-read from the primary PDF 2026-12-25):
- X-linked exception (SVI v1.1): if the variant arose de novo in an unaffected carrier mother and the family history is consistent (no affected brothers or other male relatives apart from her affected sons), de novo criteria may be applied. Record the grandparental genotypes and whether those relationships were confirmed (PS2_x) or assumed (PM6_x).
- High-heterogeneity row: at most 1 point in total may contribute.
- AR condition without an additional P/LP variant: decrease strength by one level.
- Apparent germline mosaicism (several affected siblings, both parents negative): parental relationships must be confirmed.

## 7. PM3 in trans (SVI v1.0, 2019)

Points per affected proband (all variants must meet PM2):

| Other allele | Confirmed in trans | Phase unknown |
|---|---|---|
| Pathogenic | 1.0 | 0.5 |
| Likely pathogenic | 1.0 | 0.25 |
| Homozygous (the variant itself) | 0.5 (max 1.0 total across homozygotes) | N/A |
| VUS (rare) | 0.25 (max 0.5 total) | 0 |

Strength: **0.5 PM3_Supporting; 1.0 PM3; 2.0 PM3_Strong; 4.0 PM3_VeryStrong**. Deduplicate probands across publications. A proband used for PM3 is not also counted for PS4.

## 8. PP1 / BS4 and PP4 (Biesecker 2024 AJHG, PMID 38103548; Jarvik 2016 AJHG, PMID 27236918)

Biesecker 2024 (current ClinGen guidance) treats PP4 (phenotype specificity / locus evidence) and PP1 (co-segregation) as **one coupled locus-evidence budget**:
- PP4 points come from the diagnostic yield of testing the gene(s) for that phenotype (Table 2: 33% → 2 points, 50.6% → 3, 68% → 4, 81.6% → 5, 90.2% → 6, …, 99.9% → 12). The yield is shared across the candidate variants on the allele.
- Co-segregation points (Table 3): AR affected 2.0 each; AR unaffected 0.4 each; AD affected + unaffected 1.0 each; XLR males 1.0 each. Count unaffected relatives only when penetrance is full. Do not count parents used to set phase. For reduced-penetrance AD, count affected relatives only.
- Combined PP1+PP4 is **capped at +5 points per allele**. Table 4 converts points to the maximum allowable codes: 1–1.9 → PP1_Supporting or PP4_Supporting; 2–2.9 → one Moderate or two Supporting; 3–3.9 → Moderate + Supporting; 4–4.9 → PP1_Strong / PP4_Strong / Moderate + Moderate; ≥5 → Strong + Supporting.
- High locus heterogeneity (e.g. BBS) → use PP4 with caution. Diagnostic yield ≤90% → count points only for the known locus fraction.

Jarvik 2016 (classic N / Bayes-factor method; N = probability of the observed co-segregation if the variant is not causal):

| Strength | Single family | >1 family |
|---|---|---|
| Supporting | N ≤ 1/8 | N ≤ 1/4 |
| Moderate | N ≤ 1/16 | N ≤ 1/8 |
| Strong | N ≤ 1/32 | N ≤ 1/16 |

The often-quoted "LOD ≥1.9 = Supporting, ≥3 = Moderate, ≥5 = Strong" has **no ClinGen source**. Do not use it. (For scale: N = 1/8 ≈ LOD 0.9; 1/32 ≈ LOD 1.5.)

## 9. Population frequency (Ghosh 2018; SVI PM2 v1.0; ClinGen VCEP Review Committee gnomAD v4 guidance v3, June 2025)

- **BA1** (generic): AF **>0.05** in any continental population with **≥2,000 observed alleles**, unless the gene/variant is on the BA1 exception list or a VCEP sets a lower gene-specific threshold (Ghosh 2018, PMID 30311383).
- **Statistic to use for BA1/BS1 in gnomAD v4: the joint (exome+genome) GroupMax Filtering AF** ("Grpmax Filtering AF" in the browser = lower bound of the 95% CI in the ancestry group with the highest FAF). Bottlenecked groups (Amish, Ashkenazi Jewish, Finnish, Middle Eastern, "remaining") are excluded from grpmax by design.
  - GraphQL (`dataset: gnomad_r4`): `variant(variantId:"1-169543058-T-C", dataset: gnomad_r4){ caid joint{ ac an homozygote_count filters faf95{popmax popmax_population} } }`. Live-verified 2026-09-25: F5 c.2032A>G → CA1234163, joint faf95 popmax 0.00173 (eas).
- **PM2** (SVI v1.0): default **PM2_Supporting**. Do not use "strict absence" thresholds with gnomAD v4 (biobank-derived, so it contains some affected individuals). Use a calculated threshold: prevalence, inheritance, penetrance, allelic and genetic heterogeneity (Whiffin 2017). Record the gnomAD version in the evidence text.
- Calculator: https://www.cardiodb.org/allelefrequencyapp/ (Whiffin max credible AF). The old URL `clinicalgenome.org/tools/calculator-af/` returns 404 (checked 2026-09-25).

## 10. Codes with no general ClinGen point table

PS4, BS2, BP2 and BP5 have **no general ClinGen point system**. Only VCEP/CSpec rules exist. Use the VCEP spec. If there is none, use the 2015 wording plus a documented lab rule. ACGS 2024 (UK) allows PS4_Moderate for ≥2 unrelated affected individuals and PS4_Supporting for 1 (rare specific phenotype, AD, absent from gnomAD), and prefers PM3 over PS4 for recessive disease. Cite it as ACGS if you use it.

PP5/BP6: retired. Do not use.

## 11. Practical rule for each remaining code

- **PS1**: same amino-acid change, *different* nucleotide change, comparator Pathogenic on independent evidence (LP comparator: Moderate). Exclude a splice effect.
- **PM5**: different missense change at the same residue, comparator Pathogenic (LP: Supporting). Not together with PM1 for the same residue-hotspot argument.
- **PM1**: named hotspot or critical functional residue without benign variation. A Pfam/SMART domain name alone is not enough.
- **PP2**: gene with low benign missense rate and missense as a common mechanism (gnomAD missense Z > 3.09 is a common guide). **BP1**: missense where only truncating variants cause disease.
- **PS4**: variant enriched in unrelated affected people. Rare dominant disease: count unrelated probands with matching phenotype. Use the specification's table when present.
- **BS1**: frequency above the maximum credible allele frequency = prevalence × maximum allelic contribution × maximum genetic contribution ÷ penetrance (÷2 for dominant; square root for recessive). State the inputs.
- **BS2**: observed in healthy adults in a state that should cause disease (homozygous for recessive, heterozygous for fully penetrant early-onset dominant, hemizygous male for X-linked).
- **BP2**: in trans with a pathogenic variant in a fully penetrant dominant disorder, or in cis with a pathogenic variant. **BP5**: another confirmed molecular cause explains the disease.
- **PM4**: in-frame indel outside repeats, or stop-loss. **BP3**: in-frame indel in a repeat without known function.

## 12. Points by hand (only if score.py cannot run)

Supporting ±1, Moderate ±2, Strong ±4, Very Strong ±8. P ≥10 · LP 6–9 · VUS 0–5 · LB −1 to −6 · B ≤−7. BA1 alone = Benign. One Supporting benign criterion alone stays VUS. PM1+PP3 ≤4. PP1+PP4 ≤5.

## Source list

- Richards 2015 GIM, PMID 25741868
- Tavtigian 2018 GIM, PMID 29300386; Tavtigian 2020 Hum Mutat, PMID 32720330
- Abou Tayoun 2018 Hum Mutat, PMID 30192042 (PVS1)
- Ghosh 2018 Hum Mutat, PMID 30311383 (BA1)
- Brnich 2019 Genome Med, PMID 31892348 (PS3/BS3)
- Pejaver 2022 AJHG, PMID 36413997 (PP3/BP4)
- Walker 2023 AJHG, PMID 37352859 (splicing)
- Biesecker 2024 AJHG, PMID 38103548 (PP1/BS4/PP4)
- Bergquist 2025 GIM, PMID 40084623 (AlphaMissense/ESM1b/VARITY)
- Jarvik 2016 AJHG, PMID 27236918 (co-segregation)
- ClinGen SVI PS2/PM6 v1.1; PM3 v1.0; PM2 v1.0; VCEP Review Committee gnomAD v4 communication v3 (June 2025)
- ACGS Best Practice Guidelines 2024 (UK)
