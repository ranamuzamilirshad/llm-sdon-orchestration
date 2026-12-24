# Fiber-event test (3 runs, every span)

Cut commands recognised: 12/12, repair commands recognised: 12/12

| Case | Passed | Total | Rate |
|---|---|---|---|
| bronze_fail | 3 | 3 | 1.000 |
| gold_switch | 6 | 6 | 1.000 |
| not_affected | 21 | 21 | 1.000 |
| protection_only | 18 | 18 | 1.000 |
| silver_reroute | 12 | 12 | 1.000 |

Cut command time (ms): {'n': 12, 'mean': 90.41, 'median': 81.62, 'p95': 168.81, 'max': 175.73}
Repair command time (ms): {'n': 12, 'mean': 70.55, 'median': 59.55, 'p95': 118.66, 'max': 132.82}

## Impairment sweep (run 1)

| Penalty dB | OSNR before | OSNR degraded | BER | Status | Health | Active alarms | OSNR after clear |
|---|---|---|---|---|---|---|---|
| 5 | 41.95 | 36.95 | < 1.00e-15 | UP | GOOD | 0 | 41.95 |
| 10 | 41.95 | 31.95 | < 1.00e-15 | UP | GOOD | 0 | 41.95 |
| 12 | 41.95 | 29.95 | < 1.00e-15 | UP | GOOD | 0 | 41.95 |
| 15 | 41.95 | 26.95 | < 1.00e-15 | UP | GOOD | 0 | 41.95 |
| 20 | 41.95 | 21.95 | 2.60e-15 | UP | GOOD | 0 | 41.95 |
| 25 | 41.95 | 16.95 | 5.44e-06 | UP | GOOD | 2 | 41.95 |
| 30 | 41.95 | 11.95 | 6.69e-03 | DOWN | POOR | 2 | 41.95 |
