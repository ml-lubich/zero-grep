#!/usr/bin/env python3
"""Alternating, output-checked wall-time comparison on one pinned corpus."""
import argparse
import hashlib
import heapq
import json
import os
import platform
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("pattern")
p.add_argument("path", type=Path)
p.add_argument("--runs", type=int, default=9)
p.add_argument("--zg", type=Path, help="zg binary to benchmark (defaults to PATH)")
p.add_argument("--instant-grep", type=Path)
p.add_argument("--json", type=Path, help="write measurements to this file")
p.add_argument("--reuse-index", action="store_true", help="use existing indexes; report no build time")
a = p.parse_args()
if a.runs < 2:
    p.error("--runs must be at least 2")
root = a.path.resolve()
zg = str(a.zg.resolve()) if a.zg else "zg"
tools = {"zero-grep": [zg, a.pattern, str(root)], "ripgrep": ["rg", "-n", a.pattern, str(root)]}
if a.instant_grep:
    tools["instant-grep"] = [str(a.instant_grep), "-n", a.pattern, str(root)]

# Collect corpus size from tracked Git files when available; otherwise count visible files.
tracked = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True)
if tracked.returncode == 0:
    paths = [root / os.fsdecode(item) for item in tracked.stdout.split(b"\0") if item]
else:
    paths = [f for f in root.rglob("*") if f.is_file() and ".git" not in f.parts and ".zero-grep" not in f.parts]
corpus = {"files": len(paths), "bytes": sum(f.stat().st_size for f in paths if f.is_file())}

def run(cmd):
    start = time.perf_counter()
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if result.returncode not in (0, 1):
        raise SystemExit(f"command failed ({result.returncode}): {cmd[0]}")
    return (time.perf_counter() - start) * 1000, result

index_build_and_first_search_ms = {}
if not a.reuse_index:
    if "zero-grep" in tools:
        index_build_and_first_search_ms["zero-grep"] = run([zg, "--index", "-q", a.pattern, str(root)])[0]
    if "instant-grep" in tools:
        index_build_and_first_search_ms["instant-grep"] = run([str(a.instant_grep), "--index", "-q", a.pattern, str(root)])[0]

def output_digest(cmd):
    with tempfile.TemporaryFile() as output:
        proc = subprocess.run(cmd, stdout=output, stderr=subprocess.DEVNULL)
        if proc.returncode not in (0, 1):
            raise SystemExit(f"search failed: {cmd[0]}")
        output.seek(0)
        chunks = []
        lines = []
        for line in output:
            line = line.rstrip(b"\r\n")
            if line.strip():
                lines.append(line)
            if len(lines) == 50_000:
                chunks.append(write_sorted_chunk(lines))
                lines = []
        if lines:
            chunks.append(write_sorted_chunk(lines))
    digest = hashlib.sha256()
    output_lines = 0
    for line in heapq.merge(*(read_chunk(chunk) for chunk in chunks)):
        digest.update(line)
        output_lines += 1
    for chunk in chunks:
        chunk.close()
    return digest.hexdigest(), output_lines

def write_sorted_chunk(lines):
    chunk = tempfile.TemporaryFile()
    for line in sorted(lines):
        chunk.write(line + b"\n")
    chunk.seek(0)
    return chunk

def read_chunk(chunk):
    chunk.seek(0)
    return chunk

digests = {}
output_lines = {}
for name, cmd in tools.items():
    digests[name], output_lines[name] = output_digest(cmd)
if len(set(digests.values())) > 1 or len(set(output_lines.values())) > 1:
    raise SystemExit("output mismatch; refusing to compare timings")

times = {name: [] for name in tools}
for i in range(a.runs):
    order = list(tools) if i % 2 == 0 else list(reversed(tools))
    for name in order:
        start = time.perf_counter()
        proc = subprocess.run(tools[name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if proc.returncode not in (0, 1):
            raise SystemExit(f"search failed: {tools[name][0]}")
        elapsed = (time.perf_counter() - start) * 1000
        times[name].append(round(elapsed, 3))

def tool_version(name, cmd):
    if name == "instant-grep":
        repo = subprocess.run(
            ["git", "-C", str(Path(cmd[0]).resolve().parent), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
        )
        if repo.returncode == 0:
            return f"source {repo.stdout.strip()}"
    try:
        result = subprocess.run([cmd[0], "--version"], capture_output=True, text=True)
    except OSError:
        return "unknown"
    return result.stdout.splitlines()[0] if result.returncode == 0 and result.stdout else "unknown"

cpu_name = platform.processor() or platform.machine()
memory_gb = None
if platform.system() == "Darwin" and shutil.which("sysctl"):
    cpu_raw = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
    memory_raw = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip()
    cpu_name = cpu_raw or cpu_name
    memory_gb = round(int(memory_raw) / (1024**3), 1) if memory_raw.isdigit() else None
versions = {name: tool_version(name, cmd) for name, cmd in tools.items()}
result = {
    "pattern": a.pattern,
    "corpus": {
        "name": root.name,
        "commit": subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() or "unversioned",
        **corpus,
    },
    "machine": {
        "os": platform.platform(),
        "cpu": cpu_name,
        "memory_gb": memory_gb,
    },
    "tool_versions": versions,
    "runs": a.runs,
    "index_build_and_first_search_ms": index_build_and_first_search_ms,
    "median_ms": {name: round(statistics.median(values), 3) for name, values in times.items()},
    "sample_iqr_ms": {
        name: [round(value, 3) for value in statistics.quantiles(values, n=4, method="inclusive")][::2]
        for name, values in times.items()
    },
    "samples_ms": times,
    "output_lines": output_lines["zero-grep"],
    "outputs_match": True,
    "output_sha256": next(iter(digests.values())),
}
print(json.dumps(result, indent=2))
if a.json:
    a.json.write_text(json.dumps(result, indent=2) + "\n")
