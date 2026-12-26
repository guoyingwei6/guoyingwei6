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
        "track_tint": "#12171e",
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
        "chr4": "#bc8cff",
        "chr4_soft": "#2b1f47",
        "chr5": "#f78166",
        "chr5_soft": "#3d1d18",
        "ideo_bg": "#8b949e",
        "ideo_band_mid": "#484f58",
        "ideo_band_dark": "#21262d",
        "ideo_centromere": "#c9534f",
        "roi_stroke": "#f85149",
        "roi_fill": "#f85149",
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
        "track_tint": "#f3f4f6",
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
        "chr4": "#7c3aed",
        "chr4_soft": "#ede9fe",
        "chr5": "#be123c",
        "chr5_soft": "#ffe4e6",
        "ideo_bg": "#f3f4f6",
        "ideo_band_mid": "#9ca3af",
        "ideo_band_dark": "#374151",
        "ideo_centromere": "#c04444",
        "roi_stroke": "#dc2626",
        "roi_fill": "#dc2626",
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

# Cytogenetic Giemsa G-band definitions inside p-arm (180..418) and q-arm (426..878).
# Each tuple is (x, width, tone_key).
P_ARM_BANDS: list[tuple[float, float, str]] = [
    (194, 10, "ideo_band_mid"),
    (212, 16, "ideo_band_dark"),
    (236, 9, "ideo_band_mid"),
    (253, 22, "ideo_band_dark"),
    (285, 11, "ideo_band_mid"),
    (305, 18, "ideo_band_dark"),
    (332, 10, "ideo_band_mid"),
    (350, 24, "ideo_band_dark"),
    (382, 12, "ideo_band_mid"),
    (400, 10, "ideo_band_dark"),
]

Q_ARM_BANDS: list[tuple[float, float, str]] = [
    (436, 26, "ideo_band_dark"),
    (472, 10, "ideo_band_mid"),
    (490, 18, "ideo_band_dark"),
    (518, 12, "ideo_band_mid"),
    (540, 24, "ideo_band_dark"),
    (574, 9, "ideo_band_mid"),
    (592, 15, "ideo_band_dark"),
    (618, 22, "ideo_band_mid"),
    (650, 20, "ideo_band_dark"),
    (680, 11, "ideo_band_mid"),
    (700, 25, "ideo_band_dark"),
    (735, 10, "ideo_band_mid"),
    (754, 18, "ideo_band_dark"),
    (782, 12, "ideo_band_mid"),
    (804, 24, "ideo_band_dark"),
    (838, 10, "ideo_band_mid"),
    (856, 12, "ideo_band_dark"),
]

# Pre-verified non-overlapping IGV annotation track coordinates (locus x=180..878).
TRACKS: list[dict[str, Any]] = [
    {
        "id": "track1",
        "title": "Personal Sites",
        "color_key": "chr1",
        "mid_y": 115,
        "loci": [
            {"label": "guoyingwei6.github.io", "x0": 192, "x1": 405, "strand": ">"},
            {"label": "moire", "x0": 465, "x1": 605, "strand": "<"},
            {"label": "exif-photo-blog", "x0": 665, "x1": 862, "strand": ">"},
        ],
    },
    {
        "id": "track2",
        "title": "Daily Tools",
        "color_key": "chr2",
        "mid_y": 163,
        "loci": [
            {"label": "meno", "x0": 188, "x1": 244, "strand": ">"},
            {"label": "share-note-cf", "x0": 274, "x1": 376, "strand": ">"},
            {"label": "Xyz2Notion", "x0": 414, "x1": 506, "strand": "<"},
            {"label": "code-scroll", "x0": 548, "x1": 652, "strand": ">"},
            {"label": "codex-colors", "x0": 702, "x1": 866, "strand": ">"},
        ],
    },
    {
        "id": "track3",
        "title": "Net Routing",
        "color_key": "chr3",
        "mid_y": 211,
        "loci": [
            {"label": "clash-academic-rules", "x0": 194, "x1": 414, "strand": ">"},
            {"label": "shadowrocket-lazy-custom", "x0": 464, "x1": 674, "strand": "<"},
            {"label": "doh-ios-profile", "x0": 724, "x1": 864, "strand": ">"},
        ],
    },
    {
        "id": "track4",
        "title": "Word Learning",
        "color_key": "chr4",
        "mid_y": 259,
        "loci": [
            {"label": "remix-words-funny", "x0": 230, "x1": 500, "strand": ">"},
            {"label": "my-ielts", "x0": 565, "x1": 820, "strand": "<"},
        ],
    },
    {
        "id": "track5",
        "title": "Research Workflows",
        "color_key": "chr5",
        "mid_y": 307,
        "loci": [
            {"label": "scientific-research-skills", "x0": 192, "x1": 434, "strand": ">"},
            {"label": "paper-podcast", "x0": 484, "x1": 660, "strand": ">"},
            {"label": "PaperAlert", "x0": 714, "x1": 862, "strand": "<"},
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


def _render_gene_model(
    x0: float,
    x1: float,
    mid_y: float,
    color: str,
    strand: str = ">",
) -> list[str]:
    """Render an IGV GTF/BED gene transcript model with UTRs, CDS exons, and chevrons."""
    w = x1 - x0
    utr_w = 5.0 if w < 75 else 6.0 if w < 140 else 8.0
    inner_x0 = x0 + utr_w
    inner_x1 = x1 - utr_w
    inner_w = max(inner_x1 - inner_x0, 12.0)

    if w < 75:
        exon_fracs: list[tuple[float, float]] = [(0.0, 0.34), (0.66, 1.0)]
    elif w < 120:
        exon_fracs = [(0.0, 0.22), (0.40, 0.62), (0.78, 1.0)]
    elif w < 190:
        exon_fracs = (
            [(0.0, 0.18), (0.37, 0.61), (0.80, 1.0)]
            if strand == ">"
            else [(0.0, 0.20), (0.39, 0.63), (0.82, 1.0)]
        )
    else:
        exon_fracs = (
            [(0.0, 0.16), (0.33, 0.56), (0.74, 1.0)]
            if strand == ">"
            else [(0.0, 0.26), (0.44, 0.67), (0.84, 1.0)]
        )

    elems: list[str] = []
    # Thin horizontal intron spine
    elems.append(
        f'<line x1="{x0:.1f}" y1="{mid_y:.1f}" x2="{x1:.1f}" y2="{mid_y:.1f}" '
        f'stroke="{color}" stroke-width="1.4" stroke-linecap="round"/>'
    )
    # 5' / 3' UTR end caps (height=6px, opacity=0.6) tucked 1px under outer exon corners
    elems.append(
        f'<rect x="{x0:.1f}" y="{mid_y - 3:.1f}" width="{utr_w + 1:.1f}" height="6" rx="1" '
        f'fill="{color}" opacity="0.6"/>'
    )
    elems.append(
        f'<rect x="{x1 - utr_w - 1:.1f}" y="{mid_y - 3:.1f}" width="{utr_w + 1:.1f}" height="6" rx="1" '
        f'fill="{color}" opacity="0.6"/>'
    )

    exon_boxes: list[tuple[float, float]] = [
        (inner_x0 + f0 * inner_w, inner_x0 + f1 * inner_w)
        for f0, f1 in exon_fracs
    ]

    # Directional chevrons (> or <) centered inside each intron gap
    for idx in range(len(exon_boxes) - 1):
        gx0 = exon_boxes[idx][1]
        gx1 = exon_boxes[idx + 1][0]
        gw = gx1 - gx0
        if gw >= 10:
            n_chev = max(1, min(4, int(gw // 16)))
            for k in range(n_chev):
                cx = gx0 + gw * (k + 1) / (n_chev + 1)
                if strand == "<":
                    d = (
                        f"M {cx + 1.8:.1f} {mid_y - 2.6:.1f} "
                        f"L {cx - 1.8:.1f} {mid_y:.1f} "
                        f"L {cx + 1.8:.1f} {mid_y + 2.6:.1f}"
                    )
                else:
                    d = (
                        f"M {cx - 1.8:.1f} {mid_y - 2.6:.1f} "
                        f"L {cx + 1.8:.1f} {mid_y:.1f} "
                        f"L {cx - 1.8:.1f} {mid_y + 2.6:.1f}"
                    )
                elems.append(
                    f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.1" '
                    f'stroke-linecap="round" stroke-linejoin="round" opacity="0.88"/>'
                )

    # Thick CDS exon blocks (height=12px, rx=2, opacity=0.92, subtle 2px top highlight)
    for ex0, ex1 in exon_boxes:
        ew = max(ex1 - ex0, 4.0)
        elems.append(
            f'<rect x="{ex0:.1f}" y="{mid_y - 6:.1f}" width="{ew:.1f}" height="12" rx="2" '
            f'fill="{color}" opacity="0.92"/>'
        )
        elems.append(
            f'<rect x="{ex0 + 1:.1f}" y="{mid_y - 5.5:.1f}" width="{max(ew - 2, 1.0):.1f}" height="2" '
            f'rx="1" fill="#ffffff" opacity="0.22"/>'
        )

    return elems


def render_genome_browser_svg(metrics: dict[str, Any], theme_name: str) -> str:
    """Render the IGV Genome Browser hero SVG for dark or light theme."""
    t = THEMES[theme_name]
    parts: list[str] = []

    p_arm_d = (
        "M 188 55 L 407 55 C 413 55 415 58 418 60 "
        "L 418 66 C 415 68 413 71 407 71 L 188 71 "
        "A 8 8 0 0 1 188 55 Z"
    )
    centromere_d = (
        "M 418 60 Q 422 63.2 426 60 L 426 66 Q 422 62.8 418 66 Z"
    )
    q_arm_d = (
        "M 437 55 L 870 55 A 8 8 0 0 1 870 71 L 437 71 "
        "C 431 71 429 68 426 66 L 426 60 C 429 58 431 55 437 55 Z"
    )

    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 492" width="900" height="492" role="img" '
        f'aria-label="IGV Genome Browser profile for {escape(USERNAME)}">'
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
        f'<linearGradient id="ideo-sheen-{theme_name}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="#ffffff" stop-opacity="0.24"/>'
        f'<stop offset="45%" stop-color="#ffffff" stop-opacity="0.0"/>'
        f'<stop offset="100%" stop-color="#000000" stop-opacity="0.18"/>'
        f"</linearGradient>"
    )
    parts.append(
        f'<clipPath id="clip-p-arm-{theme_name}"><path d="{p_arm_d}"/></clipPath>'
    )
    parts.append(
        f'<clipPath id="clip-q-arm-{theme_name}"><path d="{q_arm_d}"/></clipPath>'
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
        f'<rect x="0.75" y="0.75" width="898.5" height="490.5" rx="12" '
        f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.2"/>'
    )

    # Header bar (y=0..44)
    parts.append(
        f'<path d="M 1.2 12 A 10.8 10.8 0 0 1 12 1.2 L 888 1.2 A 10.8 10.8 0 0 1 898.8 12 L 898.8 44 L 1.2 44 Z" '
        f'fill="{t["header_bg"]}"/>'
    )
    parts.append(
        f'<line x1="1" y1="44" x2="899" y2="44" stroke="{t["border"]}" stroke-width="1"/>'
    )

    # Breathing emerald status dot + title + pill
    parts.append(
        f'<circle cx="24" cy="22.5" r="8" fill="{t["chr1"]}" opacity="0.16"/>'
        f'<circle cx="24" cy="22.5" r="4" fill="{t["chr1"]}" class="live-dot"/>'
    )
    parts.append(
        f'<text x="39" y="27" fill="{t["text"]}" font-size="14" font-weight="700" class="mono">'
        f"IGV://{escape(USERNAME)}</text>"
    )
    parts.append(
        f'<rect x="198" y="12.5" width="166" height="20" rx="10" '
        f'fill="{t["pill_bg"]}" stroke="{t["border"]}" stroke-width="0.8"/>'
    )
    parts.append(
        f'<text x="281" y="25.8" text-anchor="middle" fill="{t["text_muted"]}" '
        f'font-size="9.5" font-weight="500" class="mono">Genomics × AI · Beijing</text>'
    )

    right_meta = (
        f'{metrics["total_contributions"]:,} contribs (52w) · last active {metrics["last_active_date"]}'
    )
    parts.append(
        f'<text x="880" y="26.5" text-anchor="end" fill="{t["text_muted"]}" '
        f'font-size="10.5" class="mono">{escape(right_meta)}</text>'
    )

    # Top single Chromosome Ideogram strip (y=44..94)
    parts.append(
        f'<text x="20" y="66.5" fill="{t["text"]}" font-size="10.5" font-weight="700" '
        f'class="mono">chr1 · 100 Mb</text>'
    )

    # p-arm with clipped Giemsa G-bands + subtle tubular sheen
    parts.append(f'<g clip-path="url(#clip-p-arm-{theme_name})">')
    parts.append(f'<rect x="180" y="55" width="238" height="16" fill="{t["ideo_bg"]}"/>')
    for bx, bw, tone in P_ARM_BANDS:
        parts.append(
            f'<rect x="{bx}" y="55" width="{bw}" height="16" fill="{t[tone]}"/>'
        )
    parts.append(
        f'<rect x="180" y="55" width="238" height="16" fill="url(#ideo-sheen-{theme_name})"/>'
    )
    parts.append("</g>")

    # q-arm with clipped Giemsa G-bands + subtle tubular sheen
    parts.append(f'<g clip-path="url(#clip-q-arm-{theme_name})">')
    parts.append(f'<rect x="426" y="55" width="452" height="16" fill="{t["ideo_bg"]}"/>')
    for bx, bw, tone in Q_ARM_BANDS:
        parts.append(
            f'<rect x="{bx}" y="55" width="{bw}" height="16" fill="{t[tone]}"/>'
        )
    parts.append(
        f'<rect x="426" y="55" width="452" height="16" fill="url(#ideo-sheen-{theme_name})"/>'
    )
    parts.append("</g>")

    # Centromere constriction & crisp chromosome outlines
    parts.append(
        f'<path d="{centromere_d}" fill="{t["ideo_centromere"]}" '
        f'stroke="{t["text_faint"]}" stroke-width="0.8"/>'
    )
    parts.append(
        f'<path d="{p_arm_d}" fill="none" stroke="{t["text_faint"]}" stroke-width="0.9"/>'
    )
    parts.append(
        f'<path d="{q_arm_d}" fill="none" stroke="{t["text_faint"]}" stroke-width="0.9"/>'
    )

    # IGV iconic red viewing-window box spanning the active locus region
    parts.append(
        f'<rect x="182" y="52" width="694" height="22" rx="4" '
        f'fill="{t["roi_fill"]}" fill-opacity="0.06" stroke="{t["roi_stroke"]}" stroke-width="1.5"/>'
    )

    # Coordinate ruler (y=86, 0 Mb .. 100 Mb)
    parts.append(
        f'<line x1="180" y1="76" x2="878" y2="76" stroke="{t["border"]}" stroke-width="0.9"/>'
    )
    for step in range(5):
        mb = step * 25
        tx = 180.0 + (698.0 * step / 4.0)
        anchor = "start" if step == 0 else ("end" if step == 4 else "middle")
        parts.append(
            f'<line x1="{tx:.1f}" y1="74.5" x2="{tx:.1f}" y2="78" stroke="{t["text_faint"]}" stroke-width="0.9"/>'
        )
        parts.append(
            f'<text x="{tx:.1f}" y="86" text-anchor="{anchor}" fill="{t["text_faint"]}" '
            f'font-size="8.5" class="mono">{mb} Mb</text>'
        )

    # Divider separating ideogram strip from annotation tracks
    parts.append(
        f'<line x1="1" y1="96" x2="899" y2="96" stroke="{t["border"]}" stroke-width="1"/>'
    )

    # Alternating subtle track tints & track separators (48px per track)
    for idx, track in enumerate(TRACKS):
        band_y0 = 96 + idx * 48
        if idx % 2 == 1:
            parts.append(
                f'<rect x="1.5" y="{band_y0}" width="897" height="48" '
                f'fill="{t["track_tint"]}"/>'
            )
        if idx > 0:
            parts.append(
                f'<line x1="12" y1="{band_y0}" x2="888" y2="{band_y0}" '
                f'stroke="{t["border_subtle"]}" stroke-width="0.8"/>'
            )

    # Vertical dashed gridlines aligned to 25 / 50 / 75 Mb across all 5 tracks
    for step in (1, 2, 3):
        gx = 180.0 + (698.0 * step / 4.0)
        parts.append(
            f'<line x1="{gx:.1f}" y1="96" x2="{gx:.1f}" y2="346" '
            f'stroke="{t["border_subtle"]}" stroke-width="0.85" stroke-dasharray="2,3"/>'
        )

    # 5 named IGV annotation tracks with GTF/BED gene transcript models
    for track in TRACKS:
        color = t[track["color_key"]]
        soft = t[f'{track["color_key"]}_soft']
        mid_y = track["mid_y"]

        # Left colored pill holding the English track title directly
        parts.append(
            f'<rect x="18" y="{mid_y - 11}" width="148" height="22" rx="5" '
            f'fill="{soft}" stroke="{color}" stroke-width="0.9" stroke-opacity="0.65"/>'
        )
        parts.append(
            f'<text x="92" y="{mid_y + 3.5}" text-anchor="middle" fill="{color}" '
            f'font-size="10.5" font-weight="600" class="sans">{escape(track["title"])}</text>'
        )

        # Render each locus as a GTF/BED gene model + centered monospace repo label
        for locus in track["loci"]:
            lx0 = float(locus["x0"])
            lx1 = float(locus["x1"])
            cx = (lx0 + lx1) / 2.0
            parts.extend(
                _render_gene_model(lx0, lx1, float(mid_y), color, locus.get("strand", ">"))
            )
            parts.append(
                f'<text x="{cx:.1f}" y="{mid_y + 20}" text-anchor="middle" fill="{t["text_muted"]}" '
                f'font-size="9.5" class="mono">{escape(locus["label"])}</text>'
            )

    # Section divider before BigWig coverage track (y=346)
    parts.append(
        f'<line x1="1" y1="346" x2="899" y2="346" stroke="{t["border"]}" stroke-width="1"/>'
    )

    # IGV BigWig Coverage Track header (y=368)
    parts.append(
        f'<text x="20" y="368" fill="{t["text_faint"]}" font-size="9.5" font-weight="600" '
        f'letter-spacing="0.9" class="mono">COVERAGE · commits.bw</text>'
    )
    range_text = f'[0 - {metrics["peak_week"]}]'
    range_w = max(48, len(range_text) * 5.8 + 12)
    parts.append(
        f'<rect x="168" y="356.5" width="{range_w:.1f}" height="16" rx="3" '
        f'fill="{t["pill_bg"]}" stroke="{t["border"]}" stroke-width="0.7"/>'
    )
    parts.append(
        f'<text x="{168 + range_w / 2.0:.1f}" y="367.5" text-anchor="middle" fill="{t["text_muted"]}" '
        f'font-size="9" class="mono">{escape(range_text)}</text>'
    )

    cov_summary = (
        f'peak {metrics["peak_week"]}x/wk · mean {metrics["mean_week"]:.1f}x/wk · '
        f'active {metrics["active_weeks"]}/{metrics["num_weeks"]} wk'
    )
    parts.append(
        f'<text x="878" y="368" text-anchor="end" fill="{t["text_muted"]}" '
        f'font-size="10" class="mono">{escape(cov_summary)}</text>'
    )

    # Coverage chart geometry (x=20..878, top_y=386, baseline_y=456, max_h=70px)
    chart_x0 = 20.0
    chart_x1 = 878.0
    chart_w = chart_x1 - chart_x0
    baseline_y = 456.0
    top_y = 386.0
    max_h = baseline_y - top_y
    n_weeks = metrics["num_weeks"]
    slot_w = chart_w / max(n_weeks, 1)
    bar_w = 11.5
    scale_max = max(metrics["peak_week"], 1)

    # Guide lines at 100% peak and 50% peak
    mid_cov_y = top_y + max_h / 2.0
    parts.append(
        f'<line x1="{chart_x0:.1f}" y1="{top_y:.1f}" x2="{chart_x1:.1f}" y2="{top_y:.1f}" '
        f'stroke="{t["border_subtle"]}" stroke-width="0.9" stroke-dasharray="3,4"/>'
    )
    parts.append(
        f'<line x1="{chart_x0:.1f}" y1="{mid_cov_y:.1f}" x2="{chart_x1:.1f}" y2="{mid_cov_y:.1f}" '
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

    # Real month ticks at y=474
    for tick_idx, month_label in metrics["month_ticks"]:
        tx = chart_x0 + (tick_idx + 0.5) * slot_w
        parts.append(
            f'<line x1="{tx:.2f}" y1="{baseline_y:.1f}" x2="{tx:.2f}" y2="{baseline_y + 3.5:.1f}" '
            f'stroke="{t["border"]}" stroke-width="0.9"/>'
        )
        parts.append(
            f'<text x="{tx:.2f}" y="474" text-anchor="middle" fill="{t["text_faint"]}" '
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
        f'aria-label="Sequencing QC and language composition for {escape(USERNAME)}">'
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
        f"QC PASS · Q30+ · Genomics × AI · auto-synced via GitHub Actions</text>"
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
