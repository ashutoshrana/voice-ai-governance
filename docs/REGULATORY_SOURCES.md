# Regulatory source register

Reviewed 2026-12-03. These are implementation references, not legal advice or a
claim of comprehensive compliance. The code is MIT-licensed; linking a source
does not relicense its text or imply endorsement. Summaries here are project
interpretations, not copied regulatory text. Review laws, scope, exceptions and
implementation dates for each deployment.

| Area | Primary source | Implementation boundary |
|---|---|---|
| BAA | [HHS Business Associates guidance](https://www.hhs.gov/hipaa/for-professionals/privacy/guidance/business-associates/index.html) | Caller-attested agreement verification only; no contract validation. Not all disclosures require a BAA. |
| HIPAA restrictions / confidential communications | [HHS audit protocol, §164.522](https://www.hhs.gov/hipaa/for-professionals/compliance-enforcement/audit/protocol/index.html) | Legacy recording rule is a configurable safeguard, not this section's legal requirement. |
| ADMT requests | [CPPA adopted 2025 regulations](https://www.cppa.ca.gov/regulations/ccpa_updates), 11 CCR §7221; [CPPA implementation announcement](https://www.cppa.ca.gov/announcements/2025/20250923.html) | Request detection/routing, not applicability assessment or automatic external enforcement. CPPA identifies January 1, 2027 as the compliance start for significant-decision ADMT requirements. |
| Sensitive PI limits | [CPPA laws and regulations](https://cppa.ca.gov/regulations/), Civil Code §1798.121 | Distinct from ADMT; the legacy `CPRA-121` ID must not be treated as a valid statutory citation. This module does not implement this separate right. |
| FCC one-to-one rule | [FCC final rule, 2025-16641](https://www.federalregister.gov/d/2025-16641) | The challenged revised consent paragraph was vacated and removed. Per-campaign consent is a configurable safeguard, not enforcement of the vacated rule. Other consent requirements remain and need review. |
| EU human oversight | [European Commission Article 14](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-14) | Availability attestation is one signal, not full human oversight. Determine high-risk status separately using Article 6 / Annex III. |
| EU disclosure | [European Commission Article 50](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50) | Caller-attested disclosure; applicability/exceptions are not inferred. |
| EU timelines | [Commission, AI Omnibus enters into force (27 July 2026)](https://digital-strategy.ec.europa.eu/en/news/ai-omnibus-enters-force); [Regulation (EU) 2026/1744](https://eur-lex.europa.eu/eli/reg/2026/1744/oj/eng) | Annex III high-risk rules apply from 2 December 2027. Annex I product rules apply from 2 August 2028. Article 50 applies from 2 August 2026. Article 50(2) marking for systems placed on the market before that date is due by 2 December 2026. |
| FCC 26-67 revocation | [91 FR 67214 (26 October 2026)](https://www.federalregister.gov/documents/2026/10/26/2026-21821/enhancing-the-ability-of-consumers-to-control-the-robocalls) | Effective 25 November 2026. Keyword, category, exclusive-method, one-way, and ten-business-day checks. The Order's further notice is not encoded. A secondary summary reports reply comments due 28 December 2026; that date is not in the Federal Register synopsis read for this change. |
| Twilio A2P URLs | [Twilio changelog](https://www.twilio.com/en-us/changelog/a2p-10dlc-campaign-registration-will-require-privacy-policy-and-) | Privacy-policy and terms URLs for campaigns submitted after 30 June 2026. Public accessibility is not fetched. |
| Colorado ADMT | [SB26-189 session law](https://leg.colorado.gov/bills/sb26-189) | Consequential decisions on or after 1 January 2027. Notice, 30-day adverse explanation, human review on request, and three-year deployer retention are attestations. |
| Colorado conversational AI | [HB26-1263](https://leg.colorado.gov/bills/hb26-1263) | Disclosure cadence on and after 1 January 2027. Minor-safety, self-harm protocols, age estimation, and the annual report are not scored. |
| Colorado rules | [Colorado Attorney General AI page](https://coag.gov/ai/), reviewed 3 December 2026 | Rules were adopted 19 November 2026 and were not yet final. Rule text is not encoded. |

Tests in `tests/test_compliance.py` cover missing and malformed evidence,
configuration opt-outs and advisory/strict modes. `tests/test_ccpa.py` covers
specific ADMT phrase precedence and the corrected citation. These tests prove
library behavior with synthetic inputs, not legal sufficiency or native deployment
qualification. The register covers corrections in this change, not every existing
TCPA, FERPA, HIPAA or CCPA mapping in the project.
