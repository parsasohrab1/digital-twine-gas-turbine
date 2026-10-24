# Article submission content

Material for the article planned for this product. The product code on the default branch is unchanged.

| Item | Value |
|------|-------|
| Target venue | MIMAR2027 – 14th IMA Conference on Modelling in Industrial Maintenance and Reliability |
| Type | conf |
| Deadline | 2027-02-19 – ددلاین چکیده تأیید نشده؛ پیشنهاد نشست ویژه تا ۱۸ دسامبر ۲۰۲۶ |
| Official page | https://ima.org.uk/29258/14th-ima-international-conference-on-modelling-in-industrial-maintenance-and-reliability-mimar2027/ |
| Abstract rule (Springer / EasyChair conference) | Single paragraph of 150–250 words, written for the full-paper track; 3–5 keywords. Typical length 150–250 words; keywords 3–5. |

## Title
Monitoring Drift in Predictive Emission Models of Gas Turbines with Adaptive Conformal Intervals

## Abstract (draft)
Predictive emission monitoring systems (PEMS) estimate gas-turbine emissions from process variables, but their error grows when the operating conditions drift. This paper studies conformal prediction intervals for the prediction of nitrogen oxides (NOx) under drift, as a monitoring add-on to a digital twin of a gas turbine. We use the public UCI gas-turbine data set (36,733 records, 2011–2015) and compare a conformal interval calibrated once with an adaptive conformal inference (ACI) scheme that updates its level online. With the fixed calibration the empirical coverage of the NOx interval fell to 0.32 as the data drifted, while ACI stayed at the nominal 0.90 level at the cost of intervals about twice as wide. The use of a small share (1–5%) of reference labels, a sweep of the ACI step size, a physics-based baseline and a second PEMS data set are [to be measured]. The results show that fixed conformal calibration should not be used for emission monitoring under drift and that the width of the adaptive interval is the price of keeping its coverage.

**Keywords:** predictive emission monitoring; conformal prediction; concept drift; gas turbine; digital twin

## Before submitting
1. Replace every `[bracketed]` placeholder with values the team measured; nothing marked `[to be measured]` has a result yet.
2. Patent rule: do not disclose methods covered by this product's filed claims; a patent attorney must review before submission.
3. Add author names and affiliations; confirm the abstract limits in the venue's author guidelines (the limits above are typical for the venue family).
4. Numbers are the results recorded for this venue in the page database (owner's own runs). Check them against the paper-drafts before use; anything marked [to be measured] has not been measured. Only claim 8421 was read for this product; other digital-twin filings must be checked by the patent attorney.
5. The Word file for the submission system is in the platform repository (`outputs/abstracts/`).
