# Corpus sources

## Public regulatory library (`public/`)

Official documents, unmodified, downloaded 2026-10-27. Metadata for each is in
the matching `*.meta.yaml`.

| File | Issuer | Status | SHA-256 |
|---|---|---|---|
| `eu-gmp-annex-11.pdf` | European Commission | In force (since 30 June 2011) | `8ec11211ba33bf88…` |
| `eu-gmp-annex-22-draft.pdf` | European Commission | Consultation draft (2025) | `284729b4601b748b…` |
| `ich-q9r1.pdf` | ICH | Step 4, adopted 18 January 2023 | `eff3690df5a1eae6…` |
| `ich-q10.pdf` | ICH | Step 4, 4 June 2008 | `396b99197692a2fd…` |

Draft Annex 22 may change on finalisation: EMA reported in October 2026 that
consultation feedback largely supported allowing generative AI and LLMs in GMP
use. Every answer citing it must carry its `required_qualifier`.

### Added for PQP (downloaded 2026-11-20)

Import and QP certification of investigational medicinal products, sterile and
advanced-therapy manufacture, and US GMP. Every regulatory document now states
its `jurisdiction` (GB, NI, EU, US or international).

| File | Issuer | Applies in | Status | SHA-256 |
|---|---|---|---|---|
| `eu-gmp-annex-16.pdf` | European Commission | EU, GB | In force since 15 April 2016 | `0026915ece71734e…` |
| `eu-gmp-annex-13.pdf` | European Commission | GB | 2010 text, in force in GB; replaced in the EU and NI by Delegated Regulation (EU) 2017/1569 | `cd3da51600e096c1…` |
| `eu-gmp-annex-1.pdf` | European Commission | EU, GB | In force since 25 August 2023 (point 8.123 from 25 August 2024) | `add86ed65ac9dbf0…` |
| `eu-gmp-part-iv-atmp.pdf` | European Commission | EU, GB | Applies since 22 May 2018; confirm the current MHRA position | `6bec4df5643e2f28…` |
| `MHRA-IMP-IMPORT_v2025-02-12.md` | MHRA (gov.uk) | GB | Published 12 February 2025 | `673f5dbf7dca3df3…` |
| `MHRA-IMP-COUNTRIES_v2025-02-12.md` | MHRA (gov.uk) | GB | Published 12 February 2025 | `92f3844820b0aca1…` |
| `MHRA-IMP-AUTHORISATION_v2025-02-12.md` | MHRA (gov.uk) | GB | Published 12 February 2025 | `cd2c598c3b479f62…` |
| `MHRA-CT-GMP_v2026-04-28.md` | MHRA (gov.uk) | GB | Effective since the amended Clinical Trials Regulations took effect on 28 April 2026 | `d1985620cb0aec75…` |
| `US-CFR-211_v2026-11-18.md` | US FDA (eCFR) | US | eCFR text current as of 18 November 2026 | `7ea052f000dabc51…` |

The gov.uk pages and the eCFR part have no PDF, so they are converted to
Markdown with the wording unchanged (each file's `converted` field says how).
The three MHRA import pages predate the amended Clinical Trials Regulations;
check them for updates before the demo. Reuse: EU documents under Commission
Decision 2011/833/EU, gov.uk under the Open Government Licence v3.0, eCFR is a
US Government work. The MHRA Orange Guide is a paid publication and is not used.

Known gap: Annex 1 and Part IV are cited by chapter, not by paragraph, because
the PDF parser only finds their chapter headings. The EU GDP guidelines
(2013/C 343/01), which EUR-Lex does not serve to automated downloads, were added
by hand with the SOP knowledge packs below.

### Added for the SOP knowledge packs (downloaded 2026-11-27)

The texts the batch 1 SOP packs cite (document control, training, deviation,
CAPA, change control, data integrity), so that `app.sop.pack_check` verifies
every quote locally.

| File | Issuer | Applies in | Status | SHA-256 |
|---|---|---|---|---|
| `eu-gmp-chapter-1.pdf` | European Commission | EU, GB | In operation since 31 January 2013 | `11e87c3246abeaac…` |
| `eu-gmp-chapter-2.pdf` | European Commission | EU, GB | In operation since 16 February 2014 | `8e7395cbde5e1d08…` |
| `eu-gmp-chapter-4.pdf` | European Commission | EU, GB | In operation since 30 June 2011 | `2a5cc412db411d5b…` |
| `eu-gmp-chapter-5.pdf` | European Commission | EU, GB | In operation since 1 March 2015 | `c14625cc4e8b071f…` |
| `eu-gmp-chapter-8.pdf` | European Commission | EU, GB | In operation since 1 March 2015 | `cb18358083b2f42b…` |
| `eu-gmp-annex-15.pdf` | European Commission | EU, GB | In operation since 1 October 2015 | `1c3dbbbdf058fd2e…` |
| `eu-gdp-2013-c343-01.pdf` | European Commission | EU, GB | Published 23 November 2013 | `5f21209254b7de17…` |
| `ich-q7.pdf` | ICH | international | Step 4, 10 November 2000 | `f28aff02d31b7edf…` |
| `mhra-gxp-data-integrity-2018.pdf` | MHRA (gov.uk) | GB | Revision 1, March 2018 | `e05dda11a93324c4…` |

Added for batch 2 (2026-11-27): outsourcing, self-inspection, recalls and
regulatory reporting.

| File | Issuer | Applies in | Status | SHA-256 |
|---|---|---|---|---|
| `eu-gmp-chapter-7.pdf` | European Commission | EU, GB | In operation since 31 January 2013 | `5db9b63e58f6d70c…` |
| `eu-gmp-chapter-9.pdf` | European Commission | EU, GB | Unrevised; the chapter states no date | `5ab3990863e77eca…` |
| `US-CFR-7C_v2026-11-24.md` | US FDA (eCFR) | US | eCFR text current as of 24 November 2026 | `392e54c55534e08f…` |
| `US-CFR-314.81_v2026-11-24.md` | US FDA (eCFR) | US | eCFR text current as of 24 November 2026 | `f89e2116fd9cf8f4…` |
| `US-CFR-600.14_v2026-11-24.md` | US FDA (eCFR) | US | eCFR text current as of 24 November 2026 | `d13974b513715d6a…` |

Added for batch 3 (2026-11-30): release, import and clinical supply, falsified
medicines and safety features. The EU legislation comes from EUR-Lex, which does
not allow automated downloads, so these copies were saved by hand.

| File | Issuer | Applies in | Status | SHA-256 |
|---|---|---|---|---|
| `eu-reg-2017-1569.pdf` | European Commission | EU, NI | Delegated Regulation (EU) 2017/1569, Official Journal text; applies since 31 January 2022 | `763e81c7cd7aa873…` |
| `eu-gmp-imp-guidelines.pdf` | European Commission | EU, NI | C(2017) 8179 final, 8 December 2017; applies since 31 January 2022 | `57882e9538660fea…` |
| `eu-reg-2016-161.pdf` | European Commission | EU | Delegated Regulation (EU) 2016/161, consolidated text of 1 January 2022 | `4e078f575a92b526…` |
| `eu-dir-2001-83-consolidated.pdf` | European Union | EU | Directive 2001/83/EC, consolidated text of 1 January 2025 | `198f4bd0745b39ea…` |
| `ich-e6r3.pdf` | ICH | international | Step 4, 6 January 2025 | `e6ce19e36ce7d2e2…` |
| `US-CFR-312_v2026-11-25.md` | US FDA (eCFR) | US | Subparts A and D, eCFR text current as of 25 November 2026 | `433733972cac52a8…` |

Added for batch 4 (2026-11-30): computerised systems and electronic records.

| File | Issuer | Applies in | Status | SHA-256 |
|---|---|---|---|---|
| `US-CFR-11_v2026-11-25.md` | US FDA (eCFR) | US | eCFR text current as of 25 November 2026 | `4c326852f3853ed5…` |

Added for batch 5 (2026-11-30): laboratory, stability and samples; and FDA's data integrity guidance. The
Commission and FDA files were saved by hand (both sites refuse automated downloads).

| File | Issuer | Applies in | Status | SHA-256 |
|---|---|---|---|---|
| `eu-gmp-chapter-6.pdf` | European Commission | EU, GB | In operation since 1 October 2014 | `b2df47d34d1b72a0…` |
| `eu-gmp-annex-19-2026.pdf` | European Commission | EU | Revised, C(2026) 4135; applies since 24 September 2026 (GB position to be confirmed) | `f1f7a7110f28ff5e…` |
| `ich-q1.pdf` | ICH | international | Step 4, 17 November 2026; regional implementation pending | `1bed1e87ec5ee2f9…` |
| `ich-q2r2.pdf` | ICH | international | Step 4, 1 November 2023 | `d935618fd3c51d2f…` |
| `ich-q14.pdf` | ICH | international | Step 4, 1 November 2023 | `d2e15ab7244ab8e6…` |
| `fda-oos-2022.pdf` | US FDA | US | Revision 1, May 2022 | `610ddda142912b1d…` |
| `fda-di-qa-2018.pdf` | US FDA | US | December 2018 | `1b5074c592ed7503…` |

Consolidated texts are documentation tools; the Official Journal texts are
authentic. Great Britain still applies the 2010 Annex 13 to investigational
medicinal products, and the safety features of Regulation 2016/161 do not apply
in Great Britain and were disapplied in Northern Ireland from 1 January 2025
(to be confirmed before relying on it).

The eCFR parts are converted from the eCFR XML to Markdown with the wording
unchanged, one section per § number (each file's `converted` field says so).

Reuse as above: EU documents under Commission Decision 2011/833/EU, the MHRA
guidance under the Open Government Licence v3.0, ICH guidelines with ICH's
copyright acknowledged. The GDP guidelines are printed in two columns, which
the text extractor interleaves: quotes from them need column-aware extraction.

Not kept here: PIC/S PI 041-1 (data integrity) allows reproduction for internal
use only, and the WHO data integrity guideline (TRS 1033, Annex 4) is published
for non-commercial reuse. Packs cite them as checked against the official text.

## PQP Group (`pqp/`)

| Folder | Content | `confidence` | What the checks require |
|---|---|---|---|
| `company/` | Facts from pqpgroup.com (PQP-CO-001 to 003) | `verified` | `source_url` |
| `company/` | Legal entities and MIA(IMP) licence (PQP-CO-004), from the internal handover note | `unconfirmed` | `required_qualifier`, shown in every answer |
| `practice/` | How comparable consultancies sell and deliver work (PQP-IP-001 to 004) | `industry_practice` | `required_qualifier`, shown in every answer |
| `reference/` | Glossary written from public knowledge (PQP-GL-001) | `authored` | normal review |
| `shared/` | PQP's quality system: AI-use policy and SOPs | `synthetic` until replaced by PQP's own (`internal_approved`) | synthetic-data banner |
| `halcyra/`, `ferrowmoor/` | Client engagements | `synthetic` | synthetic-data banner |

Bluefield Therapeutics, Ashford Biomanufacturing and Kingsley Pharma Services,
their products, batches and people are fictional. Pricing figures from the
handover note are deliberately not loaded: pricing questions should be routed to
the Commercial Director.

## NorthBridge CDMO (`northbridge/`)

Entirely synthetic. NorthBridge CDMO, Aldermoor Biologics, Corvane Therapeutics,
their products, batches, equipment and people are fictional and exist only to
demonstrate governed retrieval.
