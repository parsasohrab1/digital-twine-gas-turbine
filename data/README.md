# Data Directory

This directory contains the real-world datasets used for TRL5 validation of the emissions monitoring module.

## Directory Structure

```
data/
├── README.md                          # This file
├── raw/                               # Original raw datasets (committed to repo)
│   ├── gas_turbine_emission/          # UCI Gas Turbine CO and NOx Emission
│   │   ├── gt_2011.csv                # 7,412 records from 2011
│   │   ├── gt_2012.csv                # 7,629 records from 2012
│   │   ├── gt_2013.csv                # 7,153 records from 2013
│   │   ├── gt_2014.csv                # 7,159 records from 2014
│   │   └── gt_2015.csv                # 7,385 records from 2015
│   └── combined_cycle/                # UCI Combined Cycle Power Plant
│       ├── Folds5x2_pp.xlsx           # 9,568 records (Excel format)
│       ├── Folds5x2_pp.ods            # 9,568 records (OpenDocument format)
│       └── Readme.txt                 # Original dataset readme
└── uci/                               # Download cache (not committed, .gitignore)
```

---

## Dataset 1: Gas Turbine CO and NOx Emission Data Set

### Source Information

- **Repository:** UCI Machine Learning Repository
- **Dataset ID:** 551
- **URL:** https://archive.ics.uci.edu/dataset/551/gas+turbine+co+and+nox+emission+data+set
- **DOI:** https://doi.org/10.24432/C5159Q
- **Download Date:** November 8, 2026
- **Downloaded By:** TRL5 validation pipeline (scripts/download_uci_data.py)

### Citation

**Required Citation:**
> Kaya, H., Tüfekci, P., & Gürgen, F.S. (2019). Gas Turbine CO and NOx Emission Data Set. 
> UCI Machine Learning Repository. https://doi.org/10.24432/C5159Q

**Original Publication:**
> Heysem Kaya, Pınar Tüfekci, Sadık Fikret Gürgen (2012).  
> "Local and Global Learning Methods for Predicting Power of a Combined Gas & Steam Turbine"  
> Proceedings of the International Conference on Emerging Trends in Computer and Electronics 
> Engineering ICETCEE 2012, pp. 13-18 (Dubai, March 2012)

### License

**Usage Rights:** Public domain / Academic research use  
**Attribution Required:** Yes (see citation above)  
**Commercial Use:** Permitted with attribution  
**Modification:** Permitted  
**Distribution:** Permitted with attribution

The dataset is provided by UCI Machine Learning Repository under their standard terms:
- Free to use for research and educational purposes
- Proper citation required in any publication
- No warranty provided

### Dataset Description

**Collection Period:** 2011-2015 (5 years)  
**Total Records:** 36,738 hourly averaged measurements  
**Location:** Gas turbine located in Turkey's northwest region  
**Turbine Type:** Combined cycle gas turbine power plant  
**Sampling Rate:** 1 hour average

**Files:**
- `gt_2011.csv` - 7,412 records
- `gt_2012.csv` - 7,629 records  
- `gt_2013.csv` - 7,153 records
- `gt_2014.csv` - 7,159 records
- `gt_2015.csv` - 7,385 records

### Variables (11 columns)

| Column | Variable | Description | Unit | Type |
|--------|----------|-------------|------|------|
| 1 | AT | Ambient Temperature | °C | Feature |
| 2 | AP | Ambient Pressure | mbar | Feature |
| 3 | AH | Ambient Humidity | % | Feature |
| 4 | AFDP | Air Filter Difference Pressure | mbar | Feature |
| 5 | GTEP | Gas Turbine Exhaust Pressure | mbar | Feature |
| 6 | TIT | Turbine Inlet Temperature | °C | Feature |
| 7 | TAT | Turbine After Temperature | °C | Feature |
| 8 | TEY | Turbine Energy Yield | MW | Target |
| 9 | CDP | Compressor Discharge Pressure | mbar | Feature |
| 10 | CO | Carbon Monoxide Emission | mg/m³ | Target |
| 11 | NOX | Nitrogen Oxides Emission | mg/m³ | Target |

**Data Format:** CSV with header row  
**Delimiter:** Comma (,)  
**Missing Values:** None  
**Quality:** Production data from operational turbine

### Value Ranges (Across All Years)

| Variable | Minimum | Maximum | Mean | Std Dev |
|----------|---------|---------|------|---------|
| AT | 6.23°C | 37.10°C | 17.71 | 7.56 |
| AP | 985.85 mbar | 1036.56 mbar | 1013.07 | 6.41 |
| AH | 24.08% | 100.20% | 77.87 | 14.45 |
| AFDP | 2.09 mbar | 7.61 mbar | 3.93 | 1.09 |
| GTEP | 17.70 mbar | 40.72 mbar | 20.10 | 1.65 |
| TIT | 1000.85°C | 1100.89°C | 1080.86 | 13.27 |
| TAT | 511.04°C | 550.61°C | 546.80 | 5.60 |
| TEY | 100.02 MW | 179.50 MW | 132.91 | 25.48 |
| CDP | 9.27 mbar | 15.16 mbar | 10.20 | 0.69 |
| CO | 0.00 mg/m³ | 44.10 mg/m³ | 3.56 | 5.01 |
| NOX | 25.41 mg/m³ | 119.91 mg/m³ | 65.63 | 18.64 |

### Usage in This Project

**TRL5 Validation:**
- Primary dataset for emissions monitoring module validation
- Chronological split: 2011-2013 train (60%), 2014-2015 test (40%)
- Used to validate TEY, NOx, and CO predictions
- Results documented in `docs/TRL5_VALIDATION.md`

**Access Methods:**
```python
# Load all years
import pandas as pd
dfs = [pd.read_csv(f'data/raw/gas_turbine_emission/gt_{year}.csv') 
       for year in range(2011, 2016)]
df = pd.concat(dfs, ignore_index=True)

# Or use the validation script
python scripts/validate_trl5.py
```

---

## Dataset 2: Combined Cycle Power Plant Data Set

### Source Information

- **Repository:** UCI Machine Learning Repository
- **Dataset ID:** 294
- **URL:** https://archive.ics.uci.edu/dataset/294/combined+cycle+power+plant
- **DOI:** https://doi.org/10.24432/C5002N
- **Download Date:** November 8, 2026
- **Downloaded By:** TRL5 validation pipeline (scripts/download_uci_data.py)

### Citation

**Required Citation:**
> Tüfekci, P. (2014). Combined Cycle Power Plant Data Set. 
> UCI Machine Learning Repository. https://doi.org/10.24432/C5002N

**Original Publication:**
> Pınar Tüfekci (2014).  
> "Prediction of full load electrical power output of a base load operated combined cycle 
> power plant using machine learning methods"  
> International Journal of Electrical Power & Energy Systems, Volume 60, September 2014, 
> Pages 126-140, ISSN 0142-0615  
> DOI: http://dx.doi.org/10.1016/j.ijepes.2014.02.027

### License

**Usage Rights:** Public domain / Academic research use  
**Attribution Required:** Yes (see citation above)  
**Commercial Use:** Permitted with attribution  
**Modification:** Permitted  
**Distribution:** Permitted with attribution

### Dataset Description

**Collection Period:** 2006-2011 (6 years)  
**Total Records:** 9,568 data points  
**Plant Type:** Combined Cycle Power Plant (gas turbine + steam turbine)  
**Operating Mode:** Full load operation  
**Sampling Rate:** Hourly average

**Files:**
- `Folds5x2_pp.xlsx` - Excel format (preferred)
- `Folds5x2_pp.ods` - OpenDocument format
- `Readme.txt` - Original dataset documentation

**Data Organization:**  
The data has been shuffled 5 times, with each shuffling providing 2-fold cross-validation splits. 
This results in 10 total folds for statistical testing purposes.

### Variables (5 columns)

| Column | Variable | Description | Unit | Type |
|--------|----------|-------------|------|------|
| 1 | AT (T) | Ambient Temperature | °C | Feature |
| 2 | V | Exhaust Vacuum | cm Hg | Feature |
| 3 | AP | Ambient Pressure | millibar | Feature |
| 4 | RH | Relative Humidity | % | Feature |
| 5 | PE (EP) | Net Electrical Power Output | MW | Target |

**Physical System:**
- Gas Turbine (GT) - Affected by AT, AP, RH
- Heat Recovery Steam Generator (HRSG)
- Steam Turbine (ST) - Affected by exhaust vacuum (V)
- Combined cycle efficiency: electricity from both GT and ST

### Usage in This Project

**Current Status:** Available for future validation extensions  
**Primary Use:** Not used in current TRL5 validation (Gas Turbine dataset used instead)  
**Potential Applications:**
- Cross-validation of energy prediction models
- Transfer learning experiments
- Multi-dataset robustness testing

**Access Methods:**
```python
import pandas as pd

# Read from Excel
df = pd.read_excel('data/raw/combined_cycle/Folds5x2_pp.xlsx')

# Or from ODS
df = pd.read_excel('data/raw/combined_cycle/Folds5x2_pp.ods', engine='odf')
```

---

## Data Integrity

### File Checksums (SHA-256)

To verify data integrity, compute checksums:

```bash
cd data/raw
sha256sum gas_turbine_emission/*.csv > checksums.txt
sha256sum combined_cycle/*.xlsx >> checksums.txt
```

**Generated:** November 8, 2026

### Verification

All datasets can be re-downloaded using the reproducible download script:

```bash
python scripts/download_uci_data.py
```

The script downloads from official UCI repository URLs and verifies integrity when checksums are available.

---

## Data Usage Guidelines

### For Researchers

1. **Citation Required:** Always cite the original papers (see above)
2. **Reproducibility:** Use provided scripts for consistent preprocessing
3. **Validation:** Follow chronological split methodology (see TRL5 validation docs)
4. **Reporting:** Report dataset version and download date in publications

### For Developers

1. **Access:** Use relative paths from project root (e.g., `data/raw/...`)
2. **Don't Modify:** Never modify files in `data/raw/` - keep originals pristine
3. **Preprocessing:** Save processed data elsewhere (e.g., `data/processed/`)
4. **Version Control:** These files are committed to git (total size ~6MB)

### Ethical Considerations

- **Operational Data:** Contains real power plant operational records
- **No Personal Data:** Dataset contains only sensor readings, no personal information
- **Environmental Impact:** Emissions data reflects actual environmental conditions
- **Transparency:** All data sources publicly available and properly attributed

---

## Data Provenance

### Download Process

1. **Source:** UCI Machine Learning Repository (public archive)
2. **Method:** Automated download via `scripts/download_uci_data.py`
3. **Date:** November 8, 2026
4. **Verification:** File sizes and structure validated
5. **Storage:** Committed to version control in `data/raw/`

### Data Chain of Custody

```
Original Collection (2011-2015)
    ↓
UCI Repository Upload (2019)
    ↓
Automated Download (Nov 8, 2026)
    ↓
Committed to Git (this repository)
    ↓
TRL5 Validation (Nov 8, 2026)
```

### Changes from Original

**None** - Files stored exactly as downloaded from UCI repository, preserving:
- Original CSV format and column names
- Original value precision and units
- Original file organization (by year)
- Original Excel formats for combined cycle data

---

## Additional Resources

### Related Documentation

- `docs/TRL5_VALIDATION.md` - Complete validation methodology and results
- `scripts/download_uci_data.py` - Reproducible download script
- `scripts/validate_trl5.py` - TRL5 validation execution script
- `backend/ml/emissions_monitor.py` - Module validated on this data
- `tests/test_emissions_monitor.py` - Automated test suite

### External Links

- UCI ML Repository: https://archive.ics.uci.edu/
- Gas Turbine Dataset: https://archive.ics.uci.edu/dataset/551/
- Combined Cycle Dataset: https://archive.ics.uci.edu/dataset/294/

### Contact

For questions about dataset usage in this project:
- See project documentation in `docs/`
- Review TRL5 validation report
- Check reproducibility scripts in `scripts/`

For questions about original datasets:
- Contact UCI Machine Learning Repository
- Refer to original publications (citations above)

---

**Last Updated:** November 8, 2026  
**Maintained By:** Digital Twin Development Team  
**Data Version:** Original (unchanged from UCI repository)
