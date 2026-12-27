# Calling rules: where to look

Not legal advice, and it dates quickly. Use it to know what to ask and which source to open. Report
gaps as questions for the owner's counsel, cite the current source, and never write "compliant".
Checked 2026-12-27.

**Ask first:** which countries do callers sit in? Inbound or outbound? Sales, service, collections,
health, research? Who gave consent, how, and where is the proof?

| Place | Points to verify | Source |
|---|---|---|
| US | AI voices count as "artificial" under the TCPA (FCC, Feb 2024), so consent rules for artificial-voice calls apply. The one-to-one consent rule was vacated in January 2025. Rules on revoking consent have changed several times: check the current one. States add their own (recording consent, AI disclosure, calling hours). | [FCC ruling](https://www.fcc.gov/document/fcc-makes-ai-generated-voices-robocalls-illegal) · [Vacatur](https://www.mofo.com/resources/insights/250130-eleventh-circuit-vacates-fcc-s-tcpa-one-to-one-consent-rule) · [Revocation](https://www.manatt.com/insights/newsletters/client-alert/fcc-replaces-revoke-all-rule-and-permits-callers-to-designate-an-exclusive-revocation-method) |
| India | TRAI's Third Amendment (18 Sept 2026) defines calls started by software, including autodialled and artificial-voice calls, as A2P: the sender must pre-declare them and their caller ids to the telecom provider, or they are treated as spam. 140 series for promotional calls, 1600/1601 for service and transactional. Consent by enquiry lasts 7 days and must be verifiable. Check commencement dates in the regulation. | [TRAI release 119/2026](https://www.trai.gov.in/sites/default/files/2026-09/PR_No119of2026.pdf) · [Regulation](https://www.trai.gov.in/sites/default/files/2026-09/Regulation_18092026.pdf) |
| EU | AI Act Article 50: people must be told they are interacting with an AI system unless it is obvious; reported in application since 2 Aug 2026. GDPR for recordings and transcripts; ePrivacy and national rules for automated marketing calls. | [Analysis](https://www.goodwinlaw.com/en/insights/publications/2026/08/alerts-technology-dpc-eu-ai-act-transparency-obligations-now-in-force) |
| Elsewhere | Nothing bundled. Search the telecom regulator, the data protection authority and any AI disclosure rule, and cite what you find. | |

## In every country, check that the agent
- says who is calling and why early, and tells the truth when asked if it's a bot
- can take "don't call me again" at any point, in any wording, and that it reaches the dialler
- calls only in permitted hours in the *callee's* time zone, checked when dialling
- discloses recording where needed, and has an answer for "I don't want to be recorded"
- treats card numbers, health details, ids and children's data under the rules for that sector (PCI DSS, HIPAA, local equivalents)
- never collects a card number or OTP by voice into transcripts and logs
- clones a real person's voice only with their documented permission
