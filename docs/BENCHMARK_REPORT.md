# Performance Benchmark Report – AI Workforce Hub

Measured locally on Windows using Python 3.11 + Polars vectorized deterministic cleaning pipeline (0 AI API calls required for deterministic cleaning).

| Dataset Size | Elapsed (s) | Throughput (records/s) | Memory Before (MB) | Memory After (MB) | Delta (MB) | AI Requests |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 2.8554 | 350.2 | 34.27 | 38.96 | 4.69 | 0 |
| 10,000 | 0.0986 | 101,405.7 | 38.94 | 42.98 | 4.05 | 0 |
| 100,000 | 1.0828 | 92,349.0 | 42.98 | 62.7 | 19.71 | 0 |
| 1,000,000 | 9.2799 | 107,759.7 | 61.01 | 245.15 | 184.14 | 0 |
