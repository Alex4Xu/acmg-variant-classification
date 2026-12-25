# ACMG Variant Classification Skill · ACMG 变异分级技能

An agent skill for germline SNV / small-indel classification with ACMG/AMP 2015 and ClinGen rules. The script collects the evidence, the model reads it, and a second script does the scoring.

给智能体用的胚系变异分级技能：**脚本取证据，模型读证据，程序算等级**。适用于支持 `SKILL.md` 的智能体。

> **Research use only · 仅供研究。** In our blind test about 57% of suggested classes matched the expert panel exactly. Do not use it for clinical sign-out. 盲测中建议等级与专家组完全一致的约 57%，不能用于临床签发。
> Never enter patient identifiers. 不要输入患者身份信息。

Version 1.0.0-beta.1 · MIT

## What it does · 功能

- Queries ClinVar, gnomAD v4, ClinGen specifications (CSpec), Ensembl VEP, Europe PMC / PubMed / PMC. No API key needed.
- Reads open-access full text and returns the exact paragraph or **case-table row** that names the variant.
- Uses the ClinGen gene-specific rules when they exist.
- Checks that every quote is really in the evidence packet; computes points and the 2015 Table 5 class.
- Says which patient or family data would change the class. Keeps "query failed" separate from "not found".
- 自动查库、读开放全文、优先用 ClinGen 专病规则、核对引文、提示补哪项证据会改变等级。

Not covered · 不适用：CNV, somatic, mitochondrial variants, clinical sign-out.

## Install · 安装

Needs Python 3.8+ (standard library only) and internet access. 只需 Python 3.8+ 和联网，无需安装其他库。

Download the ZIP (Code → Download ZIP) or clone, and put the folder in your agent's skills directory, named `acmg-variant-classification`, with `SKILL.md` directly inside.

```bash
git clone https://github.com/Alex4Xu/acmg-variant-classification.git
```

Tested in Hermes Agent with DeepSeek-Flash. Other agents that read `SKILL.md` should work but have not been tested. 已在 Hermes + DeepSeek-Flash 中实测；其他智能体尚未测试。

## Use · 使用

Ask in plain language · 直接用自然语言提问：

> 帮我评一下这个变异的致病性：NM_000546.6(TP53):c.524G>A，Li-Fraumeni 综合征，常染色体显性

Or run the scripts yourself · 也可直接运行脚本：

```bash
python3 scripts/fetch_evidence.py "NM_000546.6:c.524G>A" --disease "Li-Fraumeni syndrome" --inheritance AD -o packet.json
python3 scripts/score.py evidence.json --packet packet.json
python3 scripts/score.py --codes "PVS1,PM2_Supporting,PM3"
python3 -m unittest discover -s tests
```

Behind a proxy set `HTTPS_PROXY`. 需要代理时设置 `HTTPS_PROXY`。

## Evaluation · 评估

60 expert-panel variants, 12 per class, answers sealed until all outputs were stored. DeepSeek-Flash, thinking on:

| | Exact five-class match · 五级一致 | P/LP ↔ B/LB reversed · 判反 |
|---|---:|---:|
| Model alone · 裸模型 | 16/60 (27%) | 6 |
| Evidence packet, no skill · 只给证据包 | 35/60 (58%) | 0 |
| This skill · 本技能 | 34/60 (57%) | 0 |

**The gain comes from evidence retrieval. The written instructions did not raise accuracy further**; they add traceability. With thinking turned off, and with a local Qwen4 35B, results with the instructions were lower than with the packet alone (Qwen 26 vs 34 of 60), so **turn thinking on**. 提升来自自动取证，规则说明没有进一步提高准确率，作用在于可追溯；关闭思考或用本地千问时反而更低，**建议开启思考**。

Details, other models and limitations: [docs/EVALUATION.md](docs/EVALUATION.md).

## Known limits · 已知不足

- Public sources rarely contain phenotype, segregation or phase data, so P is often under-called as LP, and LP as VUS. 常因缺患者资料而低判。
- Supplementary files and paywalled papers are not read. Unread papers are listed.
- Some specifications need data we do not fetch (for example TP53 functional datasets, aGVGD).

## Data sources and licences · 数据来源

No database content is bundled. ClinGen and gnomAD: CC0, please cite. dbNSFP (REVEL, BayesDel via MyVariant.info), SpliceAI and other predictors carry their own terms, several for **non-commercial use only**; commercial users must check them. Follow NCBI, Ensembl and Europe PMC usage policies.
