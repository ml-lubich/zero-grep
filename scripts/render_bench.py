#!/usr/bin/env python3
"""Render checked benchmark JSON as a GitHub-friendly SVG and Markdown report."""
import html
import json
import math
import statistics
from pathlib import Path

root = Path(__file__).resolve().parents[1]
results = sorted((root / "benchmarks/results").glob("linux-*.json"))
if not results:
    raise SystemExit("no linux benchmark result JSON files found")
data = [json.loads(path.read_text()) for path in results]
first = data[0]
corpus = first["corpus"]
cpu = html.escape(first["machine"]["cpu"])
colors = {"zero-grep": "#53e0b2", "ripgrep": "#98a7b8", "instant-grep": "#bc9bff"}
series = list(colors.items())
ratios_rg = [(item["median_ms"]["ripgrep"] / item["median_ms"]["zero-grep"], item) for item in data]
ratios_instant = [
    (item["median_ms"]["instant-grep"] / item["median_ms"]["zero-grep"], item)
    for item in data
    if "instant-grep" in item["median_ms"]
]
best_rg = max(ratios_rg, key=lambda x: x[0])[0]
best_instant = max(ratios_instant, key=lambda x: x[0])[0]

width, left, top = 1120, 252, 214
group_h, bar_h, gap = 89, 12, 5
plot_w = width - left - 126
chart_h = top + group_h * len(data) + 146
svg = [
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {chart_h}" role="img" aria-labelledby="title desc">',
    '<title id="title">Indexed code search benchmark</title>',
    f'<desc id="desc">Warm search latency on {corpus["files"]:,} files and {corpus["bytes"] / 1e9:.2f} gigabytes from Linux kernel commit {corpus["commit"]}, on {cpu}. Nine alternating runs; output parity checked.</desc>',
    '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#111923"/><stop offset="1" stop-color="#172634"/></linearGradient><linearGradient id="zg" x1="0" x2="1"><stop stop-color="#35bd9a"/><stop offset="1" stop-color="#80f2cb"/></linearGradient></defs>',
    '<rect width="100%" height="100%" rx="24" fill="url(#bg)"/>',
    '<circle cx="1036" cy="58" r="86" fill="#53e0b2" opacity=".06"/>',
    '<text x="36" y="48" fill="#8bf0ce" font-family="ui-monospace,monospace" font-size="12" letter-spacing="2">ZERO-GREP  /  BENCHMARKS</text>',
    '<text x="36" y="90" fill="#f4f8fb" font-family="system-ui,sans-serif" font-size="32" font-weight="750">Search the Linux kernel. Skip the cold files.</text>',
    f'<text x="36" y="119" fill="#a9b8c7" font-family="system-ui,sans-serif" font-size="14">Warm indexed searches · {corpus["files"]:,} tracked files · {corpus["bytes"] / 1e9:.2f} GB · {cpu}</text>',
]

cards = [
    (36, f"{best_rg:.1f}×", "best query vs ripgrep", "#53e0b2"),
    (392, f"{best_instant:.2f}×", "best query vs instant-grep", "#bc9bff"),
    (748, f"{sum(item.get('outputs_match', False) for item in data)}/{len(data)}", "queries with identical normalized output", "#83b8ff"),
]
for x, value, caption, color in cards:
    svg.append(f'<rect x="{x}" y="142" width="332" height="58" rx="14" fill="#202d3a" stroke="#314251"/>')
    svg.append(f'<text x="{x+16}" y="179" fill="{color}" font-family="system-ui,sans-serif" font-size="25" font-weight="750">{html.escape(value)}</text>')
    svg.append(f'<text x="{x+104}" y="176" fill="#d2dce5" font-family="system-ui,sans-serif" font-size="11">{html.escape(caption)}</text>')

ticks = (1, 10, 100, 1000, 10000)
for tick in ticks:
    x = left + math.log10(tick) / 4 * plot_w
    svg.append(f'<line x1="{x:.1f}" y1="{top-15}" x2="{x:.1f}" y2="{chart_h-94}" stroke="#2b3946"/>')
    svg.append(f'<text x="{x:.1f}" y="{top-22}" text-anchor="middle" fill="#9babb9" font-family="system-ui,sans-serif" font-size="11">{tick:,} ms</text>')

for row, item in enumerate(data):
    y = top + row * group_h
    pattern = html.escape(item["pattern"])
    svg.append(f'<text x="36" y="{y+16}" fill="#f0f4f7" font-family="ui-monospace,monospace" font-size="13">{pattern}</text>')
    samples = item.get("samples_ms", {})
    for col, (name, color) in enumerate(series):
        value = item["median_ms"].get(name)
        if value is None:
            continue
        yy = y + 25 + col * (bar_h + gap)
        q1, q3 = item.get("sample_iqr_ms", {}).get(name, [value, value])
        if name in samples and len(samples[name]) >= 2:
            q1, q3 = statistics.quantiles(samples[name], n=4, method="inclusive")[0::2]
        x1 = left + math.log10(max(q1, 1)) / 4 * plot_w
        x3 = left + math.log10(max(q3, 1)) / 4 * plot_w
        xm = left + math.log10(max(value, 1)) / 4 * plot_w
        svg.append(f'<text x="36" y="{yy+10}" fill="{color}" font-family="system-ui,sans-serif" font-size="10">{html.escape(name)}</text>')
        svg.append(f'<line x1="{x1:.1f}" y1="{yy+bar_h/2}" x2="{x3:.1f}" y2="{yy+bar_h/2}" stroke="{color}" stroke-width="5" stroke-linecap="round" opacity=".36"/>')
        svg.append(f'<rect x="{left}" y="{yy}" width="{max(xm-left, 2):.1f}" height="{bar_h}" rx="6" fill="url(#zg)" opacity="{1 if name == "zero-grep" else .82}"' + ('' if name == "zero-grep" else f' style="fill:{color}"') + '/>')
        svg.append(f'<line x1="{xm:.1f}" y1="{yy-1}" x2="{xm:.1f}" y2="{yy+bar_h+1}" stroke="#f4f8fb" stroke-width="1.5"/>')
        svg.append(f'<text x="{min(xm+8, width-103):.1f}" y="{yy+10}" fill="#edf2f6" font-family="ui-monospace,monospace" font-size="10">{value:,.1f} ms</text>')

legend_y = top + group_h * len(data) + 15
for i, (name, color) in enumerate(series):
    x = 36 + i * 188
    svg.append(f'<circle cx="{x+5}" cy="{legend_y}" r="5" fill="{color}"/>')
    svg.append(f'<text x="{x+16}" y="{legend_y+4}" fill="#c9d4de" font-family="system-ui,sans-serif" font-size="11">{html.escape(name)}</text>')
svg.append(f'<text x="36" y="{legend_y+34}" fill="#9babb9" font-family="system-ui,sans-serif" font-size="11">Median of 9 alternating release runs; whisker shows the middle 50% of samples. Warm index and page cache.</text>')
svg.append(f'<text x="36" y="{legend_y+54}" fill="#9babb9" font-family="system-ui,sans-serif" font-size="11">All plotted queries had identical normalized output. Selective queries benefit most; broad terms approach a full scan.</text>')
first_search = next((item for item in data if item.get("index_build_and_first_search_ms")), None)
if first_search:
    vals = first_search["index_build_and_first_search_ms"]
    svg.append(f'<text x="36" y="{legend_y+74}" fill="#8bf0ce" font-family="system-ui,sans-serif" font-size="11">One rebuild + first search: zg {vals["zero-grep"] / 1000:.1f}s · instant-grep {vals["instant-grep"] / 1000:.1f}s</text>')
svg.append('</svg>')
(root / "benchmarks/latest.svg").write_text("\n".join(svg) + "\n")

versions = first.get("tool_versions", {})
lines = [
    "# Benchmarks",
    "",
    "![Warm indexed search benchmark](latest.svg)",
    "",
    f"Measured on **{cpu}** ({first['machine']['os']}) against Linux kernel commit `{corpus['commit']}`: {corpus['files']:,} tracked files, {corpus['bytes'] / 1e9:.2f} GB. Each case uses release binaries, warm indexes and page cache, 9 alternating runs, and an exact normalized output-hash check.",
    "",
    "| Pattern | Output lines | zg | ripgrep | instant-grep | zg vs rg | zg vs instant-grep |",
    "|---|---:|---:|---:|---:|---:|---:|",
]
for item in data:
    times = item["median_ms"]
    zg = times["zero-grep"]
    rg = times["ripgrep"]
    instant = times.get("instant-grep")
    instant_text = f"{instant:,.1f} ms" if instant is not None else "not measured"
    instant_ratio = instant / zg if instant is not None else None
    instant_speed = (
        f"{instant_ratio:.2f}× faster"
        if instant_ratio is not None and instant_ratio >= 1
        else f"{1 / instant_ratio:.2f}× slower" if instant_ratio is not None else "not measured"
    )
    matches = item.get("output_lines")
    matches_text = f"{matches:,}" if matches is not None else "—"
    lines.append(
        f"| `{item['pattern']}` | {matches_text} | {zg:,.1f} ms | {rg:,.1f} ms | {instant_text} | {rg / zg:.2f}× | {instant_speed} |"
    )

if first_search:
    vals = first_search["index_build_and_first_search_ms"]
    lines += [
        "",
        "### One first search after rebuilding the index",
        "",
        "This single measurement includes the forced index rebuild **and** the first quiet search; it is not an index-build-only benchmark or a nine-run median.",
        "",
        f"| zg | instant-grep |",
        f"|---:|---:|",
        f"| {vals['zero-grep']:,.0f} ms | {vals['instant-grep']:,.0f} ms |",
    ]

version_text = ", ".join(f"{name}: `{version}`" for name, version in versions.items())
if version_text:
    lines += ["", f"Tool versions: {version_text}."]
broad = next((item for item in data if item["pattern"] == "return"), None)
if broad and "instant-grep" in broad["median_ms"]:
    zg_time = broad["median_ms"]["zero-grep"]
    instant_time = broad["median_ms"]["instant-grep"]
    edge = "lower" if zg_time < instant_time else "higher"
    percent = abs(instant_time - zg_time) / instant_time * 100
    ranges = []
    for tool in ("zero-grep", "instant-grep"):
        samples = broad.get("samples_ms", {}).get(tool, [])
        if len(samples) >= 2:
            ranges.append(statistics.quantiles(samples, n=4, method="inclusive")[0::2])
    overlaps = len(ranges) == 2 and max(r[0] for r in ranges) <= min(r[1] for r in ranges)
    spread = ", with overlapping middle-50% ranges" if overlaps else ""
    broad_text = f"On the broad `return` query, zg's median latency was {percent:.1f}% {edge} than instant-grep{spread}."
else:
    broad_text = "Broad terms approach a full scan, so the index offers less benefit."
lines += [
    "",
    f"zg benefits most when its index can rule out most files. {broad_text} These are machine- and corpus-specific measurements, not a universal speed guarantee.",
    "",
    "The reference is [instant-grep-rs](https://github.com/HP2706/instant-grep-rs), an independent open-source implementation of the trigram-indexed search approach described in Cursor's fast search write-up. This benchmark does not compare Cursor's hosted product.",
    "",
    "Reproduce a warm search with: `python3 scripts/bench.py 'ACPI_COMPANION' /path/to/linux --reuse-index --instant-grep /path/to/instant-grep --zg target/release/zg --json /tmp/result.json`.",
]
(root / "benchmarks/README.md").write_text("\n".join(lines) + "\n")
