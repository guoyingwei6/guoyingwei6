#!/usr/bin/env python3
"""Generate dark/light adaptive IGV Genome Browser & Sequencing QC SVGs.

Uses only the Python 3.12 standard library so it runs cleanly in both local
environments (via `gh api graphql`) and GitHub Actions (via `GITHUB_TOKEN`).
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

USERNAME = "guoyingwei6"
REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "assets"

EXCLUDED_LANG_REPOS = {
    "bioinfomatics",
    "picbed",
    "fileshare",
    "fund-monitor",
    "bili-dyh-monitor",
    "guoyingwei6",
}
EXCLUDED_LANGUAGES = {"HTML"}

MONTH_NAMES = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0d1117",
        "header_bg": "#161b22",
        "tile_bg": "#161b22",
        "track_bg": "#161b22",
        "track_band": "#21262d",
        "pill_bg": "#21262d",
        "border": "#30363d",
        "border_subtle": "#21262d",
        "text": "#e6edf3",
        "text_muted": "#8b949e",
        "text_faint": "#6e7681",
        "chr1": "#3fb950",
        "chr1_soft": "#163522",
        "chr2": "#58a6ff",
        "chr2_soft": "#132c47",
        "chr3": "#d29922",
        "chr3_soft": "#3a290c",
        "cov_start": "#3fb950",
        "cov_end": "#58a6ff",
        "cov_bar_idle": "#21262d",
        "peak_ring": "#0d1117",
        "other_lang": "#6e7681",
    },
    "light": {
        "bg": "#fafaf9",
        "header_bg": "#f3f4f6",
        "tile_bg": "#ffffff",
        "track_bg": "#eceef1",
        "track_band": "#dfe3e8",
        "pill_bg": "#e5e7eb",
        "border": "#d1d5db",
        "border_subtle": "#e5e7eb",
        "text": "#1f2328",
        "text_muted": "#57606a",
        "text_faint": "#6e7781",
        "chr1": "#15803d",
        "chr1_soft": "#dcfce7",
        "chr2": "#0369a1",
        "chr2_soft": "#e0f2fe",
        "chr3": "#b45309",
        "chr3_soft": "#fef3c7",
        "cov_start": "#15803d",
        "cov_end": "#0d9488",
        "cov_bar_idle": "#e5e7eb",
        "peak_ring": "#fafaf9",
        "other_lang": "#9ca3af",
    },
}

LIGHT_LANG_COLOR_OVERRIDES = {
    "JavaScript": "#ca8a04",
    "Shell": "#4d7c0f",
    "Python": "#1d4ed8",
    "TypeScript": "#0891b2",
    "CSS": "#7c3aed",
    "Astro": "#ea580c",
    "Swift": "#dc2626",
}

DARK_LANG_COLOR_OVERRIDES = {
    "Python": "#4b8bbe",
    "TypeScript": "#39c5cf",
    "JavaScript": "#e3b341",
    "CSS": "#a371f7",
    "Shell": "#3fb950",
    "Astro": "#ff7b72",
    "Swift": "#f0883e",
}

# Pre-verified non-overlapping genomic ideogram coordinates (track x=170..876).
TRACKS: list[dict[str, Any]] = [
    {
        "id": "chr1",
        "subtitle": "AI Workflows",
        "color_key": "chr1",
        "bar_y": 80,
        "label_y": 107,
        "loci": [
            {"label": "scientific-research-skills", "x0": 185, "x1": 430},
            {"label": "paper-podcast", "x0": 480, "x1": 655},
            {"label": "PaperAlert", "x0": 710, "x1": 845},
        ],
    },
    {
        "id": "chr2",
        "subtitle": "Edge & PKM",
        "color_key": "chr2",
        "bar_y": 130,
        "label_y": 157,
        "loci": [
            {"label": "meno", "x0": 180, "x1": 235},
            {"label": "share-note-cf", "x0": 265, "x1": 365},
            {"label": "Xyz2Notion", "x0": 405, "x1": 495},
            {"label": "code-scroll", "x0": 540, "x1": 645},
            {"label": "codex-colors", "x0": 695, "x1": 840},
        ],
    },
    {
        "id": "chr3",
        "subtitle": "Net Routing",
        "color_key": "chr3",
        "bar_y": 180,
        "label_y": 207,
        "loci": [
            {"label": "clash-academic-rules", "x0": 190, "x1": 410},
            {"label": "shadowrocket-lazy-custom", "x0": 460, "x1": 670},
            {"label": "doh-ios-profile", "x0": 720, "x1": 855},
        ],
    },
]

MONO_FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
SANS_FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"


def fetch_github_data(username: str = USERNAME) -> dict[str, Any]:
    """Fetch public repositories and contribution calendar from GitHub GraphQL."""
    token = os.environ.get("PROFILE_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        payload = json.dumps(
            {"query": QUERY, "variables": {"login": username}}
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "guoyingwei6-genome-generator",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    else:
        proc = subprocess.run(
            ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"login={username}"],
            check=True,
            capture_output=True,
            text=True,
        )
        body = json.loads(proc.stdout)

    if body.get("errors"):
        raise RuntimeError(f"GitHub GraphQL returned errors: {body['errors']}")
    user = body.get("data", {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub GraphQL returned no user data for '{username}'.")
    return user


def _round_percentages_to_100(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Assign 1-decimal percentages summing to exactly 100.0%."""
    total_size = sum(item["size"] for item in items)
    if total_size <= 0:
        return []
    raw_tenths = [item["size"] * 1000.0 / total_size for item in items]
    floored = [int(v) for v in raw_tenths]
    remainder = 1000 - sum(floored)
    order = sorted(range(len(items)), key=lambda i: raw_tenths[i] - floored[i], reverse=True)
    for idx in order[:remainder]:
        floored[idx] += 1
    out = []
    for item, tenths in zip(items, floored):
        out.append({**item, "pct": tenths / 10.0})
    return out


def compute_metrics(raw_user: dict[str, Any]) -> dict[str, Any]:
    """Derive deterministic coverage, activity, and code-language metrics."""
    repos_conn = raw_user["repositories"]
    public_original_repos = int(repos_conn["totalCount"])
    calendar = raw_user["contributionsCollection"]["contributionCalendar"]
    all_weeks = calendar["weeks"]
    if not all_weeks:
        raise RuntimeError("Contribution calendar contains no weeks.")

    weeks_52 = all_weeks[-52:]
    weekly_totals: list[int] = []
    last_active_date = ""
    latest_date = ""
    month_ticks: list[tuple[int, str]] = []
    prev_month = ""
    last_tick_idx = -10

    for idx, week in enumerate(weeks_52):
        days = week.get("contributionDays", [])
        week_sum = 0
        for day in days:
            count = int(day["contributionCount"])
            date_str = str(day["date"])
            week_sum += count
            if date_str > latest_date:
                latest_date = date_str
            if count > 0 and date_str > last_active_date:
                last_active_date = date_str
        weekly_totals.append(week_sum)

        if days:
            # Prefer a day that starts a new month inside the week, else first day.
            ym = str(days[0]["date"])[:7]
            for d in days:
                ds = str(d["date"])
                if ds.endswith("-01"):
                    ym = ds[:7]
                    break
            if ym != prev_month:
                prev_month = ym
                if idx - last_tick_idx >= 3 and idx <= len(weeks_52) - 3:
                    month_num = int(ym.split("-")[1])
                    month_ticks.append((idx, MONTH_NAMES[month_num - 1]))
                    last_tick_idx = idx

    if not last_active_date:
        last_active_date = latest_date

    total_contributions = int(calendar["totalContributions"])
    peak_week = max(weekly_totals)
    peak_idx = weekly_totals.index(peak_week)
    mean_week = sum(weekly_totals) / len(weekly_totals)
    active_weeks = sum(1 for c in weekly_totals if c > 0)

    # Aggregate language bytes excluding non-code/excluded repos and raw HTML.
    lang_totals: dict[str, dict[str, Any]] = {}
    for repo in repos_conn.get("nodes", []):
        if repo.get("name") in EXCLUDED_LANG_REPOS:
            continue
        for edge in repo.get("languages", {}).get("edges", []):
            size = int(edge["size"])
            node = edge["node"]
            name = str(node["name"])
            if name in EXCLUDED_LANGUAGES or size <= 0:
                continue
            if name not in lang_totals:
                lang_totals[name] = {
                    "name": name,
                    "size": 0,
                    "color": node.get("color") or "#8b949e",
                }
            lang_totals[name]["size"] += size

    sorted_langs = sorted(lang_totals.values(), key=lambda x: x["size"], reverse=True)
    grand_total = sum(x["size"] for x in sorted_langs)
    top_langs = sorted_langs[:5]
    remainder_size = sum(x["size"] for x in sorted_langs[5:])
    if grand_total > 0 and (remainder_size / grand_total) > 0.005:
        top_langs.append({"name": "Other", "size": remainder_size, "color": ""})
    languages = _round_percentages_to_100(top_langs)

    return {
        "public_original_repos": public_original_repos,
        "total_contributions": total_contributions,
        "weekly_totals": weekly_totals,
        "num_weeks": len(weekly_totals),
        "peak_week": peak_week,
        "peak_idx": peak_idx,
        "mean_week": mean_week,
        "active_weeks": active_weeks,
        "last_active_date": last_active_date,
        "month_ticks": month_ticks,
        "languages": languages,
    }


def _lang_color(lang: dict[str, Any], theme_name: str) -> str:
    name = lang["name"]
    if name == "Other":
        return THEMES[theme_name]["other_lang"]
    overrides = (
        DARK_LANG_COLOR_OVERRIDES if theme_name == "dark" else LIGHT_LANG_COLOR_OVERRIDES
    )
    return overrides.get(name, lang.get("color") or THEMES[theme_name]["other_lang"])


def render_genome_browser_svg(metrics: dict[str, Any], theme_name: str) -> str:
    """Render the IGV Genome Browser hero SVG for dark or light theme."""
    t = THEMES[theme_name]
    parts: list[str] = []

    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 364" width="900" height="364" role="img" '
        f'aria-label="IGV Genome Browser profile for {USERNAME}">'
    )
    parts.append("<defs>")
    parts.append(
        f'<linearGradient id="cov-bar-{theme_name}" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="{t["cov_start"]}"/>'
        f'<stop offset="100%" stop-color="{t["cov_end"]}"/>'
        f"</linearGradient>"
    )
    parts.append(
        f'<linearGradient id="cov-area-{theme_name}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{t["cov_start"]}" stop-opacity="0.22"/>'
        f'<stop offset="100%" stop-color="{t["cov_end"]}" stop-opacity="0.01"/>'
        f"</linearGradient>"
    )
    parts.append(
        f'<pattern id="cyto-{theme_name}" width="18" height="14" patternUnits="userSpaceOnUse">'
        f'<rect width="18" height="14" fill="{t["track_bg"]}"/>'
        f'<rect x="0" y="0" width="6" height="14" fill="{t["track_band"]}" opacity="0.65"/>'
        f'<rect x="11" y="0" width="2.5" height="14" fill="{t["track_band"]}" opacity="0.45"/>'
        f"</pattern>"
    )
    for track in TRACKS:
        by = track["bar_y"]
        parts.append(
            f'<clipPath id="clip-{track["id"]}-{theme_name}">'
            f'<rect x="170" y="{by}" width="706" height="14" rx="7"/>'
            f"</clipPath>"
        )
    parts.append("</defs>")

    parts.append(
        "<style>"
        f".mono {{ font-family: {MONO_FONT}; }}"
        f".sans {{ font-family: {SANS_FONT}; }}"
        "@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.38; } }"
        ".live-dot { animation: pulse 2.6s ease-in-out infinite; }"
        "@media (prefers-reduced-motion: reduce) { .live-dot { animation: none; } }"
        "</style>"
    )

    # Outer frame
    parts.append(
        f'<rect x="0.75" y="0.75" width="898.5" height="362.5" rx="12" '
        f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.2"/>'
    )

    # Header bar
    parts.append(
        f'<path d="M 1.2 12 A 10.8 10.8 0 0 1 12 1.2 L 888 1.2 A 10.8 10.8 0 0 1 898.8 12 L 898.8 46 L 1.2 46 Z" '
        f'fill="{t["header_bg"]}"/>'
    )
    parts.append(
        f'<line x1="1" y1="46" x2="899" y2="46" stroke="{t["border"]}" stroke-width="1"/>'
    )

    # Status dot + title + pill
    parts.append(
        f'<circle cx="24" cy="23.5" r="8" fill="{t["chr1"]}" opacity="0.16"/>'
        f'<circle cx="24" cy="23.5" r="4" fill="{t["chr1"]}" class="live-dot"/>'
    )
    parts.append(
        f'<text x="39" y="28" fill="{t["text"]}" font-size="14" font-weight="700" class="mono">'
        f"IGV://{escape(USERNAME)}</text>"
    )
    parts.append(
        f'<rect x="200" y="13.5" width="188" height="20" rx="10" '
        f'fill="{t["pill_bg"]}" stroke="{t["border"]}" stroke-width="0.8"/>'
    )
    parts.append(
        f'<text x="294" y="26.8" text-anchor="middle" fill="{t["text_muted"]}" '
        f'font-size="9.5" font-weight="500" class="mono">GRCh-Me · Beijing · 0 VPS</text>'
    )

    right_meta = (
        f'{metrics["total_contributions"]:,} contribs (52w) · last active {metrics["last_active_date"]}'
    )
    parts.append(
        f'<text x="880" y="27.5" text-anchor="end" fill="{t["text_muted"]}" '
        f'font-size="10.5" class="mono">{escape(right_meta)}</text>'
    )

    # Genomic coordinate ruler
    parts.append(
        f'<text x="20" y="63" fill="{t["text_faint"]}" font-size="9.5" font-weight="600" '
        f'letter-spacing="1.0" class="mono">LOCI TRACKS</text>'
    )
    parts.append(
        f'<line x1="170" y1="65" x2="876" y2="65" stroke="{t["border"]}" stroke-width="1"/>'
    )
    for step in range(5):
        mb = step * 25
        tx = 170 + (706 * step / 4.0)
        anchor = "start" if step == 0 else ("end" if step == 4 else "middle")
        parts.append(
            f'<line x1="{tx:.1f}" y1="61" x2="{tx:.1f}" y2="68" stroke="{t["text_faint"]}" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{tx:.1f}" y="58" text-anchor="{anchor}" fill="{t["text_faint"]}" '
            f'font-size="8.5" class="mono">{mb} Mb</text>'
        )

    # Chromosome ideogram tracks
    for track in TRACKS:
        cid = track["id"]
        color = t[track["color_key"]]
        soft = t[f'{track["color_key"]}_soft']
        by = track["bar_y"]
        ly = track["label_y"]

        # Subtle vertical grid alignment guides from ruler ticks behind track
        for step in (1, 2, 3):
            gx = 170 + (706 * step / 4.0)
            parts.append(
                f'<line x1="{gx:.1f}" y1="{by - 4}" x2="{gx:.1f}" y2="{by + 18}" '
                f'stroke="{t["border_subtle"]}" stroke-width="0.8" stroke-dasharray="2,3"/>'
            )

        # Left chromosome badge & subtitle
        parts.append(
            f'<rect x="20" y="{by - 3}" width="42" height="20" rx="5" '
            f'fill="{soft}" stroke="{color}" stroke-width="0.9" stroke-opacity="0.65"/>'
        )
        parts.append(
            f'<text x="41" y="{by + 10.5}" text-anchor="middle" fill="{color}" '
            f'font-size="10.5" font-weight="700" class="mono">{escape(cid)}</text>'
        )
        parts.append(
            f'<text x="70" y="{by + 10.5}" fill="{t["text"]}" font-size="11.5" '
            f'font-weight="600" class="sans">{escape(track["subtitle"])}</text>'
        )

        # Ideogram capsule bar + cyto hatch
        parts.append(
            f'<g clip-path="url(#clip-{cid}-{theme_name})">'
            f'<rect x="170" y="{by}" width="706" height="14" fill="url(#cyto-{theme_name})"/>'
        )
        for locus in track["loci"]:
            lx = locus["x0"]
            lw = locus["x1"] - locus["x0"]
            parts.append(
                f'<rect x="{lx}" y="{by}" width="{lw}" height="14" fill="{color}" opacity="0.88"/>'
            )
            # Crisp inner exon highlight stripe
            parts.append(
                f'<rect x="{lx}" y="{by}" width="{lw}" height="2.5" fill="#ffffff" opacity="0.22"/>'
            )
        parts.append("</g>")

        # Crisp capsule outline
        parts.append(
            f'<rect x="170" y="{by}" width="706" height="14" rx="7" '
            f'fill="none" stroke="{t["border"]}" stroke-width="1"/>'
        )

        # Locus ticks & labels below bar
        for locus in track["loci"]:
            cx = (locus["x0"] + locus["x1"]) / 2.0
            parts.append(
                f'<line x1="{cx:.1f}" y1="{by + 14}" x2="{cx:.1f}" y2="{by + 18}" '
                f'stroke="{color}" stroke-width="1" opacity="0.75"/>'
            )
            parts.append(
                f'<text x="{cx:.1f}" y="{ly}" text-anchor="middle" fill="{t["text_muted"]}" '
                f'font-size="9.5" class="mono">{escape(locus["label"])}</text>'
            )

    # Section divider before coverage track
    parts.append(
        f'<line x1="20" y1="226" x2="880" y2="226" stroke="{t["border"]}" stroke-width="1"/>'
    )

    # 52-week coverage track header
    parts.append(
        f'<text x="20" y="248" fill="{t["text_faint"]}" font-size="9.5" font-weight="600" '
        f'letter-spacing="1.0" class="mono">COVERAGE TRACK · 52-WEEK COMMIT DEPTH</text>'
    )
    cov_summary = (
        f'peak {metrics["peak_week"]}x/wk · mean {metrics["mean_week"]:.1f}x/wk · '
        f'active {metrics["active_weeks"]}/{metrics["num_weeks"]} wk'
    )
    parts.append(
        f'<text x="876" y="248" text-anchor="end" fill="{t["text_muted"]}" '
        f'font-size="10" class="mono">{escape(cov_summary)}</text>'
    )

    # Coverage chart geometry
    chart_x0 = 20.0
    chart_x1 = 876.0
    chart_w = chart_x1 - chart_x0
    baseline_y = 332.0
    top_y = 266.0
    max_h = baseline_y - top_y
    n_weeks = metrics["num_weeks"]
    slot_w = chart_w / max(n_weeks, 1)
    bar_w = 11.5
    scale_max = max(metrics["peak_week"], 1)

    # Guide lines at 100% peak, 50% peak, baseline
    mid_y = top_y + max_h / 2.0
    parts.append(
        f'<line x1="{chart_x0:.1f}" y1="{top_y:.1f}" x2="{chart_x1:.1f}" y2="{top_y:.1f}" '
        f'stroke="{t["border_subtle"]}" stroke-width="0.9" stroke-dasharray="3,4"/>'
    )
    parts.append(
        f'<line x1="{chart_x0:.1f}" y1="{mid_y:.1f}" x2="{chart_x1:.1f}" y2="{mid_y:.1f}" '
        f'stroke="{t["border_subtle"]}" stroke-width="0.9" stroke-dasharray="3,4"/>'
    )

    # Build area/line points along weekly bar tops
    pts: list[tuple[float, float]] = []
    bars_svg: list[str] = []
    peak_x = chart_x0
    peak_y = baseline_y

    for i, count in enumerate(metrics["weekly_totals"]):
        cx = chart_x0 + (i + 0.5) * slot_w
        bx = cx - bar_w / 2.0
        if count > 0:
            h = max((count / scale_max) * max_h, 3.0)
            by = baseline_y - h
            opacity = 0.42 + 0.52 * (count / scale_max)
            bars_svg.append(
                f'<rect x="{bx:.2f}" y="{by:.2f}" width="{bar_w:.1f}" height="{h:.2f}" rx="2" '
                f'fill="url(#cov-bar-{theme_name})" opacity="{opacity:.2f}"/>'
            )
            pts.append((cx, by))
        else:
            bars_svg.append(
                f'<rect x="{bx:.2f}" y="{baseline_y - 2:.2f}" width="{bar_w:.1f}" height="2" rx="1" '
                f'fill="{t["cov_bar_idle"]}"/>'
            )
            pts.append((cx, baseline_y))

        if i == metrics["peak_idx"]:
            peak_x = cx
            peak_y = baseline_y - ((count / scale_max) * max_h if count > 0 else 0.0)

    # Soft gradient area under polyline
    line_d = " ".join(
        f'{"M" if i == 0 else "L"} {x:.2f} {y:.2f}' for i, (x, y) in enumerate(pts)
    )
    area_d = (
        f"M {pts[0][0]:.2f} {baseline_y:.2f} "
        + " ".join(f"L {x:.2f} {y:.2f}" for x, y in pts)
        + f" L {pts[-1][0]:.2f} {baseline_y:.2f} Z"
    )
    parts.append(f'<path d="{area_d}" fill="url(#cov-area-{theme_name})"/>')
    parts.extend(bars_svg)
    parts.append(
        f'<path d="{line_d}" fill="none" stroke="url(#cov-bar-{theme_name})" '
        f'stroke-width="1.25" stroke-linejoin="round" opacity="0.85"/>'
    )

    # Baseline axis
    parts.append(
        f'<line x1="{chart_x0:.1f}" y1="{baseline_y:.1f}" x2="{chart_x1:.1f}" y2="{baseline_y:.1f}" '
        f'stroke="{t["border"]}" stroke-width="1"/>'
    )

    # Peak highlight dot & non-clipping callout label
    if metrics["peak_week"] > 0:
        parts.append(
            f'<circle cx="{peak_x:.2f}" cy="{peak_y:.2f}" r="5.5" fill="{t["peak_ring"]}" opacity="0.9"/>'
            f'<circle cx="{peak_x:.2f}" cy="{peak_y:.2f}" r="3.4" fill="{t["chr2"]}"/>'
        )
        callout_text = f'{metrics["peak_week"]}x'
        if peak_x < chart_x1 - 54:
            label_x = peak_x + 8.0
            anchor = "start"
        else:
            label_x = peak_x - 8.0
            anchor = "end"
        label_y = max(peak_y + 3.0, top_y + 3.0)
        parts.append(
            f'<text x="{label_x:.2f}" y="{label_y:.2f}" text-anchor="{anchor}" '
            f'fill="{t["text"]}" font-size="9.5" font-weight="700" class="mono">'
            f"{escape(callout_text)}</text>"
        )

    # Real month labels
    for tick_idx, month_label in metrics["month_ticks"]:
        tx = chart_x0 + (tick_idx + 0.5) * slot_w
        parts.append(
            f'<line x1="{tx:.2f}" y1="{baseline_y:.1f}" x2="{tx:.2f}" y2="{baseline_y + 3.5:.1f}" '
            f'stroke="{t["border"]}" stroke-width="0.9"/>'
        )
        parts.append(
            f'<text x="{tx:.2f}" y="348" text-anchor="middle" fill="{t["text_faint"]}" '
            f'font-size="9.5" class="mono">{escape(month_label)}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_sequencing_qc_svg(metrics: dict[str, Any], theme_name: str) -> str:
    """Render the Sequencing QC & Base Composition card SVG."""
    t = THEMES[theme_name]
    parts: list[str] = []

    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 136" width="900" height="136" role="img" '
        f'aria-label="Sequencing QC and language composition for {USERNAME}">'
    )
    parts.append("<defs>")
    parts.append(
        '<clipPath id="qc-bar-clip"><rect x="448" y="40" width="432" height="16" rx="8"/></clipPath>'
    )
    parts.append("</defs>")
    parts.append(
        "<style>"
        f".mono {{ font-family: {MONO_FONT}; }}"
        f".sans {{ font-family: {SANS_FONT}; }}"
        "</style>"
    )

    # Outer card
    parts.append(
        f'<rect x="0.75" y="0.75" width="898.5" height="134.5" rx="12" '
        f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.2"/>'
    )

    # Left panel: 3 live metric tiles
    parts.append(
        f'<text x="20" y="26" fill="{t["text_faint"]}" font-size="9.5" font-weight="600" '
        f'letter-spacing="1.0" class="mono">SEQUENCING QC · LIVE GITHUB TELEMETRY</text>'
    )

    tiles = [
        (
            "52W DEPTH",
            f'{metrics["total_contributions"]:,}',
            "contributions",
            t["chr1"],
        ),
        (
            "ACTIVE SPAN",
            f'{metrics["active_weeks"]}/{metrics["num_weeks"]}',
            f'wk · peak {metrics["peak_week"]}/wk',
            t["chr2"],
        ),
        (
            "PUBLIC LOCI",
            f'{metrics["public_original_repos"]}',
            "original repos",
            t["chr3"],
        ),
    ]
    tile_w = 124
    tile_gap = 10
    for i, (eyebrow, value, caption, accent) in enumerate(tiles):
        tx = 20 + i * (tile_w + tile_gap)
        parts.append(
            f'<rect x="{tx}" y="38" width="{tile_w}" height="80" rx="8" '
            f'fill="{t["tile_bg"]}" stroke="{t["border"]}" stroke-width="0.9"/>'
        )
        parts.append(
            f'<rect x="{tx + 12}" y="38.5" width="{tile_w - 24}" height="2.4" rx="1.2" '
            f'fill="{accent}" opacity="0.9"/>'
        )
        parts.append(
            f'<text x="{tx + 12}" y="58" fill="{t["text_faint"]}" font-size="9" '
            f'font-weight="600" letter-spacing="0.8" class="mono">{escape(eyebrow)}</text>'
        )
        parts.append(
            f'<text x="{tx + 12}" y="86" fill="{t["text"]}" font-size="22" '
            f'font-weight="700" class="mono">{escape(value)}</text>'
        )
        parts.append(
            f'<text x="{tx + 12}" y="106" fill="{t["text_muted"]}" font-size="9.5" '
            f'class="mono">{escape(caption)}</text>'
        )

    # Vertical divider
    parts.append(
        f'<line x1="428" y1="20" x2="428" y2="116" stroke="{t["border"]}" stroke-width="1"/>'
    )

    # Right panel: Base Composition (code languages)
    parts.append(
        f'<text x="448" y="26" fill="{t["text_faint"]}" font-size="9.5" font-weight="600" '
        f'letter-spacing="1.0" class="mono">BASE COMPOSITION · CODEBASE SPECTRUM</text>'
    )
    parts.append(
        f'<text x="880" y="26" text-anchor="end" fill="{t["text_muted"]}" '
        f'font-size="9.5" class="mono">code repos only</text>'
    )

    # Stacked pill bar
    bar_x = 448.0
    bar_w = 432.0
    parts.append('<g clip-path="url(#qc-bar-clip)">')
    parts.append(
        f'<rect x="{bar_x}" y="40" width="{bar_w}" height="16" fill="{t["track_bg"]}"/>'
    )
    cur_x = bar_x
    langs = metrics["languages"]
    for idx, lang in enumerate(langs):
        seg_w = (bar_x + bar_w - cur_x) if idx == len(langs) - 1 else (bar_w * lang["pct"] / 100.0)
        color = _lang_color(lang, theme_name)
        parts.append(
            f'<rect x="{cur_x:.2f}" y="40" width="{max(seg_w, 0.0):.2f}" height="16" fill="{color}"/>'
        )
        if idx < len(langs) - 1 and seg_w > 4:
            parts.append(
                f'<line x1="{cur_x + seg_w:.2f}" y1="40" x2="{cur_x + seg_w:.2f}" y2="56" '
                f'stroke="{t["bg"]}" stroke-width="1.4"/>'
            )
        cur_x += seg_w
    parts.append("</g>")

    # 2x3 legend
    col_xs = [448, 598, 748]
    row_ys = [76, 97]
    for idx, lang in enumerate(langs[:6]):
        col = idx % 3
        row = idx // 3
        lx = col_xs[col]
        ly = row_ys[row]
        color = _lang_color(lang, theme_name)
        parts.append(f'<circle cx="{lx + 4}" cy="{ly - 3.2}" r="4" fill="{color}"/>')
        parts.append(
            f'<text x="{lx + 14}" y="{ly}" fill="{t["text"]}" font-size="10.5" '
            f'font-weight="500" class="sans">{escape(lang["name"])}</text>'
        )
        parts.append(
            f'<text x="{lx + 132}" y="{ly}" text-anchor="end" fill="{t["text_muted"]}" '
            f'font-size="10" class="mono">{lang["pct"]:.1f}%</text>'
        )

    # Bottom QC PASS line
    parts.append(f'<circle cx="452" cy="117.5" r="3.2" fill="{t["chr1"]}"/>')
    parts.append(
        f'<text x="461" y="121" fill="{t["text_muted"]}" font-size="9.5" class="mono">'
        f"QC PASS · Q30+ · 0 VPS rented · auto-synced via GitHub Actions</text>"
    )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> None:
    raw_user = fetch_github_data(USERNAME)
    metrics = compute_metrics(raw_user)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for theme_name in ("dark", "light"):
        (ASSETS_DIR / f"genome-browser-{theme_name}.svg").write_text(
            render_genome_browser_svg(metrics, theme_name), encoding="utf-8"
        )
        (ASSETS_DIR / f"sequencing-qc-{theme_name}.svg").write_text(
            render_sequencing_qc_svg(metrics, theme_name), encoding="utf-8"
        )

    langs_summary = ", ".join(f'{l["name"]} {l["pct"]:.1f}%' for l in metrics["languages"])
    print(
        f"Generated 4 SVGs in {ASSETS_DIR}: "
        f"{metrics['total_contributions']} contribs, "
        f"peak {metrics['peak_week']}/wk, "
        f"active {metrics['active_weeks']}/{metrics['num_weeks']} wk, "
        f"last_active {metrics['last_active_date']}, "
        f"langs [{langs_summary}]"
    )


if __name__ == "__main__":
    main()
