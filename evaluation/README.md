# Experiments A, B, C

Research question: does combining validated document statements with structured metrics improve risk
identification and assessment compared with either source alone?

**Status: not yet answered.** There is no independently labelled data. This folder holds the pilot kit.

1. `python run_pilot.py --template` writes `annotation_template.csv`.
2. Two people who have not read the rules (`Risk_Engine/risk_engine/data/`) each copy it and fill in
   L / M / H / C for every risk they consider present now. Blank means not present.
3. `python run_pilot.py annotator1.csv annotator2.csv` reports agreement and scores A, B and C against each.
4. To test Gemini too, put each scenario text in a document, run extraction with a real key and use
   the stored statements in place of the hand-written ones. The script does not do this yet.

Risk columns: R01 size, R02 complexity, R03 requirements volatility, R04 schedule compression,
R05 capability, R06 defect density, R07 defect backlog, R08 defect trend, R09 schedule delay,
R10 dependencies, R11 testing/release quality, R12 resource overload, OTHER anything else.
