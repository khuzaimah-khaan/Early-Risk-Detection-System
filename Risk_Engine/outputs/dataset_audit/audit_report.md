# Dataset audit - Software_Project_Risk_DATASET.xlsx
Generated 2026-12-13 by `python -m risk_engine audit`.

## 1. Structure and quality
- 1500 rows x 15 columns; missing values: 0; duplicate rows: 0; duplicate IDs: 0
- Label counts: {'Low': 501, 'High': 500, 'Medium': 499} (Risk_Level and Risk_Label consistent: True)
- Domain validity (ranges / integer-ness): all valid

## 2. Derived fields
- **Defect_Density == Defect_Count / KSLOC**: {'max_abs_diff': 0.005, 'rows_within_0.01': 1500}
- **Duration_Months == ROUND(3.67 * Effort_PM^0.28 / SPI, 2)**: {'exact_matches': 1500, 'max_abs_diff': 0.0}
- **Effort_PM ~ 2.94 * KSLOC^1.10 * EAF(CPLX) * EAF(Capability)**: {'median_relative_error': 0.0759, 'rows_within_1pct': 95, 'rows_within_5pct': 477}
- Defect_Density (= Defect_Count / KSLOC) and Duration_Months (= 3.67 * Effort_PM^0.28 / SPI) are exact derivations, so Effort_PM and Duration_Months together determine Schedule_Pressure_Index, which is label-defining. Effort_PM only roughly follows the COCOMO II formula with the assumed EAF multipliers (see error above); it is not an exact derivation.

## 3. Label generation
- Label-defining features: KSLOC, CPLX, Requirements_Change_Count, Schedule_Pressure_Index, Capability_Index, Defect_Density
- Labels re-computed from features with the engine's band rules: **1500/1500** (100.00%)
- Max |score difference| vs workbook: 0.0; percentile thresholds: [1.353, 1.7553]
- Per-category probability/impact mismatches vs workbook columns: {'R01': {'probability_mismatch_vs_workbook': 0, 'impact_mismatch_vs_workbook': 0}, 'R02': {'probability_mismatch_vs_workbook': 0, 'impact_mismatch_vs_workbook': 0}, 'R03': {'probability_mismatch_vs_workbook': 0, 'impact_mismatch_vs_workbook': 0}, 'R04': {'probability_mismatch_vs_workbook': 0, 'impact_mismatch_vs_workbook': 0}, 'R05': {'probability_mismatch_vs_workbook': 0, 'impact_mismatch_vs_workbook': 0}, 'R06': {'probability_mismatch_vs_workbook': 0, 'impact_mismatch_vs_workbook': 0}}
- Risk_Label is a deterministic, percentile-thresholded function of six feature columns. It is a synthetic rule-derived target, not an observed project outcome.

## 4. Leakage experiment
- Protocol: stratified 80/20 split, random_state=42; DecisionTree(random_state=42) and scaled LogisticRegression; metrics from risk_engine.evaluation_metrics

| Feature set | Model | Accuracy | Macro F1 |
|---|---|---|---|
| A_all_12_features (as in ML_Model notebook) | DecisionTree | 0.8 | 0.8001 |
| A_all_12_features (as in ML_Model notebook) | LogisticRegression | 0.88 | 0.8804 |
| B_six_label_defining_features | DecisionTree | 0.8367 | 0.835 |
| B_six_label_defining_features | LogisticRegression | 0.8667 | 0.8653 |
| C_other_six_features (Effort, Duration, Team_Size, Defect_Count, Resolution_Rate, Trend) | DecisionTree | 0.6067 | 0.6034 |
| C_other_six_features (Effort, Duration, Team_Size, Defect_Count, Resolution_Rate, Trend) | LogisticRegression | 0.71 | 0.7108 |
| D_independent_features_only (Team_Size, Resolution_Rate, Trend) | DecisionTree | 0.38 | 0.3799 |
| D_independent_features_only (Team_Size, Resolution_Rate, Trend) | LogisticRegression | 0.3567 | 0.3551 |

Chance level for 3 balanced classes is about 0.33. Sets A and B contain the columns the label is computed from and reach 0.80-0.88 / 0.84-0.87 accuracy; the label is a percentile cut of a banded, weighted score, so simple models approximate it but do not reproduce it exactly (the rule itself reproduces 100%, see section 3). Set C excludes those columns yet reaches 0.61-0.71, well above chance, because Effort_PM and Duration_Months jointly determine Schedule_Pressure_Index, which is label-defining. Set D, free of these channels, scores 0.36-0.38. Any baseline must be reported as a synthetic-label experiment with leakage caveats, never as real-world failure prediction.

## 5. Excluded / restricted fields
- **Project_ID**: identifier only; no predictive value
- **Risk_Level / Risk_Label**: synthetic rule-derived target; excluded from similarity features and never used as ground truth
- **Effort_PM, Duration_Months, Defect_Count**: derived from other columns; excluded from the default similarity feature set
- **Risk_Calculation_Engine columns (Prob_/Impact_/RE_/Overall)**: label-generation intermediates; used only to verify the rule implementation
- **Not in dataset**: no observed outcomes (cost/schedule overrun, failure) exist, so no real failure probability can be derived

> The workbook's methodology sheet describes the data as simulated scenarios built to match COCOMO81/NASA ranges.
