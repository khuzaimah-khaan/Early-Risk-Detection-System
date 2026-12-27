# Security, limitations and remaining work

## Do first
1. **Revoke the Gemini key** that was in `Backend/llm_prototype/.env` of the shared ZIP and create a new one.
2. Run the setup guide on a Windows machine.
3. Run a live extraction with the new key (setup guide, section 5) and record what Gemini gets right and wrong.

## Security audit
| Item | Finding |
|---|---|
| Exposed Gemini key | In the uploaded ZIP. Not found in git history. Not in the delivered package |
| Hard-coded database passwords | None found |
| Committed `.env` | None in git history |
| Unsafe uploads, path traversal, size limit | Fixed (tests) |
| SQL injection | Queries go through SQLAlchemy; no string-built SQL from user input |
| Error detail, CORS | Fixed (tests) |
| Logs | Model errors log the error type only; no keys or document text are logged by the new code |
| Authentication | **Missing.** Anyone who can reach the API can read and delete. Keep it on localhost |
| Privacy | Analyse sends document text to Google. Do not upload confidential client documents without permission |
| `npm run dev` | Listens on all network interfaces (`--host 0.0.0.0` in `package.json`) |

## Before the thesis makes any claim
- [ ] Two independent annotators label the pilot (`evaluation/README.md`); report agreement.
- [ ] Replace hand-written statements with real Gemini extraction and measure extraction precision and recall.
- [ ] Calibrate the score bands: in the harness check, engine severity matched the draft labels exactly in only about 1 case in 5.
- [ ] Have someone qualified review the SEI mappings and set `reviewed` to true, or keep them labelled unverified.
- [ ] Justify or change the R09-R12 thresholds, and write mitigations with sources.
- [ ] Have the team approve the score bands (`bands_approved` is false).
- [ ] Remove the SVM 93.67% figure unless someone can produce the code that gave it.

## Engineering work not done
- Login and roles.
- Jira REST (read-only) connection; only CSV export is supported.
- OCR for scanned PDFs.
- A job queue for long extractions.
- Frontend unit tests; accessibility review.
- A migration tool such as Alembic.

## Related work (acknowledge; do not claim to be first)
- M. H. Mahmud et al., "Software Risk Prediction: Systematic Literature Review on Machine Learning Techniques", *Applied Sciences* 12(22):11694, 2022. A review, not a model. <https://doi.org/10.3390/app122211694>
- A. Filippetto, R. Lima, J. Barbosa, "A risk prediction model for software project management based on similarity analysis of context histories" (Átropos), *Information and Software Technology* 131:106497, 2021. <https://doi.org/10.1016/j.infsof.2020.106497>
- F. Paetzold et al., "From weak signals to risk indicators: An LLM-based information extraction architecture for IT project risk management", *Electronic Markets* 36, 2026. **Closest to the document half of this project.** <https://doi.org/10.1007/s12525-026-00928-6>
- Products: [Copilot risk assessment in Dynamics 365 Project Operations](https://learn.microsoft.com/dynamics365/project-operations/project-management/copilot-features); [Premortem: Risk Assessment for Jira](https://marketplace.atlassian.com/apps/3455340266/premortem-risk-assessment-for-jira). No listing named "Jira RiskPilot" turned up in one search: check the name before citing it.

Read each source before citing it. These entries come from search listings and abstracts, not full texts.

## Wording
Say "risk identification and assessment", not "failure prediction". The research question stays open:
*does combining evidence-validated indicators from documents with structured metrics improve risk
identification and assessment compared with either source alone?*
