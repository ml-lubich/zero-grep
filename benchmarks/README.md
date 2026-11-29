# Benchmarks

![Warm search latency chart](latest.svg)

Measured on Apple M3 Max (macOS-15.5-arm64-arm-64bit), 97,398 tracked files / 1.68 GB, Linux kernel commit `ebb7a8dc1e74c705daffe11c2faf38ec2628f838`. Release builds; warm page cache and warm indexes; 9 alternating runs; median wall time. The harness checks normalized output hashes across all compared tools before timing.

| Pattern | zero-grep | ripgrep | instant-grep | zg vs rg | zg vs instant-grep |
|---|---:|---:|---:|---:|---:|
| `ACPI_COMPANION` | 133.6 ms | 4,850.2 ms | 187.0 ms | 36.30× | 1.40× faster |
| `MODULE_DEVICE_TABLE` | 529.8 ms | 4,932.4 ms | 544.6 ms | 9.31× | 1.03× faster |
| `static\s+int\s+\w+_probe\(` | 664.6 ms | 5,000.9 ms | not measured | 7.52× | not measured |
| `return` | 2,392.0 ms | 4,666.0 ms | 2,366.1 ms | 1.95× | 1.01× slower |

On this corpus, zg beats instant-grep for the two selective literal queries and is essentially tied on the broad `return` query (about 1% slower). Results are hardware and corpus specific; use the included script to reproduce.

Run: `python3 scripts/bench.py 'ACPI_COMPANION' /path/to/linux --instant-grep /path/to/instant-grep --zg target/release/zg --json /tmp/result.json`.
