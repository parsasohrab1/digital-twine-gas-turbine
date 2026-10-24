# Article submission content

Branch `article-submission-content` holds the material for the article planned for this product. The product code on the default branch is unchanged.

| Item | Value |
|------|-------|
| Target venue | IEEE ISIE 2027 – 36th Symposium on Industrial Electronics |
| Type | conf |
| Deadline | 2026-12-15 – اعلام نتیجه ۱۵ مارس ۲۰۲۷؛ متن نهایی ۱۵ آوریل ۲۰۲۷ |
| Official page | https://isie2027.ieee-ies.org/important-dates/ |
| Abstract rule (IEEE conference) | Single paragraph of 150–250 words; no equations, citations or undefined abbreviations; Index Terms in alphabetical order. Typical length 150–250 words; keywords 4–8. |

## Title
Digital Twin and Data-Driven Condition Monitoring of Gas Turbine Compressors for Predictive Maintenance

## Abstract (draft)
Gas turbines drive compressors and generators in oil, gas and power facilities, and unplanned outages are costly. This paper presents a digital twin that supports predictive maintenance of a gas turbine by combining a physics-based compressor performance model with data-driven anomaly detection and failure prediction. The performance model computes expected pressure ratio and efficiency from ambient and operating conditions, and the residual between model and measurement is used as a health indicator. Anomaly detection and failure-prediction algorithms process these residuals together with vibration and temperature signals, and a dashboard shows the health state and the predicted time to maintenance. The approach was evaluated on [dataset or plant] containing [N] operating hours and [M] labelled degradation events. The residual-based indicator detected compressor fouling [X] days earlier than a fixed-threshold alarm, with a false-alarm rate of [Y]. The failure predictor achieved an F1 score of [Z] compared with [W] for a purely data-driven baseline that does not use the performance model. The results show that coupling a performance model with learning methods improves early detection and keeps the indicators interpretable for maintenance engineers. The method is suitable for implementation on industrial edge hardware.

**Index Terms:** anomaly detection; compressor fouling; condition monitoring; digital twin; gas turbine; predictive maintenance

## Before submitting
1. Replace every `[bracketed]` placeholder with values measured by the team on real data; no number in the draft is a result.
2. Add author names and affiliations; confirm the abstract limits in the venue's author guidelines (the limits above are typical for the venue family).
3. Add the experiment scripts and data description used for the results to this branch.
4. The Word file for the submission system is prepared in the platform repository (`outputs/abstracts/`).
