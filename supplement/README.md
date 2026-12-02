# Supplementary material

Paper: "From Detection to Recovery: A Human-Centric Resilience Architecture for Industry 5.0 Cyber-Physical Systems"

| File | Purpose |
|---|---|
| `simulate.py` | Monte Carlo model; produces every simulation number and figure |
| `results.json` | Output of `simulate.py` (seed 2026, 2500 runs) |
| `scoring_sheet.xlsx` | Rubric, author scores with basis and reading status, blank second-scorer sheet |
| `make_sheet.py` | Regenerates the blank scoring workbook (overwrites second-scorer entries) |
| `agreement.py` | Cohen's kappa once the second scorer has filled the sheet |

    pip install numpy matplotlib openpyxl
    python3 simulate.py

All simulation parameters are assumptions. The interactive console in the repository root uses
simpler fixed curves and does **not** reproduce these numbers. No second scoring has been done yet.

## Detector test on HAI 21.03

`detect.py` fits three simple anomaly detectors (range check, PCA residual, consistency model) on the attack-free training files of the public HAI 21.03 dataset (https://github.com/icsdataset/hai, CC BY-SA 4.0) and scores them on its five test files. Download the dataset yourself, then run `python3 detect.py <path to hai-21.03>`. Output: `detect_results.json`. The dataset itself is not included here.
