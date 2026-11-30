# Temporal Coverage & Calendar Accounting

> [!IMPORTANT]
> **Phase 4B-R.4B Canonical Split & Temporal Join Update (Decisions D06, D08, D09):**
> The 70/15/15 sketch (`18,412 / 3,946 / 3,946` unbuffered hours) in Section 2 below was an initial unbuffered estimate and is **superseded** by the implemented purge-buffered Dataset v1.0 chronological contract (`configs/hong_kong_dataset_contract.json`):
> - **Train**: `2019-01-01 00:00` to `2021-02-05 23:00` (`18,408` station-hours = `294,160` windows / **`18,385`** synchronized 16-station groups)
> - **Buffer 1 (Purge Gap `2021-02-06`)**: `24` hours (`752` excluded boundary windows)
> - **Validation**: `2021-02-07 00:00` to `2021-07-20 23:00` (`3,936` station-hours = `62,608` windows / **`3,913`** synchronized groups)
> - **Buffer 2 (Purge Gap `2021-07-21`)**: `24` hours (`752` excluded boundary windows)
> - **Test**: `2021-07-22 00:00` to `2021-12-31 23:00` (`3,912` station-hours = `62,224` windows / **`3,889`** synchronized groups)
> - **Totals**: `26,304` hours (`420,864` station-hours), **`418,992` active split windows (`26,187` groups)** + `1,504` buffer windows = **`420,496` total calendar sliding windows** (NOT `419,496`).
> - **Temporal Join (`D06`)**: Exact **`0h` join** in `Asia/Hong_Kong` (`UTC+8`); 2026-09-14 `+1h` blanket shift rule formally revoked.

---

## 1. Mathematical Breakdown of Study Period

- **Target Range**: `2019-01-01 00:00:00` to `2021-12-31 23:00:00` HKT (Asia/Hong_Kong, UTC+8).
- **Total Duration**: Exactly 3 full calendar years ($1,096$ continuous days).

### Annual Breakdown
| Calendar Year | Days | Leap Year? | Total Hours | Timestamp Range |
| :---: | :---: | :---: | :---: | :--- |
| **2019** | 365 | No | 8,760 hours | `2019-01-01 00:00` to `2019-12-31 23:00` |
| **2020** | 366 | **Yes (Feb 29)** | 8,784 hours | `2020-01-01 00:00` to `2020-12-31 23:00` |
| **2021** | 365 | No | 8,760 hours | `2021-01-01 00:00` to `2021-12-31 23:00` |
| **Total** | **1,096** | — | **26,304 hours** | `2019-01-01 00:00` to `2021-12-31 23:00` |

---

## 2. Chronological Dataset Partitioning (Zero Data Leakage)

To prevent temporal look-ahead bias and maintain standard machine learning integrity, the 26,304 hours are partitioned chronologically:

```text
[2019-01-01 00:00]                                                                   [2021-12-31 23:00]
├───────────────────────────────────────────────────────┼───────────────────┼───────────────────┤
│                   TRAIN (70%)                         │     VAL (15%)     │     TEST (15%)    │
│            18,412 continuous hours                    │    3,946 hours    │    3,946 hours    │
│            2019-01-01 00:00 to 2021-02-05 03:00       │ 2021-02-05 04:00  │ 2021-07-18 14:00  │
│                                                       │ to 2021-07-18 13:00│ to 2021-12-31 23:00│
└───────────────────────────────────────────────────────┴───────────────────┴───────────────────┘
```

### Partitioning Statistics
- **Training Set (70%)**: $18,412$ hours ($294,592$ station-hour rows across 16 stations).
- **Validation Set (15%)**: $3,946$ hours ($63,136$ station-hour rows across 16 stations).
- **Test Set (15%)**: $3,946$ hours ($63,136$ station-hour rows across 16 stations).
- **Sum**: $18,412 + 3,946 + 3,946 = 26,304$ hours ($420,864$ station-hour rows).
