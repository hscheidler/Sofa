# Quality heatmap — `4cba72c01d72487de21a3fdb58eae37ba5e64285`

Generated: 2026-12-24T22:53:15Z  
Component map: memory (13 components)  
Scan errors/partial slices: 1

Scores are relative within this project (0-100, higher is cleaner); raw weighted smell density per inspected KLOC is shown in parentheses. Averages over the applicable smell families form the composite score.

## Current quality heatmap

| Rank | Component | Score | Status | Coverage | architecture | object-responsibility | object-hierarchy | implementation | test-reliability | test-structure |
|---:|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | root | 100.0 | provisional | 100% | 100 (0.00) | 100 (0.00) | 100 (0.00) | 100 (0.00) | n/a | n/a |
| 2 | config | 77.5 | provisional | 84% | 30 (4.76) | 100 (0.00) | 100 (0.00) | 63 (3.24) | 100 (0.00) | 100 (0.00) |
| 3 | install | 53.5 | provisional | 100% | 100 (0.00) | 0 (14.08) | 100 (0.00) | 0 (46.95) | — | — |
| 4 | gateway | 38.7 | provisional | 99% | 23 (5.91) | 6 (11.99) | 100 (0.00) | 18 (22.91) | 28 (6.33) | 91 (0.21) |
| 5 | tests | 36.9 | provisional | 68% | 74 (0.91) | n/a | n/a | n/a | 15 (8.60) | 0 (7.75) |
| 6 | planner | 33.5 | provisional | 100% | 0 (14.89) | 8 (11.23) | 0 (4.31) | 31 (13.17) | 100 (0.64) | 65 (1.06) |
| 7 | quality | 28.1 | provisional | 40% | 41 (3.35) | 100 (0.00) | 0 (33.21) | 0 (154.72) | 13 (9.05) | 0 (6.97) |
| 8 | ledger | 27.9 | scored | 100% | 0 (11.32) | 7 (11.41) | 100 (0.00) | 17 (23.70) | 34 (5.47) | 39 (2.57) |
| 9 | controller | 26.9 | provisional | 83% | 16 (7.34) | — | — | — | 21 (7.40) | 57 (1.47) |
| 10 | sofa | 26.3 | provisional | 72% | 7 (9.35) | 24 (6.80) | 65 (0.79) | 26 (16.28) | n/a | n/a |
| 11 | store | 14.3 | provisional | 36% | 0 (19.41) | 0 (20.70) | 100 (0.00) | 10 (31.32) | 0 (48.89) | 0 (9.45) |
| 12 | runner | 3.4 | provisional | 17% | 0 (17.42) | — | — | — | 10 (9.61) | 0 (16.45) |
| 13 | delivery | 0.1 | provisional | 75% | 0 (11.57) | — | — | — | 0 (12.06) | 0 (6.92) |

## Changes since the previous scan

Revision changed: `f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933` → `4cba72c01d72487de21a3fdb58eae37ba5e64285`.

| Component | Score Δ | Rank Δ | Raw density Δ (per KLOC) | Status |
|---|---:|---:|---|---|
| config | +11.71 | -1 | architecture: -16.52, implementation: -7.61, object-hierarchy: -2.15, object-responsibility: -7.80, test-reliability: -3.37, test-structure: -10.31 | provisional |
| controller | -26.81 | -6 | architecture: -14.07, test-reliability: +2.32, test-structure: -9.53 | provisional |
| delivery | -27.14 | -1 | architecture: -29.12, test-reliability: +0.97, test-structure: -2.73 | provisional |
| gateway | +8.32 | +7 | architecture: -13.79, implementation: +0.14, object-hierarchy: -4.43, object-responsibility: -4.98, test-reliability: -2.12, test-structure: -15.44 | provisional |
| install | +18.18 | +5 | architecture: -27.00, implementation: +25.45, object-hierarchy: -9.20, object-responsibility: -18.92 | provisional |
| ledger | -5.85 | +1 | architecture: -23.22, implementation: +7.76, object-hierarchy: -4.25, object-responsibility: -5.82, test-reliability: -0.92, test-structure: -9.74 | provisional → scored |
| planner | -5.71 | +1 | architecture: -4.80, implementation: -7.42, object-hierarchy: +0.06, object-responsibility: -4.89, test-reliability: -6.48, test-structure: -9.33 | provisional |
| quality | -3.60 | +3 | architecture: -12.42, implementation: -272.94, object-hierarchy: +2.57, object-responsibility: -212.77, test-reliability: +4.08, test-structure: -4.86 | provisional |
| root | +50.41 | +4 | architecture: -61.76, implementation: -68.63 | provisional |
| runner | +3.43 | +1 | architecture: -83.94, test-reliability: -22.73, test-structure: -28.24 | provisional |
| sofa | -38.18 | -8 | architecture: -7.35, implementation: +3.32, object-hierarchy: -1.29, object-responsibility: -0.76 | provisional |
| store | -38.89 | -7 | architecture: -1.41, implementation: +8.44, object-hierarchy: -3.90, object-responsibility: +9.89, test-reliability: +43.02, test-structure: +2.54 | provisional |
| tests | -5.92 | +1 | architecture: -9.35, test-reliability: -1.87, test-structure: -4.70 | provisional |

### Scan coverage issues
- `sofa` / object-hierarchy: QualityError: quality model did not return valid JSON: Invalid control character at: line 1 column 4 (char 3)

## Trends

Not enough comparable snapshots for a trend yet (2/3).

