# Testing report

Run on Linux, Python 3.13, PostgreSQL 16, Node with Vite 6, on 16 December 2026. **Not run on Windows.**

## Summary

| Suite | Result |
|---|---|
| Risk engine (72 original + new) | 97 passed, 0 failed, 0 skipped |
| Backend API and import, real PostgreSQL | 76 passed, 0 failed, 0 skipped |
| Frontend type check and production build (`npm run build`) | PASS |
| Browser end-to-end, 14 steps | 14 passed, 0 failed |
| Original prototype validation scripts (5) | 5 passed (2 crashed before the fix) |
| Frontend unit tests | NOT RUN: the project has none |
| Live Gemini extraction | BLOCKED: the build workspace cannot reach Google |

In a clean environment without scikit-learn, one engine test is skipped (96 passed, 1 skipped).

**What the model tests prove:** the Gemini network call is replaced by a replay. Prompt building, JSON parsing, schema checks and evidence validation are the real code. They do not show how well Gemini extracts.

## Commands

```
cd Risk_Engine   && python -m pytest -q
cd Backend_V2    && set TEST_DATABASE_URL=postgresql://USER:PASSWORD@localhost:5432/early_risk_test
                    python -m pytest -q tests
cd Frontend      && npm run build
# browser check: fresh empty database, then in two terminals
python Backend_V2/tests/e2e_server.py
npm run preview -- --port 5173        (from Frontend)
pip install playwright && playwright install chromium
python Backend_V2/tests/browser_e2e.py SOME_EMPTY_FOLDER
```

## Key scenarios

| ID | Description | Expected | Actual | Status |
|---|---|---|---|---|
| T-01 | Valid PDF evidence (`test_extraction_validates_and_locates_evidence`, 1 case) | Excerpts accepted with the right page | 4 accepted; page located | PASS |
| T-02 | Fabricated or unsupported evidence (`test_unsupported_evidence_is_rejected_and_never_assessed`, 6 cases) | Rejected with reason; never scored | Fabricated excerpt, bad page, wrong page, wrong document, short quote, wrong number all rejected | PASS |
| T-03 | DOCX paragraphs, merged and nested tables (`test_docx_paragraphs_tables_merged_and_nested`, 1 case) | Text and location kept | Kept; merged cells not repeated | PASS |
| T-04 | DOCX table evidence (`test_docx_table_evidence_is_accepted`, 1 case) | Located at table and row | Table 1, row 1 | PASS |
| T-05 | XLSX references (`test_xlsx_keeps_sheet_row_and_cell_references`, 1 case) | Sheet, row and cells recorded | Recorded | PASS |
| T-06 | Empty document (`test_empty_pdf_is_marked_no_text`, 1 case) | Marked, not analysed | NO_TEXT with OCR hint | PASS |
| T-07 | Document with no risk (`test_document_with_no_risks_gives_no_findings`, 1 case) | No findings | None | PASS |
| T-08 | Ambiguous, negated, hypothetical (`test_ambiguous_negated_and_hypothetical_statements`, 3 cases) | Flagged or ignored | As expected | PASS |
| T-09 | Contradictory statements (`test_contradictory_statements_are_flagged`, 1 case) | Flagged, not scored | As expected | PASS |
| T-10 | Invalid JSON and API errors (`test_model_failures_do_not_invent_results_or_leak_details`, 5 cases) | No invented result, no detail leaked | 502; run FAILED | PASS |
| T-11 | Schema-invalid model items (`test_schema_invalid_items_are_discarded`, 1 case) | Discarded | Discarded | PASS |
| T-12 | Unsupported, broken or large files (`test_bad_files_are_rejected`, 5 cases) | 400 or 413, nothing stored | As expected | PASS |
| T-13 | Path traversal (`test_path_traversal_name_stays_inside_upload_folder`, 1 case) | File stays inside upload folder | Stayed inside | PASS |
| T-14 | Invalid project payloads and ids (`test_invalid_project_payload`, 5 cases) | 422 with readable text | As expected | PASS |
| T-15 | CORS (`test_cors_allows_the_frontend_origin`, 1 case) | Only configured origins | As expected | PASS |
| T-16 | Invalid metrics (`test_invalid_metrics`, 5 cases) | 422 | As expected | PASS |
| T-17 | Missing values stay missing (`test_manual_metrics_keep_missing_values_missing`, 1 case) | Not turned into zero | Not zero | PASS |
| T-18 | Jira CSV import (`test_jira_csv`, 1 case) | Counts match hand calculation | Match | PASS |
| T-19 | Microsoft Project XML import (`test_microsoft_project_xml`, 1 case) | Counts match hand calculation | Match | PASS |
| T-20 | Unsafe or unreadable import (`test_unreadable_or_unsafe_imports`, 7 cases) | Refused | Refused, including XML entities | PASS |
| T-21 | Backend calls the engine (`test_backend_calls_the_risk_engine`, 1 case) | Engine receives shared input | Confirmed | PASS |
| T-22 | Engine failure (`test_engine_crash_marks_run_failed`, 1 case) | Run FAILED, safe message | As expected | PASS |
| T-23 | History and reviews preserved (`test_new_runs_do_not_overwrite_history_and_reviews_are_kept`, 1 case) | Old run and decisions remain | Remain | PASS |
| T-24 | Reviewer scoring (`test_reviewer_can_rate_an_unscored_risk`, 1 case) | Score recorded with history | 12, High | PASS |
| T-25 | API end to end, both sources (`test_end_to_end_document_and_metrics_to_reviewed_report`, 1 case) | Combined finding reaches report | Combined, score 20, in report | PASS |

## Browser end-to-end

| ID | Description | Status |
|---|---|---|
| E2E-01 | Create a project with a phase | PASS |
| E2E-02 | Preview and import a Jira CSV | PASS |
| E2E-03 | Upload a PDF | PASS |
| E2E-04 | Extract statements and validate excerpts (replayed model) | PASS |
| E2E-05 | Run an assessment and see its status | PASS |
| E2E-06 | Risk register shows combined findings | PASS |
| E2E-07 | Risk detail shows metrics, evidence page and SEI warning | PASS |
| E2E-08 | Confirm a risk; decision survives reload | PASS |
| E2E-09 | Reviewer rates an unscored risk | PASS |
| E2E-10 | Report shows stored results and decisions | PASS |
| E2E-11 | Overview statistics come from the API | PASS |
| E2E-12 | Recommendations and settings pages render | PASS |
| E2E-13 | A broken file is refused with a message | PASS |
| E2E-14 | Phone width does not overflow | PASS |

The browser console showed blocked Google Fonts requests (no internet for that host) and one expected 400 from the broken-file step.

## Failures found and fixed

| Found by | Problem | Fix |
|---|---|---|
| Baseline run | Upload name `../x.docx` wrote outside the upload folder | Names sanitised, stored under a generated name |
| Baseline run | Text inside DOCX tables was lost | Tables and nested tables parsed |
| Baseline run | Deleting a project with documents returned 500 | Cascade delete; 409 when risk records exist |
| Baseline run | Browser preflight returned 405 | CORS configured |
| Baseline run | `postgresql://` URL failed with the pinned SQLAlchemy | URL converted to the psycopg2 driver |
| Prototype tests | Evidence validator returned nothing (2 scripts crashed) | Missing `return` added |
| New import tests | Excel percentages read wrongly (100 % counted as 1 %) | Cell number format is read |
| New import tests | One expected value in a test was miscalculated | Test corrected (the code was right) |
| Screenshot review | Risk text said many changes were approved when one was pending | Separate wording for the added triggers |

## Not tested

- Live Gemini calls, quotas, timeouts and extraction accuracy.
- Windows installation and execution.
- Exports from a real Jira site or a real Microsoft Project installation (hand-made samples only).
- Scanned PDFs (no OCR), very large documents, several users at once, performance.
- Accessibility beyond one phone-width layout check.

## All automated tests

<details><summary>engine: 97 passed, 0 failed, 0 skipped</summary>

| Test | Status |
|---|---|
| `test_engine_and_dataset::test_end_to_end_contract_and_json_serialisable` | PASS |
| `test_engine_and_dataset::test_empty_and_garbage_input_do_not_crash` | PASS |
| `test_engine_and_dataset::test_similarity_included_and_degrades_gracefully` | PASS |
| `test_engine_and_dataset::test_reviewer_input_and_approved_bands_flow_through` | PASS |
| `test_engine_and_dataset::test_dataset_structure_and_quality` | PASS |
| `test_engine_and_dataset::test_labels_fully_reproduced_from_six_features` | PASS |
| `test_engine_and_dataset::test_matcher_agrees_with_independent_pandas_rules_on_all_1500_rows` | PASS |
| `test_indicator_matcher::test_known_inputs_give_expected_candidates` | PASS |
| `test_indicator_matcher::test_trigger_boundaries[ksloc-119.99-120]` | PASS |
| `test_indicator_matcher::test_trigger_boundaries[schedule_pressure_index-1.79-1.8]` | PASS |
| `test_indicator_matcher::test_trigger_boundaries[defect_density-17.99-18]` | PASS |
| `test_indicator_matcher::test_trigger_boundaries[requirements_change_count-9-10]` | PASS |
| `test_indicator_matcher::test_trigger_boundaries[product_complexity-3-4]` | PASS |
| `test_indicator_matcher::test_trigger_boundaries[defect_resolution_rate-40-39.99]` | PASS |
| `test_indicator_matcher::test_pilot_scenarios_all_match_expected` | PASS |
| `test_indicator_matcher::test_missing_primary_indicator_is_data_gap_not_candidate` | PASS |
| `test_indicator_matcher::test_missing_value_and_invalid_values_are_gaps_with_issues` | PASS |
| `test_indicator_matcher::test_normalisation_cases` | PASS |
| `test_indicator_matcher::test_conflicting_values_are_flagged_not_resolved` | PASS |
| `test_indicator_matcher::test_needs_review_indicator_flags_candidate` | PASS |
| `test_indicator_matcher::test_r08_consecutive_period_logic` | PASS |
| `test_indicator_matcher::test_corroborating_factor_only_added_when_it_holds` | PASS |
| `test_knowledge_base_and_sei::test_seed_data_counts_and_ids` | PASS |
| `test_knowledge_base_and_sei::test_every_risk_has_three_actions_and_pending_review_status` | PASS |
| `test_knowledge_base_and_sei::test_mitigation_text_is_verbatim_from_workbook` | PASS |
| `test_knowledge_base_and_sei::test_alias_resolution` | PASS |
| `test_knowledge_base_and_sei::test_taxonomy_shape_matches_verified_sei_structure` | PASS |
| `test_knowledge_base_and_sei::test_broken_kb_is_rejected` | PASS |
| `test_knowledge_base_and_sei::test_sei_pending_review_for_proposed_mapping` | PASS |
| `test_knowledge_base_and_sei::test_sei_unmapped_risk_is_unverified_not_invented` | PASS |
| `test_knowledge_base_and_sei::test_sei_reviewed_flag_gives_mapped` | PASS |
| `test_knowledge_base_and_sei::test_sei_path_validation_and_name_lookup` | PASS |
| `test_mitigation_historical_metrics::test_mitigations_for_sample_risks` | PASS |
| `test_mitigation_historical_metrics::test_unknown_risk_returns_nothing_no_generation` | PASS |
| `test_mitigation_historical_metrics::test_factor_filter_and_no_metadata_passes_filters` | PASS |
| `test_mitigation_historical_metrics::test_phase_and_methodology_filter_when_metadata_exists` | PASS |
| `test_mitigation_historical_metrics::test_monitoring_indicators` | PASS |
| `test_mitigation_historical_metrics::test_similarity_identical_row_ranks_first_with_explanation` | PASS |
| `test_mitigation_historical_metrics::test_similarity_missing_values_and_labels_hidden` | PASS |
| `test_mitigation_historical_metrics::test_similarity_errors_and_range_flag` | PASS |
| `test_mitigation_historical_metrics::test_indicators_to_features_handles_conflicts` | PASS |
| `test_mitigation_historical_metrics::test_metrics_hand_computed` | PASS |
| `test_mitigation_historical_metrics::test_metrics_match_scikit_learn` | PASS |
| `test_mitigation_historical_metrics::test_metrics_edge_cases` | PASS |
| `test_mitigation_historical_metrics::test_evaluate_matching` | PASS |
| `test_scoring_engine::test_band_boundaries[1-Low]` | PASS |
| `test_scoring_engine::test_band_boundaries[4-Low]` | PASS |
| `test_scoring_engine::test_band_boundaries[5-Medium]` | PASS |
| `test_scoring_engine::test_band_boundaries[9-Medium]` | PASS |
| `test_scoring_engine::test_band_boundaries[10-High]` | PASS |
| `test_scoring_engine::test_band_boundaries[15-High]` | PASS |
| `test_scoring_engine::test_band_boundaries[16-Critical]` | PASS |
| `test_scoring_engine::test_band_boundaries[25-Critical]` | PASS |
| `test_scoring_engine::test_score_is_likelihood_times_impact_and_validates` | PASS |
| `test_scoring_engine::test_likelihood_bins[0.2-1]` | PASS |
| `test_scoring_engine::test_likelihood_bins[0.25-2]` | PASS |
| `test_scoring_engine::test_likelihood_bins[0.4-2]` | PASS |
| `test_scoring_engine::test_likelihood_bins[0.45-3]` | PASS |
| `test_scoring_engine::test_likelihood_bins[0.65-4]` | PASS |
| `test_scoring_engine::test_likelihood_bins[0.8-4]` | PASS |
| `test_scoring_engine::test_likelihood_bins[0.85-5]` | PASS |
| `test_scoring_engine::test_likelihood_bins[0.9-5]` | PASS |
| `test_scoring_engine::test_critical_with_rationale_and_provisional_flag` | PASS |
| `test_scoring_engine::test_approved_bands_change_status` | PASS |
| `test_scoring_engine::test_provisional_levels_can_be_disabled` | PASS |
| `test_scoring_engine::test_low_confidence_withholds_score` | PASS |
| `test_scoring_engine::test_confidence_never_changes_score` | PASS |
| `test_scoring_engine::test_missing_evidence_reference_requires_review` | PASS |
| `test_scoring_engine::test_risk_without_likelihood_rule_is_not_assessed_until_reviewer_supplies` | PASS |
| `test_scoring_engine::test_conflicting_bands_require_review` | PASS |
| `test_scoring_engine::test_unverified_confirmation_blocks_score` | PASS |
| `test_scoring_engine::test_band_rules_reproduce_workbook_probability_and_impact_for_all_1500_rows` | PASS |
| `test_unified::test_extended_rules_do_not_change_the_base_knowledge_base` | PASS |
| `test_unified::test_overdue_ratio_scores_schedule_delay_from_metrics` | PASS |
| `test_unified::test_overdue_threshold_boundary[1-False]` | PASS |
| `test_unified::test_overdue_threshold_boundary[2-True]` | PASS |
| `test_unified::test_missing_metric_is_not_zero` | PASS |
| `test_unified::test_impossible_ratio_is_reported_not_scored` | PASS |
| `test_unified::test_invalid_metrics_rejected[bad0]` | PASS |
| `test_unified::test_invalid_metrics_rejected[bad1]` | PASS |
| `test_unified::test_invalid_metrics_rejected[bad2]` | PASS |
| `test_unified::test_invalid_metrics_rejected[bad3]` | PASS |
| `test_unified::test_invalid_metrics_rejected[bad4]` | PASS |
| `test_unified::test_document_only_signal_needs_reviewer_rating` | PASS |
| `test_unified::test_combined_keeps_both_sources_and_scores_from_metrics` | PASS |
| `test_unified::test_low_confidence_signal_does_not_withhold_a_measured_score` | PASS |
| `test_unified::test_contradiction_withholds_score` | PASS |
| `test_unified::test_unsupported_document_indicators_create_no_risk[item0]` | PASS |
| `test_unified::test_unsupported_document_indicators_create_no_risk[item1]` | PASS |
| `test_unified::test_unsupported_document_indicators_create_no_risk[item2]` | PASS |
| `test_unified::test_unsupported_document_indicators_create_no_risk[item3]` | PASS |
| `test_unified::test_documented_number_uses_existing_workbook_rule` | PASS |
| `test_unified::test_source_selection_for_experiments` | PASS |
| `test_unified::test_empty_input_reports_gaps_and_no_findings` | PASS |
| `test_unified::test_reviewer_scores_are_applied_by_the_engine` | PASS |
| `test_unified::test_rates_need_a_label_universe` | PASS |
| `test_unified::test_added_triggers_do_not_claim_many_approved_changes` | PASS |

</details>

<details><summary>backend: 76 passed, 0 failed, 0 skipped</summary>

| Test | Status |
|---|---|
| `test_api::test_health_reports_database_and_gemini` | PASS |
| `test_api::test_project_create_list_get_update` | PASS |
| `test_api::test_invalid_project_payload[payload0]` | PASS |
| `test_api::test_invalid_project_payload[payload1]` | PASS |
| `test_api::test_invalid_project_payload[payload2]` | PASS |
| `test_api::test_invalid_project_payload[payload3]` | PASS |
| `test_api::test_invalid_project_payload[payload4]` | PASS |
| `test_api::test_invalid_ids_give_404[/api/v1/projects/999]` | PASS |
| `test_api::test_invalid_ids_give_404[/api/v1/projects/abc]` | PASS |
| `test_api::test_invalid_ids_give_404[/api/v1/documents/999]` | PASS |
| `test_api::test_invalid_ids_give_404[/api/v1/assessments/999]` | PASS |
| `test_api::test_invalid_ids_give_404[/api/v1/risks/999]` | PASS |
| `test_api::test_invalid_ids_give_404[/api/v1/risks/99999999999]` | PASS |
| `test_api::test_cors_allows_the_frontend_origin` | PASS |
| `test_api::test_pdf_pages_are_preserved` | PASS |
| `test_api::test_docx_paragraphs_tables_merged_and_nested` | PASS |
| `test_api::test_xlsx_keeps_sheet_row_and_cell_references` | PASS |
| `test_api::test_empty_pdf_is_marked_no_text` | PASS |
| `test_api::test_bad_files_are_rejected[notes.txt-hello-400]` | PASS |
| `test_api::test_bad_files_are_rejected[a.pdf--400]` | PASS |
| `test_api::test_bad_files_are_rejected[a.pdf-not a pdf-400]` | PASS |
| `test_api::test_bad_files_are_rejected[a.docx-PK\x03\x04junk-400]` | PASS |
| `test_api::test_bad_files_are_rejected[big.pdf-data4-413]` | PASS |
| `test_api::test_path_traversal_name_stays_inside_upload_folder` | PASS |
| `test_api::test_duplicate_upload_is_refused` | PASS |
| `test_api::test_legacy_routes_still_work_and_hide_server_paths` | PASS |
| `test_api::test_extraction_without_key_is_reported` | PASS |
| `test_api::test_extraction_validates_and_locates_evidence` | PASS |
| `test_api::test_unsupported_evidence_is_rejected_and_never_assessed[change0-EXCERPT_NOT_FOUND]` | PASS |
| `test_api::test_unsupported_evidence_is_rejected_and_never_assessed[change1-UNKNOWN_LOCATION]` | PASS |
| `test_api::test_unsupported_evidence_is_rejected_and_never_assessed[change2-WRONG_LOCATION]` | PASS |
| `test_api::test_unsupported_evidence_is_rejected_and_never_assessed[change3-UNKNOWN_DOCUMENT]` | PASS |
| `test_api::test_unsupported_evidence_is_rejected_and_never_assessed[change4-EXCERPT_TOO_SHORT]` | PASS |
| `test_api::test_unsupported_evidence_is_rejected_and_never_assessed[change5-VALUE_NOT_IN_EXCERPT]` | PASS |
| `test_api::test_docx_table_evidence_is_accepted` | PASS |
| `test_api::test_document_with_no_risks_gives_no_findings` | PASS |
| `test_api::test_ambiguous_negated_and_hypothetical_statements[uncertain-requires_review]` | PASS |
| `test_api::test_ambiguous_negated_and_hypothetical_statements[negated-None]` | PASS |
| `test_api::test_ambiguous_negated_and_hypothetical_statements[hypothetical-None]` | PASS |
| `test_api::test_contradictory_statements_are_flagged` | PASS |
| `test_api::test_model_failures_do_not_invent_results_or_leak_details[not json]` | PASS |
| `test_api::test_model_failures_do_not_invent_results_or_leak_details[{"wrong": []}]` | PASS |
| `test_api::test_model_failures_do_not_invent_results_or_leak_details[{"indicators": 5}]` | PASS |
| `test_api::test_model_failures_do_not_invent_results_or_leak_details[]` | PASS |
| `test_api::test_model_failures_do_not_invent_results_or_leak_details[bad4]` | PASS |
| `test_api::test_schema_invalid_items_are_discarded` | PASS |
| `test_api::test_manual_metrics_keep_missing_values_missing` | PASS |
| `test_api::test_invalid_metrics[payload0]` | PASS |
| `test_api::test_invalid_metrics[payload1]` | PASS |
| `test_api::test_invalid_metrics[payload2]` | PASS |
| `test_api::test_invalid_metrics[payload3]` | PASS |
| `test_api::test_invalid_metrics[payload4]` | PASS |
| `test_api::test_wrong_snapshot_can_be_removed` | PASS |
| `test_api::test_assessment_needs_some_input` | PASS |
| `test_api::test_backend_calls_the_risk_engine` | PASS |
| `test_api::test_engine_crash_marks_run_failed` | PASS |
| `test_api::test_new_runs_do_not_overwrite_history_and_reviews_are_kept` | PASS |
| `test_api::test_reviewer_can_rate_an_unscored_risk` | PASS |
| `test_api::test_report_and_dashboard_come_from_stored_results` | PASS |
| `test_api::test_end_to_end_document_and_metrics_to_reviewed_report` | PASS |
| `test_import::test_jira_csv` | PASS |
| `test_import::test_missing_columns_stay_unavailable` | PASS |
| `test_import::test_microsoft_project_xml` | PASS |
| `test_import::test_xlsx_task_export_with_excel_dates_and_fraction_percent` | PASS |
| `test_import::test_metrics_table_json_and_csv` | PASS |
| `test_import::test_invalid_values_are_reported` | PASS |
| `test_import::test_day_month_order_is_detected` | PASS |
| `test_import::test_custom_mapping` | PASS |
| `test_import::test_unreadable_or_unsafe_imports[p.mpp-x]` | PASS |
| `test_import::test_unreadable_or_unsafe_imports[p.txt-x]` | PASS |
| `test_import::test_unreadable_or_unsafe_imports[p.csv-]` | PASS |
| `test_import::test_unreadable_or_unsafe_imports[p.csv-a,b\n1,2\n]` | PASS |
| `test_import::test_unreadable_or_unsafe_imports[p.json-{oops]` | PASS |
| `test_import::test_unreadable_or_unsafe_imports[p.xml-<Other/>]` | PASS |
| `test_import::test_unreadable_or_unsafe_imports[p.xml-<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>]` | PASS |
| `test_import::test_preview_does_not_save` | PASS |

</details>
