# Benchmarks

![Warm indexed search benchmark](latest.svg)

Measured on **Apple M3 Max** (macOS-15.5-arm64-arm-64bit) against Linux kernel commit `ebb7a8dc1e74c705daffe11c2faf38ec2628f838`: 97,398 tracked files, 1.68 GB. Each case uses release binaries, warm indexes and page cache, 9 alternating runs, and an exact normalized output-hash check.

| Pattern | Output lines | zg | ripgrep | instant-grep | zg vs rg | zg vs instant-grep |
|---|---:|---:|---:|---:|---:|---:|
| `ACPI_COMPANION` | 416 | 165.6 ms | 5,114.6 ms | 246.9 ms | 30.89× | 1.49× faster |
| `devm_kzalloc` | 9,351 | 332.4 ms | 5,081.3 ms | 471.6 ms | 15.29× | 1.42× faster |
| `MODULE_DEVICE_TABLE` | 10,289 | 441.8 ms | 5,254.4 ms | 548.7 ms | 11.89× | 1.24× faster |
| `ZXQ_NOT_A_REAL_SYMBOL_917263` | 0 | 179.8 ms | 5,284.3 ms | 210.9 ms | 29.40× | 1.17× faster |
| `PCI_DEVICE` | 13,908 | 176.2 ms | 5,299.8 ms | 236.4 ms | 30.09× | 1.34× faster |
| `static\s+int\s+\w+_probe\(` | 10,582 | 726.8 ms | 5,088.4 ms | not measured | 7.00× | not measured |
| `return` | 1,320,739 | 3,179.6 ms | 5,474.4 ms | 3,284.9 ms | 1.72× | 1.03× faster |

### One first search after rebuilding the index

This single measurement includes the forced index rebuild **and** the first quiet search; it is not an index-build-only benchmark or a nine-run median.

| zg | instant-grep |
|---:|---:|
| 17,784 ms | 17,098 ms |

Tool versions: zero-grep: `zero-grep 0.1.2`, ripgrep: `ripgrep 16.0.0`, instant-grep: `source 5691129`.

zg benefits most when its index can rule out most files. On the broad `return` query, zg's median latency was 3.2% lower than instant-grep, with overlapping middle-50% ranges. These are machine- and corpus-specific measurements, not a universal speed guarantee.

The reference is [instant-grep-rs](https://github.com/HP2706/instant-grep-rs), an independent open-source implementation of the trigram-indexed search approach described in Cursor's fast search write-up. This benchmark does not compare Cursor's hosted product.

Reproduce a warm search with: `python3 scripts/bench.py 'ACPI_COMPANION' /path/to/linux --reuse-index --instant-grep /path/to/instant-grep --zg target/release/zg --json /tmp/result.json`.
