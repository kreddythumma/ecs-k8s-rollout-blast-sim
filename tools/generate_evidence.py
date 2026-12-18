"""Generates all committed visual, video, and interactive GitHub Pages evidence.

Produces from real executed outputs:
  - docs/banner.svg (dark-mode ready hero banner with explicit dimensions)
  - docs/architecture.svg (light-background architecture diagram)
  - docs/charts/exp1_drops_vs_duration.png
  - docs/charts/exp2_grace_boundary_heatmap.png
  - assets/social-preview.png (1280x640 OpenGraph card)
  - docs/video/demo.gif, docs/video/demo.mp4, docs/video/manifest.json
  - docs/index.html (zero-CDN interactive GitHub Pages explorer)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = REPO_ROOT / "docs"
CHARTS_DIR = DOCS_DIR / "charts"
VIDEO_DIR = DOCS_DIR / "video"
ASSETS_DIR = REPO_ROOT / "assets"


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _load_mono_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def generate_banner_svg(metrics: dict) -> None:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="240" viewBox="0 0 1200
        240">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0b1120"/>
      <stop offset="55%" stop-color="#111c36"/>
      <stop offset="100%" stop-color="#0f2942"/>
    </linearGradient>
    <linearGradient id="titleGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#38bdf8"/>
      <stop offset="50%" stop-color="#818cf8"/>
      <stop offset="100%" stop-color="#34d399"/>
    </linearGradient>
    <linearGradient id="accentBar" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ef4444"/>
      <stop offset="50%" stop-color="#f59e0b"/>
      <stop offset="100%" stop-color="#10b981"/>
    </linearGradient>
  </defs>
  <rect width="1200" height="240" rx="16" fill="url(#bg)"/>
  <rect x="0" y="0" width="1200" height="5" fill="url(#accentBar)"/>
  <g opacity="0.22" stroke="#38bdf8" stroke-width="1.5" fill="none">
    <rect x="860" y="42" width="66" height="32" rx="6" fill="#10b981" fill-opacity="0.25"/>
    <rect x="942" y="42" width="66" height="32" rx="6" fill="#10b981" fill-opacity="0.25"/>
    <rect x="1024" y="42" width="66" height="32" rx="6" fill="#f59e0b" fill-opacity="0.30"/>
    <rect x="1106" y="42" width="66" height="32" rx="6" fill="#ef4444" fill-opacity="0.35"/>
    <rect x="860" y="92" width="66" height="32" rx="6" fill="#38bdf8" fill-opacity="0.25"/>
    <rect x="942" y="92" width="66" height="32" rx="6" fill="#38bdf8" fill-opacity="0.25"/>
    <rect x="1024" y="92" width="66" height="32" rx="6" fill="#10b981" fill-opacity="0.25"/>
    <rect x="1106" y="92" width="66" height="32" rx="6" fill="#10b981" fill-opacity="0.25"/>
    <line x1="860" y1="154" x2="1172" y2="154" stroke="#94a3b8" stroke-dasharray="4 4"/>
    <circle cx="893" cy="154" r="5" fill="#10b981"/>
    <circle cx="975" cy="154" r="5" fill="#38bdf8"/>
    <circle cx="1057" cy="154" r="5" fill="#f59e0b"/>
    <circle cx="1139" cy="154" r="5" fill="#ef4444"/>
  </g>
  <text x="52" y="76" font-family="DejaVu Sans, Arial, sans-serif" font-size="14"
        font-weight="700" fill="#38bdf8" letter-spacing="2">
    FLEET ROLLOUT BLAST-RADIUS SIMULATOR  |  ECS / KUBERNETES / AZURE ACA
  </text>
  <text x="52" y="132" font-family="DejaVu Sans, Arial, sans-serif" font-size="44"
        font-weight="700" fill="url(#titleGrad)">
    ecs-k8s-rollout-blast-sim
  </text>
  <text x="52" y="172" font-family="DejaVu Sans, Arial, sans-serif" font-size="18"
        fill="#cbd5e1">
    Why 100.0% green per-pod readiness probes still hide {metrics['default_total_dropped']:,}
        dropped payment requests
  </text>
  <text x="52" y="206" font-family="DejaVu Sans Mono, monospace" font-size="14" fill="#94a3b8">
    Zero-drop cost: +{metrics['tuned_extra_duration_s']}s K8s |
        +{metrics['ecs_extra_duration_s']}s ECS | +{metrics['azure_extra_duration_s']}s Azure  |
        {metrics['tests_total']} tests  |  {metrics['coverage_line_pct']:.2f}% coverage
  </text>
</svg>
"""
    (DOCS_DIR / "banner.svg").write_text(svg, encoding="utf-8")


def generate_architecture_svg() -> None:
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="390" viewBox="0 0 1080
        390">
  <rect width="1080" height="390" rx="12" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.5"/>
  <text x="32" y="38" font-family="DejaVu Sans, Arial, sans-serif" font-size="18"
        font-weight="700" fill="#0f172a">
    ecs-k8s-rollout-blast-sim Architecture (Deterministic Offline Pipeline)
  </text>

  <!-- Column 1: Inputs & Contracts -->
  <rect x="32" y="64" width="270" height="292" rx="10" fill="#eff6ff" stroke="#3b82f6"
      stroke-width="1.5"/>
  <text x="50" y="92" font-family="DejaVu Sans, Arial, sans-serif" font-size="14"
      font-weight="700" fill="#1e3a8a">
    1. Policy &amp; Platform Contracts
  </text>
  <rect x="48" y="108" width="238" height="46" rx="6" fill="#ffffff" stroke="#93c5fd"/>
  <text x="60" y="128" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">config/policy.json</text>
  <text x="60" y="145" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#475569">Workload RPS, pool slots, SLA</text>

  <rect x="48" y="166" width="238" height="46" rx="6" fill="#ffffff" stroke="#93c5fd"/>
  <text x="60" y="186" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">contracts/k8s/*.yml</text>
  <text x="60" y="203" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#475569">Deployment + PDB + preStop</text>

  <rect x="48" y="224" width="238" height="46" rx="6" fill="#ffffff" stroke="#93c5fd"/>
  <text x="60" y="244" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">contracts/ecs &amp; azure</text>
  <text x="60" y="261" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#475569">ECS % surge + ACA revisions</text>

  <rect x="48" y="282" width="238" height="56" rx="6" fill="#ffffff" stroke="#93c5fd"/>
  <text x="60" y="302" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">contracts/java/</text>
  <text x="60" y="319" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#475569">GracefulShutdownHook.java</text>
  <text x="60" y="332" font-family="DejaVu Sans, Arial, sans-serif" font-size="10"
      fill="#64748b">preStop + drain &lt; grace</text>

  <!-- Arrow 1 -> 2 -->
  <line x1="302" y1="210" x2="366" y2="210" stroke="#334155" stroke-width="2"/>
  <polygon points="366,204 378,210 366,216" fill="#334155"/>

  <!-- Column 2: Core Engine -->
  <rect x="380" y="64" width="320" height="292" rx="10" fill="#ecfdf5" stroke="#10b981"
      stroke-width="1.5"/>
  <text x="398" y="92" font-family="DejaVu Sans, Arial, sans-serif" font-size="14"
      font-weight="700" fill="#065f46">
    2. Discrete-Second Rollout Engine
  </text>
  <rect x="396" y="108" width="288" height="72" rx="6" fill="#ffffff" stroke="#6ee7b7"/>
  <text x="408" y="128" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">simulator.py (tick t = 0..N)</text>
  <text x="408" y="146" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#334155">Warmup -&gt; Surge -&gt; preStop -&gt; SIGTERM</text>
  <text x="408" y="164" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#334155">Tracks 502 resets, 503 pool sat, SIGKILL</text>

  <rect x="396" y="192" width="288" height="66" rx="6" fill="#ffffff" stroke="#6ee7b7"/>
  <text x="408" y="212" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">contracts.py (Parity Mapper)</text>
  <text x="408" y="230" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#334155">Normalizes K8s, ECS, Azure budgets</text>
  <text x="408" y="246" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#334155">Checks grace margin &gt;= 1s invariant</text>

  <rect x="396" y="270" width="288" height="68" rx="6" fill="#ffffff" stroke="#6ee7b7"/>
  <text x="408" y="290" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">compute_resolution_floor()</text>
  <text x="408" y="308" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#334155">N seeded burst trials -&gt; 1/N floor</text>
  <text x="408" y="324" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#334155">Rule-of-three 95% upper bound</text>

  <!-- Arrow 2 -> 3 -->
  <line x1="700" y1="210" x2="764" y2="210" stroke="#334155" stroke-width="2"/>
  <polygon points="764,204 776,210 764,216" fill="#334155"/>

  <!-- Column 3: Receipts & Evidence -->
  <rect x="778" y="64" width="270" height="292" rx="10" fill="#fff7ed" stroke="#f97316"
      stroke-width="1.5"/>
  <text x="796" y="92" font-family="DejaVu Sans, Arial, sans-serif" font-size="14"
      font-weight="700" fill="#9a3412">
    3. Verified Receipts &amp; Outputs
  </text>
  <rect x="794" y="108" width="238" height="50" rx="6" fill="#ffffff" stroke="#fdba74"/>
  <text x="806" y="128" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">cli.py (exit 0 / 1 / 2)</text>
  <text x="806" y="145" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#475569">Diagnostic tables &amp; JSON</text>

  <rect x="794" y="170" width="238" height="50" rx="6" fill="#ffffff" stroke="#fdba74"/>
  <text x="806" y="190" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">docs/experiments/*.json</text>
  <text x="806" y="207" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#475569">3 deterministic experiments</text>

  <rect x="794" y="232" width="238" height="50" rx="6" fill="#ffffff" stroke="#fdba74"/>
  <text x="806" y="252" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">docs/metrics.json</text>
  <text x="806" y="269" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#475569">Anchored in README by CI</text>

  <rect x="794" y="294" width="238" height="44" rx="6" fill="#ffffff" stroke="#fdba74"/>
  <text x="806" y="314" font-family="DejaVu Sans Mono, monospace" font-size="12" font-weight="700"
      fill="#0f172a">docs/index.html &amp; charts</text>
  <text x="806" y="329" font-family="DejaVu Sans, Arial, sans-serif" font-size="11"
      fill="#475569">Zero-CDN Pages explorer</text>
</svg>
"""
    (DOCS_DIR / "architecture.svg").write_text(svg, encoding="utf-8")


def generate_charts(exp1: dict, exp2: dict) -> None:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    profiles = [
        "DEFAULT_UNSAFE",
        "K8S_TUNED_PRESTOP_PDB",
        "AWS_ECS_BLUE_GREEN_SURGE",
        "AZURE_ACA_PARITY",
    ]
    labels = [
        "Default\nK8s Unsafe",
        "K8s Tuned\npreStop+PDB",
        "AWS ECS\nSurge 200%",
        "Azure ACA\nMulti-Rev",
    ]
    drops_502 = [exp1["profiles"][p]["http_502_dropped"] for p in profiles]
    drops_503 = [exp1["profiles"][p]["http_503_dropped"] for p in profiles]
    durations = [exp1["profiles"][p]["rollout_duration_s"] for p in profiles]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8), dpi=150)
    fig.patch.set_facecolor("#ffffff")

    x = list(range(len(labels)))
    ax1.bar(x, drops_502, color="#ef4444", label="HTTP 502 (Stale Route / SIGKILL)")
    ax1.bar(x, drops_503, bottom=drops_502, color="#f59e0b", label="HTTP 503 (Pool Saturation)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=9)
    ax1.set_ylabel("Dropped Payment Requests (count)")
    ax1.set_title(
        "Exp 1: 100.0% Green Readiness Probes Still Drop Requests",
        fontsize=11,
        fontweight="bold",
    )
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.legend(frameon=True, fontsize=8.5, loc="upper right")
    for idx, (d502, d503) in enumerate(zip(drops_502, drops_503)):
        tot = d502 + d503
        ax1.text(
            idx, tot + 120, f"{tot:,}", ha="center", va="bottom", fontsize=9, fontweight="bold"
        )
    ax1.set_ylim(0, max(drops_502[0] + drops_503[0], 1000) * 1.18)

    colors = ["#ef4444", "#10b981", "#3b82f6", "#8b5cf6"]
    bars = ax2.bar(x, durations, color=colors)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=9)
    ax2.set_ylabel("Total Rollout Duration (seconds)")
    ax2.set_title(
        "Safety Cost: Extra Rollout Seconds Paid for Zero Drops",
        fontsize=11,
        fontweight="bold",
    )
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    base_dur = durations[0]
    for bar, dur in zip(bars, durations):
        delta = dur - base_dur
        tag = f"{dur}s\n({delta:+d}s)" if delta != 0 else f"{dur}s\n(base)"
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            dur + 1.2,
            tag,
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight="bold",
        )
    ax2.set_ylim(0, max(durations) * 1.24)

    plt.tight_layout()
    fig.savefig(CHARTS_DIR / "exp1_drops_vs_duration.png", dpi=150)
    plt.close(fig)

    # Chart 2: Grace-period boundary cliff (preStop vs terminationGracePeriodSeconds at surge=2)
    prestops = [0, 6, 10, 15]
    graces = [10, 18, 30]
    matrix = []
    for p_val in prestops:
        row = []
        for g_val in graces:
            match = next(
                r
                for r in exp2["sweep"]
                if r["max_surge"] == 2
                and r["prestop_sleep_s"] == p_val
                and r["termination_grace_s"] == g_val
            )
            row.append(match["http_502_dropped"])
        matrix.append(row)

    fig2, ax = plt.subplots(figsize=(7.6, 4.6), dpi=150)
    fig2.patch.set_facecolor("#ffffff")
    im = ax.imshow(matrix, cmap="YlOrRd", aspect="auto")
    ax.set_xticks(range(len(graces)))
    ax.set_xticklabels([f"{g}s" for g in graces])
    ax.set_yticks(range(len(prestops)))
    ax.set_yticklabels([f"{p}s" for p in prestops])
    ax.set_xlabel("terminationGracePeriodSeconds (s)")
    ax.set_ylabel("preStop Sleep Duration (s)")
    ax.set_title(
        "Exp 2: HTTP 502 Drops vs preStop & Grace Budget (maxSurge=2, drain=8s)",
        fontsize=10.5,
        fontweight="bold",
    )
    for i, p_val in enumerate(prestops):
        for j, g_val in enumerate(graces):
            val = matrix[i][j]
            margin = g_val - (p_val + 8)
            txt_color = "#ffffff" if val > 600 else "#0f172a"
            ax.text(
                j,
                i,
                f"{val:,} drops\n(margin {margin:+d}s)",
                ha="center",
                va="center",
                color=txt_color,
                fontsize=9,
                fontweight="bold",
            )
    cbar = plt.colorbar(im, ax=ax)
    cbar.set_label("HTTP 502 Dropped Requests")
    plt.tight_layout()
    fig2.savefig(CHARTS_DIR / "exp2_grace_boundary_heatmap.png", dpi=150)
    plt.close(fig2)


def generate_social_preview(metrics: dict) -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    w, h = 1280, 640
    img = Image.new("RGB", (w, h), "#0b1120")
    draw = ImageDraw.Draw(img)

    for y in range(h):
        r = int(11 + (18 - 11) * (y / h))
        g = int(17 + (35 - 17) * (y / h))
        b = int(32 + (62 - 32) * (y / h))
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    draw.rectangle([0, 0, w, 10], fill="#38bdf8")
    draw.rounded_rectangle([64, 52, 410, 96], radius=18, fill="#1e293b", outline="#38bdf8", width=2)

    f_badge = _load_font(18, bold=True)
    f_title = _load_font(58, bold=True)
    f_sub = _load_font(26, bold=False)
    f_kpi_num = _load_font(40, bold=True)
    f_kpi_lbl = _load_font(18, bold=False)
    f_foot = _load_mono_font(20)

    draw.text((88, 63), "kreddythumma  |  ECS / K8s / Azure", fill="#38bdf8", font=f_badge)
    draw.text((64, 128), "ecs-k8s-rollout-blast-sim", fill="#f8fafc", font=f_title)
    draw.text(
        (64, 212),
        "A green per-pod readiness probe cannot guarantee zero-downtime capacity.",
        fill="#cbd5e1",
        font=f_sub,
    )
    draw.text(
        (64, 248),
        "Deterministic fleet drain-overlap, PDB headroom, and grace-boundary simulator.",
        fill="#94a3b8",
        font=f_sub,
    )

    cards = [
        (f"{metrics['default_total_dropped']:,}", "Dropped reqs @ 100% probe", "#ef4444"),
        (f"+{metrics['tuned_extra_duration_s']}s", "Extra K8s rollout for 0 drops", "#10b981"),
        (f"{metrics['resolution_floor_pct']:.2f}%", "Honest 1/N floor (40 trials)", "#f59e0b"),
        (
            f"{metrics['tests_total']} / {metrics['coverage_line_pct']:.1f}%",
            "Tests / Line coverage",
            "#38bdf8",
        ),
    ]
    card_w = 272
    gap = 22
    start_x = 64
    card_y = 330
    for idx, (val, lbl, accent) in enumerate(cards):
        cx = start_x + idx * (card_w + gap)
        draw.rounded_rectangle(
            [cx, card_y, cx + card_w, card_y + 160],
            radius=14,
            fill="#111c36",
            outline="#334155",
            width=2,
        )
        draw.rectangle([cx + 16, card_y + 16, cx + card_w - 16, card_y + 22], fill=accent)
        draw.text((cx + 22, card_y + 44), val, fill="#f8fafc", font=f_kpi_num)
        draw.text((cx + 22, card_y + 108), lbl, fill="#94a3b8", font=f_kpi_lbl)

    draw.text(
        (64, 548),
        "make verify   |   Offline & Deterministic   |   Zero-CDN Interactive Explorer",
        fill="#94a3b8",
        font=f_foot,
    )
    img.save(ASSETS_DIR / "social-preview.png", format="PNG")


def generate_terminal_video() -> None:
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src")

    # Warm Python import before capturing timings.
    subprocess.run(
        [sys.executable, "-c", "import ecs_k8s_rollout_blast_sim"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        check=True,
    )

    commands = [
        ("compare", [sys.executable, "-m", "ecs_k8s_rollout_blast_sim", "compare"]),
        (
            "audit-contracts",
            [sys.executable, "-m", "ecs_k8s_rollout_blast_sim", "audit-contracts"],
        ),
        (
            "resolution-floor",
            [sys.executable, "-m", "ecs_k8s_rollout_blast_sim", "resolution-floor"],
        ),
        ("check-numbers", [sys.executable, "tools/check_numbers.py"]),
    ]

    manifest_entries = []
    frames: list[Image.Image] = []
    width, height = 980, 520
    font = _load_mono_font(15)
    title_font = _load_font(14, bold=True)

    def _render_frame(lines: list[tuple[str, str]], status_text: str) -> Image.Image:
        img = Image.new("RGB", (width, height), "#0d1117")
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, width, 36], fill="#161b22")
        draw.ellipse([14, 12, 26, 24], fill="#ff5f56")
        draw.ellipse([34, 12, 46, 24], fill="#ffbd2e")
        draw.ellipse([54, 12, 66, 24], fill="#27c93f")
        draw.text(
            (84, 10),
            "ecs-k8s-rollout-blast-sim  |  Real Captured Stdout Replay",
            fill="#8b949e",
            font=title_font,
        )
        draw.text((width - 250, 10), status_text, fill="#58a6ff", font=title_font)

        y_pos = 48
        for text_line, color in lines[-23:]:
            draw.text((18, y_pos), text_line[:104], fill=color, font=font)
            y_pos += 19
        return img

    display_lines: list[tuple[str, str]] = [
        ("# Replay of real captured CLI stdout paced by measured wall time", "#8b949e")
    ]

    for label, cmd in commands:
        t0 = time.perf_counter()
        proc = subprocess.run(
            cmd, cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        cmd_display = "$ " + " ".join(cmd[1:] if cmd[0] == sys.executable else cmd)
        cmd_display = cmd_display.replace("-m ecs_k8s_rollout_blast_sim", "rollout-blast-sim")
        manifest_entries.append(
            {
                "segment": label,
                "command": cmd_display,
                "exit_code": proc.returncode,
                "duration_ms": elapsed_ms,
                "stdout_lines": len(proc.stdout.splitlines()),
            }
        )
        display_lines.append(("", "#c9d1d9"))
        display_lines.append((cmd_display, "#58a6ff"))
        frames.append(_render_frame(display_lines, f"{label} ({elapsed_ms:.0f}ms)"))

        out_lines = proc.stdout.splitlines() or proc.stderr.splitlines()
        for line in out_lines:
            color = "#3fb950" if ("PASS" in line or "OK" in line) else "#c9d1d9"
            if "FAIL" in line or "DEFAULT_UNSAFE" in line:
                color = "#f85149"
            display_lines.append((line, color))
            frames.append(_render_frame(display_lines, f"{label} ({elapsed_ms:.0f}ms)"))

        # Hold final frame of each segment proportionally to measured duration (bounded).
        hold_frames = max(6, min(14, int(elapsed_ms / 40.0) + 6))
        for _ in range(hold_frames):
            frames.append(frames[-1].copy())

    (VIDEO_DIR / "manifest.json").write_text(
        json.dumps({"segments": manifest_entries}, indent=2) + "\n",
        encoding="utf-8",
    )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for idx, frame in enumerate(frames):
            frame.save(tmp_dir / f"frame_{idx:04d}.png")
        mp4_path = VIDEO_DIR / "demo.mp4"
        gif_path = VIDEO_DIR / "demo.gif"
        palette_path = tmp_dir / "palette.png"

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                "6",
                "-i",
                str(tmp_dir / "frame_%04d.png"),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(mp4_path),
            ],
            capture_output=True,
            check=True,
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                "6",
                "-i",
                str(tmp_dir / "frame_%04d.png"),
                "-vf",
                "palettegen=stats_mode=diff",
                str(palette_path),
            ],
            capture_output=True,
            check=True,
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                "6",
                "-i",
                str(tmp_dir / "frame_%04d.png"),
                "-i",
                str(palette_path),
                "-lavfi",
                "paletteuse=dither=bayer:bayer_scale=3",
                str(gif_path),
            ],
            capture_output=True,
            check=True,
        )


def generate_github_pages_explorer(metrics: dict, exp1: dict, exp2: dict, exp3: dict) -> None:
    embedded = json.dumps(
        {"metrics": metrics, "exp1": exp1, "exp2": exp2, "exp3": exp3},
        separators=(",", ":"),
    )
    html = f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ecs-k8s-rollout-blast-sim | Interactive Rollout Explorer</title>
<style>
:root {{
  --bg: #070b14;
  --surface: rgba(17, 25, 44, 0.72);
  --surface-solid: #11192c;
  --border: rgba(148, 163, 184, 0.18);
  --text: #f1f5f9;
  --muted: #94a3b8;
  --accent: #38bdf8;
  --accent2: #818cf8;
  --good: #10b981;
  --warn: #f59e0b;
  --bad: #ef4444;
  --shadow: 0 20px 45px rgba(2, 6, 23, 0.45);
}}
html[data-theme="light"] {{
  --bg: #f4f7fb;
  --surface: rgba(255, 255, 255, 0.82);
  --surface-solid: #ffffff;
  --border: rgba(15, 23, 42, 0.12);
  --text: #0f172a;
  --muted: #475569;
  --accent: #0284c7;
  --accent2: #4f46e5;
  --good: #059669;
  --warn: #d97706;
  --bad: #dc2626;
  --shadow: 0 14px 30px rgba(15, 23, 42, 0.08);
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.55;
  transition: background 0.25s ease, color 0.25s ease;
}}
.hero {{
  position: relative;
  overflow: hidden;
  padding: 56px 24px 44px;
  border-bottom: 1px solid var(--border);
  background:
    radial-gradient(circle at 15% 20%, rgba(56, 189, 248, 0.22), transparent 45%),
    radial-gradient(circle at 82% 18%, rgba(129, 140, 248, 0.24), transparent 42%),
    radial-gradient(circle at 55% 95%, rgba(16, 185, 129, 0.16), transparent 45%);
  animation: meshShift 14s ease-in-out infinite alternate;
}}
@keyframes meshShift {{
  0% {{ background-position: 0% 0%, 100% 0%, 50% 100%; }}
  100% {{ background-position: 10% 15%, 90% 20%, 40% 85%; }}
}}
.wrap {{ max-width: 1140px; margin: 0 auto; }}
.topbar {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 24px;
}}
.pill {{
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  border-radius: 999px;
  background: var(--surface);
  border: 1px solid var(--border);
  backdrop-filter: blur(12px);
  font-size: 13px;
  color: var(--accent);
  font-weight: 600;
}}
.theme-btn {{
  cursor: pointer;
  padding: 8px 16px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  font-weight: 600;
  font-size: 13px;
  backdrop-filter: blur(12px);
}}
h1 {{
  margin: 0 0 12px;
  font-size: clamp(1.9rem, 4vw, 3rem);
  letter-spacing: -0.02em;
}}
.subtitle {{
  max-width: 780px;
  font-size: 1.05rem;
  color: var(--muted);
  margin: 0;
}}
.bento {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
  gap: 16px;
  margin: 28px 0 18px;
}}
.card {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 20px;
  backdrop-filter: blur(14px);
  box-shadow: var(--shadow);
}}
.kpi-val {{ font-size: 2rem; font-weight: 800; line-height: 1.15; margin: 6px 0; }}
.kpi-lbl {{ font-size: 0.85rem; color:
  var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }}
.kpi-note {{ font-size: 0.86rem; color: var(--muted); margin-top: 6px; }}
.good {{ color: var(--good); }}
.warn {{ color: var(--warn); }}
.bad {{ color: var(--bad); }}
.accent {{ color: var(--accent); }}
.tabs {{
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin: 26px 0 18px;
}}
.tab-btn {{
  cursor: pointer;
  padding: 10px 18px;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--muted);
  font-weight: 600;
  font-size: 14px;
}}
.tab-btn.active {{
  background: linear-gradient(135deg, var(--accent), var(--accent2));
  color: #ffffff;
  border-color: transparent;
}}
.panel {{ display: none; }}
.panel.active {{ display: block; }}
table {{
  width: 100%;
  border-collapse: collapse;
  font-size: 0.92rem;
}}
th, td {{
  padding: 11px 12px;
  text-align: left;
  border-bottom: 1px solid var(--border);
}}
th {{ color: var(--muted); font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.04em; }}
.badge {{
  display: inline-block;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
}}
.badge.pass {{ background: rgba(16, 185, 129, 0.16); color: var(--good); }}
.badge.fail {{ background: rgba(239, 68, 68, 0.18); color: var(--bad); }}
.filters {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }}
.filter-btn {{
  cursor: pointer;
  padding: 6px 12px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface-solid);
  color: var(--text);
  font-size: 13px;
}}
.filter-btn.active {{ border-color: var(--accent); color: var(--accent); }}
.chart-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 18px;
  margin-top: 18px;
}}
.chart-grid img {{
  width: 100%;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: #ffffff;
}}
.adr-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 16px;
  margin-top: 16px;
}}
footer {{
  margin: 42px 0 36px;
  padding-top: 20px;
  border-top: 1px solid var(--border);
  color: var(--muted);
  font-size: 0.88rem;
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}}
</style>
</head>
<body>
<header class="hero">
  <div class="wrap">
    <div class="topbar">
      <span class="pill">kreddythumma / ecs-k8s-rollout-blast-sim</span>
      <button class="theme-btn" id="themeToggle" type="button">Switch to Light Theme</button>
    </div>
    <h1>Fleet Rollout Blast-Radius Explorer</h1>
    <p class="subtitle">
      A green per-pod readiness probe cannot guarantee zero-downtime capacity, because readiness
      checks measure single-container liveness rather than fleet-level drain overlap and
      PodDisruptionBudget headroom.
    </p>
    <div class="bento" id="kpiGrid"></div>
  </div>
</header>

<main class="wrap">
  <div class="tabs" role="tablist">
    <button class="tab-btn active" data-tab="overview" type="button">Overview &amp; Charts</button>
    <button class="tab-btn" data-tab="parity" type="button">ECS / K8s / Azure Parity</button>
    <button class="tab-btn" data-tab="sweep" type="button">Grace Boundary Sweep</button>
    <button class="tab-btn" data-tab="floor" type="button">Resolution Floor &amp; ADRs</button>
  </div>

  <section class="panel active" id="tab-overview">
    <div class="card">
      <h2>Experiment 1: Green Readiness Probes vs Fleet Drops</h2>
      <div style="overflow-x:auto">
        <table id="exp1Table">
          <thead>
            <tr>
              <th>Profile</th><th>Platform</th><th>Readiness Probe</th>
              <th>HTTP 502</th><th>HTTP 503</th><th>Total Drops</th>
              <th>Rollout (s)</th><th>Delta vs Default</th><th>SLA</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
      </div>
    </div>
    <div class="chart-grid">
      <div class="card">
        <h3>Drops vs Rollout Duration</h3>
        <img src="charts/exp1_drops_vs_duration.png" alt="Drops vs duration chart">
      </div>
      <div class="card">
        <h3>Grace-Period Off-by-One Cliff</h3>
        <img src="charts/exp2_grace_boundary_heatmap.png" alt="Grace boundary heatmap">
      </div>
    </div>
  </section>

  <section class="panel" id="tab-parity">
    <div class="card">
      <h2>Cross-Cloud Contract Parity (Parsed from contracts/)</h2>
      <div style="overflow-x:auto">
        <table id="parityTable">
          <thead>
            <tr>
              <th>Platform</th><th>Source Contract</th><th>Replicas</th>
              <th>Max Surge</th><th>Max Unavail</th><th>preStop / Dereg</th>
              <th>Grace (s)</th><th>Margin (s)</th><th>Audit</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
      </div>
    </div>
  </section>

  <section class="panel" id="tab-sweep">
    <div class="card">
      <h2>Experiment 2: Surge, preStop &amp; Grace-Period Sweep (48 Configs)</h2>
      <div class="filters">
        <button class="filter-btn active" data-filter="all" type="button">All (48)</button>
        <button class="filter-btn" data-filter="safe" type="button">Zero-Drop Safe</button>
        <button class="filter-btn" data-filter="sigkill" type="button">SIGKILL Truncations</button>
      </div>
      <div style="overflow-x:auto">
        <table id="sweepTable">
          <thead>
            <tr>
              <th>Config</th><th>Surge</th><th>preStop</th><th>Grace</th>
              <th>Margin</th><th>HTTP 502</th><th>SIGKILL Pods</th><th>Duration</th><th>SLA</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
      </div>
    </div>
  </section>

  <section class="panel" id="tab-floor">
    <div class="card" id="floorCard"></div>
    <div class="adr-grid">
      <div class="card">
        <h3>ADR-001: Fleet Drain Overlap</h3>
        <p>Why single-pod readiness probes hide HTTP 502/503 drops during rolling updates,
        and why fleet-level drain overlap is the authoritative zero-downtime metric.</p>
      </div>
      <div class="card">
        <h3>ADR-002: Boring Choice</h3>
        <p>Why a deterministic discrete-second Python fleet model beats a live Kind or ECS
        cluster for reproducible, offline CI verification.</p>
      </div>
      <div class="card">
        <h3>ADR-003: Measurement Boundary</h3>
        <p>What the offline model cannot measure: real kube-proxy iptables propagation jitter,
        ALB target-group deregistration variance, and JVM GC pauses.</p>
      </div>
    </div>
  </section>

  <footer>
    <span>Built by Keerthi Reddy Thumma &bull; Offline &amp; Deterministic</span>
    <span>All figures embedded from committed docs/metrics.json</span>
  </footer>
</main>

<script>
const DATA = {embedded};
const m = DATA.metrics;

const kpis = [
  {{
    lbl: "Default Unsafe @ 100% Probe",
    val: m.default_total_dropped.toLocaleString(),
    cls: "bad",
    note: `${{m.default_http_502.toLocaleString()}} HTTP 502 +
        ${{m.default_http_503.toLocaleString()}} HTTP 503 drops`
  }},
  {{
    lbl: "Zero-Drop K8s Cost",
    val: `+${{m.tuned_extra_duration_s}}s`,
    cls: "good",
    note: `${{m.tuned_duration_s}}s total vs ${{m.default_duration_s}}s default rollout`
  }},
  {{
    lbl: "Honest 1/N Floor",
    val: `${{m.resolution_floor_pct.toFixed(2)}}%`,
    cls: "warn",
    note: `40/40 clean trials (need ${{m.trials_needed_0_1_pct.toLocaleString()}} for 0.1% @ 95%)`
  }},
  {{
    lbl: "Verified Test Suite",
    val: `${{m.tests_total}} tests`,
    cls: "accent",
    note: `${{m.coverage_line_pct.toFixed(2)}}% AST line coverage`
  }}
];
document.getElementById("kpiGrid").innerHTML = kpis.map(k => `
  <div class="card">
    <div class="kpi-lbl">${{k.lbl}}</div>
    <div class="kpi-val ${{k.cls}}">${{k.val}}</div>
    <div class="kpi-note">${{k.note}}</div>
  </div>
`).join("");

const exp1Body = document.querySelector("#exp1Table tbody");
Object.entries(DATA.exp1.profiles).forEach(([name, row]) => {{
  const tr = document.createElement("tr");
  const delta = row.extra_rollout_s_vs_default;
  tr.innerHTML = `
    <td><strong>${{name}}</strong></td>
    <td>${{row.platform}}</td>
    <td>${{row.readiness_probe_green_pct.toFixed(1)}}%</td>
    <td>${{row.http_502_dropped.toLocaleString()}}</td>
    <td>${{row.http_503_dropped.toLocaleString()}}</td>
    <td><strong>${{row.total_dropped_requests.toLocaleString()}}</strong></td>
    <td>${{row.rollout_duration_s}}s</td>
    <td>${{delta >= 0 ? "+" : ""}}${{delta}}s</td>
    <td><span class="badge ${{row.sla_passed ? "pass" : "fail"}}">${{row.sla_passed ? "PASS" :
        "FAIL"}}</span></td>
  `;
  exp1Body.appendChild(tr);
}});

const parityBody = document.querySelector("#parityTable tbody");
DATA.exp2.platform_contract_parity.forEach(item => {{
  const tr = document.createElement("tr");
  tr.innerHTML = `
    <td><strong>${{item.platform}}</strong></td>
    <td><code>${{item.source_path.split("/").slice(-3).join("/")}}</code></td>
    <td>${{item.desired_replicas}}</td>
    <td>${{item.max_surge}}</td>
    <td>${{item.max_unavailable}}</td>
    <td>${{item.prestop_or_deregistration_s}}s</td>
    <td>${{item.termination_grace_s}}s</td>
    <td>+${{item.grace_margin_s}}s</td>
    <td><span class="badge ${{item.passed ? "pass" : "fail"}}">${{item.passed ? "PASS" :
        "FAIL"}}</span></td>
  `;
  parityBody.appendChild(tr);
}});

function renderSweep(mode) {{
  const tbody = document.querySelector("#sweepTable tbody");
  const rows = DATA.exp2.sweep.filter(r => {{
    if (mode === "safe") return r.sla_passed;
    if (mode === "sigkill") return r.sigkilled_pods > 0;
    return true;
  }});
  tbody.innerHTML = rows.map(r => `
    <tr>
      <td><code>${{r.config}}</code></td>
      <td>${{r.max_surge}}</td>
      <td>${{r.prestop_sleep_s}}s</td>
      <td>${{r.termination_grace_s}}s</td>
      <td>${{r.grace_margin_s >= 0 ? "+" : ""}}${{r.grace_margin_s}}s</td>
      <td>${{r.http_502_dropped.toLocaleString()}}</td>
      <td>${{r.sigkilled_pods}}</td>
      <td>${{r.rollout_duration_s}}s</td>
      <td><span class="badge ${{r.sla_passed ? "pass" : "fail"}}">${{r.sla_passed ? "PASS" :
          "FAIL"}}</span></td>
    </tr>
  `).join("");
}}
renderSweep("all");

document.querySelectorAll(".filter-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll(".filter-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    renderSweep(btn.dataset.filter);
  }});
}});

const f = DATA.exp3;
document.getElementById("floorCard").innerHTML = `
  <h2>Experiment 3: Honest Clean-Rollout Resolution Floor</h2>
  <p>A measured zero across <strong>${{f.clean_trials}}/${{f.trials_run}}</strong> deterministic
  burst trials is not a proven 0% failure rate. The honest 1/N resolution floor is
  <strong>${{(f.resolution_floor_1_over_n * 100).toFixed(2)}}%</strong> (1 in ${{f.trials_run}}),
  with a rule-of-three 95% upper bound of
  <strong>${{(f.upper_95_rule_of_three * 100).toFixed(2)}}%</strong>. Supporting a &lt;= 0.1%
  incident-rate claim at 95% confidence requires
  <strong>${{f.trials_needed_for_0_1_pct_at_95.toLocaleString()}}</strong> clean rollouts.</p>
`;

document.querySelectorAll(".tab-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
  }});
}});

const toggleBtn = document.getElementById("themeToggle");
toggleBtn.addEventListener("click", () => {{
  const htmlEl = document.documentElement;
  const next = htmlEl.dataset.theme === "dark" ? "light" : "dark";
  htmlEl.dataset.theme = next;
  toggleBtn.textContent = next === "dark" ? "Switch to Light Theme" : "Switch to Dark Theme";
}});
</script>
</body>
</html>
"""
    (DOCS_DIR / "index.html").write_text(html, encoding="utf-8")


def main() -> int:
    metrics = _load_json(DOCS_DIR / "metrics.json")["metrics"]
    exp1 = _load_json(DOCS_DIR / "experiments" / "exp1_readiness_blindspot.json")
    exp2 = _load_json(DOCS_DIR / "experiments" / "exp2_surge_grace_tradeoff.json")
    exp3 = _load_json(DOCS_DIR / "experiments" / "exp3_resolution_floor.json")

    generate_banner_svg(metrics)
    generate_architecture_svg()
    generate_charts(exp1, exp2)
    generate_social_preview(metrics)
    generate_terminal_video()
    generate_github_pages_explorer(metrics, exp1, exp2, exp3)

    print(
        "Generated banner.svg, architecture.svg, charts, social-preview.png, "
        "video, and docs/index.html."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
