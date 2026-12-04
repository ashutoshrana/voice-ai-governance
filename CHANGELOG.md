# Changelog

All notable changes to this project are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

- Require Python 3.11 or newer. Python 3.9 (end of life 31 October 2025) and Python 3.10 (end of life 1 October 2026) are no longer supported. The published version number is unchanged in this branch.
- Honor FCC 26-67 reply-text revocation, effective 25 November 2026: the seven standardized words (including REVOKE and OPT OUT) plus the existing STOPALL keyword; marketing revocation across marketing messages; informational revocation scoped to the named category; exclusive revocation methods; one-way texts that state replies are unavailable and give an alternative; and a ten-business-day honoring deadline. Exact keyword matching does not classify other sentences.
- Require http(s) privacy-policy and terms URLs on A2P 10DLC campaigns submitted after 30 June 2026. Set `campaign_submitted_on` on or before that date to keep a campaign outside the check.
- Add caller-attested Colorado SB26-189 ADMT checks for consequential decisions on or after 1 January 2027, and HB26-1263 conversational-AI disclosure cadence from the same date. Adopted Attorney General rules were not final on 3 December 2026 and are not encoded. Minor-safety operations are not scored.
- Add optional EU AI Act Article 50(2) marking and Article 50(4) audible synthetic-voice attestations. Article 14 text now states that Annex III high-risk obligations apply from 2 December 2027.
- Restore the `pipecat` extra for pipecat-ai 1.17.0 through the next major, with Pillow 13.x. The helper reads Pipecat 1.x frame and turn text and does not import Pipecat.
- Qualify LiveKit Agents 1.9.1 in the packet-boundary job. The extra remains `<2`.
- Pin `actions/checkout` to v7.0.1. `pull_request_target` workflows in this repo do not check out code.

## [0.6.0] — 2026-11-13

- Centralize the canonical UUIDv4 correlation safeguard in the shared sync/async handoff builder so all consuming adapters benefit. Remove the redundant LiveKit repair. Preserve redaction of identical content in other fields; fail closed for altered noncanonical IDs. Validate in-memory and real Redis paths without mutating stored state.

- Preserve trusted registered canonical UUIDv4 correlation IDs when PII regexes falsely match their digits; reject redaction-altered noncanonical identifiers rather than publishing an ambiguous handoff.

- Harden LiveKit dispatch metadata: require literal boolean consent and a nonempty string session ID; reject malformed metadata without accepting truthy strings/numbers. Consent errors describe the configured safeguard rather than a blanket legal rule.
- Enforce LiveKit's 15 KiB reliable user-payload limit on exact JSON UTF-8 bytes. The confidence hook preflights prospective fields before state mutation, publishes that same packet and rechecks state/authorization. No truncation; invalid scores fail without effects.
- Add real installed-SDK packet-boundary qualification (Agents 1.8.7 / RTC 1.1.20 and Agents 1.8.11 / RTC 1.2.0), independent of core-test SDK stubs, and a complete state/dispatch guide. This does not claim live-room/SIP validation.

- LiveKit publication now rejects missing/failing HIPAA policy decisions with `RuntimeError`, without publishing or disconnecting. The confidence hook prechecks before escalation state updates. Migration: supply trusted BAA evidence to the default policy; see `docs/POLICY_SEMANTICS.md`.

- Fix the previously unused BAA requirement: enabled policies now require literal `baa_verified=True`; missing or non-boolean evidence produces a critical failure. Applications must supply a verified attestation or explicitly disable the requirement after assessing applicability.
- Fail closed on missing/non-boolean human-override evidence in configured high-risk EU policies. Honor the PHI-scrubbing option. Add keyword-only `block_on_violation` to HIPAA/EU policies; default advisory behavior for noncritical violations remains compatible.
- Preserve legacy rule IDs while correcting recording-consent and ADMT references. Prefer specific ADMT phrases over generic opt-out matching. Document source dates, policy limits and adapter migration in `docs/POLICY_SEMANTICS.md` and `docs/REGULATORY_SOURCES.md`.
- Correct vacated FCC one-to-one attribution and absolute SMS privacy claims. Synchronize citation metadata with release metadata.

- Correct AI-interaction disclosure references to EU AI Act Article 50(1) in documentation and violation text. Preserve the historical `EUAIA-13.1-01` rule identifier for compatibility; policy decisions are unchanged. Historical release descriptions below are retained.
- Distinguish download activity from independently verified adoption and clarify the scope of configurable compliance checks.

## [0.5.1] — 2026-11-02

- Raise Redis, LiveKit/OpenTelemetry and boto3/urllib3 installer floors after minimum/current graph qualification. Remove the unqualified legacy Pipecat installer from metadata and `all`; retain its caller-wired helper API. No telephony behavior changes.
- Prepare the supported-runtime/release-verification hardening patch; no voice, redaction, consent or telephony behavior changes.
- Recommend a maintained Python 3.11+ production runtime; retain legacy Python 3.9 core compatibility and Python 3.10+ development tooling.

## [0.5.0] — Unreleased

- Development/test tooling now requires Python 3.10+ and patched `pytest>=9.0.3`; the dependency-free base runtime still supports Python 3.9. CI checks Python 3.9 through an isolated installed-wheel smoke and compile check without development dependencies.

- Fail closed when handoff payload redaction is requested without a configured scrubber in both sync and async managers.
- Migration: configure `PIIScrubber` or explicitly pass `scrub_pii=False` when raw payloads are intended. Missing sessions continue to return `None`.

## [0.4.0] — Unreleased

- Require an explicit present recipient for LiveKit handoff-context publication.
- Propagate publication errors and cancellation; publication does not disconnect the caller or claim a connected transfer.
- Keep native call orchestration and recipient authorization with the application; see the README migration note.
- Prepare OIDC publishing and artifact attestations; account configuration and release verification remain required.

## [0.3.1] — 2026-09-19

- Preserve sensitive-field classification when custom patterns redact field names.
- Return isolated in-memory conversation snapshots and redact nested dictionary keys; reject redaction collisions instead of silently losing entries.

## [0.3.0] — 2026-09-11

- Complete handoff-field redaction, including nested sequences and name entities; WATCH/MULTI updates with bounded retries and completed-session protection. Released as 0.3.0.

## [0.2.0] — 2026-04-27

### Added — EU AI Act and A2P 10DLC enforcement

**EU AI Act compliance**
- `EUAIActVoicePolicy` — Article 13 AI disclosure enforcement at session open;
  Article 14 warm-transfer-to-human override capability
- Automatic AI system identification message at start of every voice session

**A2P 10DLC SMS compliance**
- `A2PDLCValidator` — validates campaign registration before sending
  AI-generated content via SMS
- AI-generated content disclosure injection per FCC requirements
- Omnichannel consent bridging: voice consent valid for SMS follow-ups
  within 72-hour window

**Post-call summaries**
- Post-call SMS summary with PHI automatically stripped (HIPAA Minimum
  Necessary Rule 45 CFR § 164.502)

**Tests**
- 79 tests total (up from 40 in v0.1.0)

---

## [0.1.0] — 2026-04-25

### Added — Initial release

**Core compliance engine**
- `VoiceCompliancePolicy` — composable policy stack for voice sessions
- TCPA consent lifecycle: opt-in capture, opt-out interception, quiet hours
  enforcement (47 U.S.C. § 227; 47 CFR § 64.1200)
- HIPAA PHI scrubber — 18 Safe Harbor identifiers + regex patterns
  (45 CFR § 164.514(b))
- FERPA PII scrubber — education record identifiers
  (34 CFR § 99.3)
- Confidence-gated escalation — ASR confidence threshold triggers
  warm transfer to human agent

**Warm transfer state**
- `WarmTransferStateManager` — Redis-backed session state preservation
  across agent-to-human handoff
- Progressive profiling payload: structured context packet delivered
  to receiving human agent
- Race-condition prevention via Redis atomic operations

**Platform adapters**
- Pipecat pipeline integration
- Twilio ConversationRelay integration

**Tests**
- 40 tests across core compliance, TCPA, HIPAA/FERPA scrubbing,
  warm transfer, and platform adapters

---

## Remaining roadmap

### Planned
- CCPA opt-out enforcement (California Consumer Privacy Act)
- Twilio Programmable Messaging bulk compliance
