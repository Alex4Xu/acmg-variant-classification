# Evaluation · 评估报告 (2026-12-25)

中文摘要：60 例专家组变异盲测。裸模型五级一致 27%，加自动证据包后 58%，再加技能说明 57%。提升来自取证。关闭思考的模型和本地千问使用技能说明后反而更低。漏掉的主要是表型、家系、反式等患者资料。不能用于临床签发。

## 1. Blind test

- 60 variants from the ClinGen Evidence Repository, 12 per class, 43 genes, at most 2 per gene, random seed fixed. Half were approved on or after 2026-07-01. Development used 15 other variants.
- Hidden from the models: the target's ClinVar label, full-text passages listing ACMG codes, and the expert codes and class. The protocol was written before unblinding.
- One prompt per variant on a stored evidence packet. Invalid output and the one variant that could not be resolved count as errors.

Exact five-class matches out of 60:

| Model | Model alone | Packet, no skill | Old skill v0.3.6 + packet | This skill |
|---|---:|---:|---:|---:|
| DeepSeek-Flash, thinking on (primary) | 16 | 35 | 32 | 34 |
| DeepSeek-Flash, thinking off | 18 | 39 | 29 | 33 |
| DeepSeek-V4-Pro, thinking on | – | 33 | – | 33 |
| GPT-6.3 Astra, medium | – | 38 | – | 33 |
| Qwen4 35B-A3B local, thinking off | – | 34 | – | 26 |

- Packet vs model alone (Flash, thinking on): 21 gained, 2 lost, exact McNemar p < 0.001.
- Skill vs packet: no significant difference for any model (Flash p = 1.0, Flash thinking off p = 0.26, Astra p = 0.13, Qwen 9 gained / 17 lost, p = 0.169). The direction is worse for Astra, Qwen and Flash without thinking.
- 95% CI for 34/60: 44–68%. A repeat run of Flash gave 35/60 for both arms.
- P/LP versus B/LB reversals: 6 for Flash alone, 0 in every arm that had the packet.
- False P/LP with the skill (Flash, thinking on): 3 of 36 variants the experts did not call P/LP; counting only evidence marked "clear": 1.
- Quotes found in the packet: Flash 144/145, Astra 115/116, Pro 126/132, Flash thinking off 190/197, Qwen 158/177.

What was missed most: PP4, PM3, BS2, PP1, PS4. These need patient, family or laboratory data. Typical error: expert P with PP4, suggested LP at 9 points.

## 2. Score arithmetic

Expert-applied codes from 13,438 ClinGen records were passed to `score.py`: 96.1% gave the expert class (2015 Table 5 alone: 95.2%). This tests arithmetic only. The rule "one Supporting benign criterion stays VUS" was chosen after looking at these same data, so the figure is not independent validation. Script: `evals/replay_erepo.py`.

## 3. Variant identity

120 further variants (60 SNV, 60 indel): the GRCh38 allele matched ClinGen's genomic HGVS in 120/120.

## 4. Agent sessions

Real sessions in Hermes Agent with DeepSeek-Flash and plain Chinese questions. The agent found the skill and ran both scripts in every in-scope full classification. Three unseen variants: 2 matched the expert class, 1 was LP instead of P. A carrier-screening case and a protein-name-only case were completed. The first runs exposed two faults, a wrong carrier-risk formula and a class given for a CNV; both were corrected and passed on retest.

## 5. Changes made after unblinding

Indels are now left-aligned before the gnomAD query, and repeat-style names are resolved. Four test variants were affected. On rerun the KRAS repeat deletion was called Benign correctly by all four models tested; the other three changed little. The table above is **not** updated. This test set is now development data.

## 6. Limits

- Small sample; not consecutive cases; expert panels are the reference, and the packet includes their published rules.
- Models may remember public classifications. Abstracts can state an author's conclusion.
- No comparison with human curators, and no measurement of time saved.
- Not evaluated on clinical samples.
