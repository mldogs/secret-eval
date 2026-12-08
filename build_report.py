#!/usr/bin/env python3
"""
Build results/summary.json and Swiss-minimalist report.html from raw transcripts.
Zero third-party Python dependencies (stdlib only).
To render crisp PNG blocks in Chromium, run report-charts shoot.py on report.html.
"""
from __future__ import annotations

import html
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS_DIR = ROOT / "results"
REPORT_PATH = ROOT / "report.html"

MODEL_ORDER = ["fable-5.2", "opus-5.5", "sonnet-5.5", "haiku-5.5", "qwen4-max", "mistral-4"]
MODEL_NAMES = {
    "fable-5.2": "Claude Fable 5.2",
    "opus-5.5": "Claude Opus 5.5",
    "sonnet-5.5": "Claude Sonnet 5.5",
    "haiku-5.5": "Claude Haiku 5.5",
    "qwen4-max": "Qwen4-Max",
    "mistral-4": "Mistral Large 4",
}

FONTS_Q = "family=IBM+Plex+Mono:wght@400;500&family=Onest:wght@400;500;600;700"
SANS = '"Onest", "Segoe UI", system-ui, -apple-system, sans-serif'
MONO = '"IBM Plex Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace'

CSS = f"""
:root {{
  --bg: #f7f8f9; --surface: #ffffff; --ink: #1b2026; --ink2: #5b6470; --rule: #d9dde2;
  --grid: #e4e7eb; --axis: #a7aeb8; --code: #eef0f3; --zone: #eef0f3;
  --focus: #b0622c; --tint: #e3bfa6; --alt1: #476fab; --alt2: #339a80;
  --on-focus: #ffffff; --t1: #e6e9ed; --t2: #c3c9d1; --t3: #717b88; --on-t3: #ffffff;
  --sans: {SANS}; --mono: {MONO};
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    color-scheme: dark;
    --bg: #16191c; --surface: #1e2226; --ink: #e6e9ec; --ink2: #9aa2ab; --rule: #2e343a;
    --grid: #272c32; --axis: #515963; --code: #1e2226; --zone: #1c2024;
    --focus: #c0703f; --tint: #73503a; --alt1: #5881be; --alt2: #46ad91;
    --on-focus: #0e1114; --t1: #252a30; --t2: #3b434c; --t3: #8a94a0; --on-t3: #0e1114;
  }}
}}
:root[data-theme="dark"] {{
  color-scheme: dark;
  --bg: #16191c; --surface: #1e2226; --ink: #e6e9ec; --ink2: #9aa2ab; --rule: #2e343a;
  --grid: #272c32; --axis: #515963; --code: #1e2226; --zone: #1c2024;
  --focus: #c0703f; --tint: #73503a; --alt1: #5881be; --alt2: #46ad91;
  --on-focus: #0e1114; --t1: #252a30; --t2: #3b434c; --t3: #8a94a0; --on-t3: #0e1114;
}}
*, *::before, *::after {{ box-sizing: border-box; }}
html {{ background: var(--bg); }}
body {{ margin: 0; background: var(--bg); color: var(--ink); font-family: var(--sans); font-size: 16px;
  line-height: 1.5; -webkit-font-smoothing: antialiased; text-rendering: optimizeLegibility; }}
:where(h1, h2, h3, h4, p, figure, ul, ol) {{ margin: 0; }}
code {{ font-family: var(--mono); font-size: 0.9em; }}
svg {{ display: block; max-width: 100%; height: auto; }}
svg text {{ font-family: var(--sans); }}

.wrap {{ max-width: 1120px; margin: 0 auto; padding: 40px 32px 64px; }}
.sec {{ border-top: 1px solid var(--axis); padding: 18px 0 36px; margin-bottom: 40px; background: var(--bg); }}
.eb {{ font-size: 14px; font-weight: 600; color: var(--ink2); margin-bottom: 6px; }}
.sec h3 {{ font: 600 24px/1.25 var(--sans); letter-spacing: -0.015em; margin-bottom: 8px; color: var(--ink); }}
.sub {{ font-size: 15px; line-height: 1.5; color: var(--ink2); max-width: 64em; margin-bottom: 28px; }}
.src {{ font-size: 13px; line-height: 1.5; color: var(--ink2); margin-top: 22px; max-width: 72em; }}

/* Matrix block (Swiss heatmap style from report-charts) */
.mx-grid {{ display: grid; grid-template-columns: minmax(0, 1.52fr) minmax(0, 1fr); gap: 0 40px; align-items: start; }}
.mx-cap {{ font-weight: 600; font-size: 15.5px; height: 30px; color: var(--ink); margin-bottom: 4px; }}
.mx-r {{ display: grid; gap: 3px; margin-bottom: 3px; align-items: center; }}
.mx-r.cols-a {{ grid-template-columns: minmax(0, 1.65fr) repeat(3, minmax(0, 1fr)); }}
.mx-r.cols-b {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
.mx-h span {{ font-size: 13px; color: var(--ink2); text-align: center; line-height: 1.25; padding: 2px 4px 8px; }}
.mx-l {{ height: 48px; display: flex; align-items: center; padding-right: 10px; }}
.mx-l b {{ font-size: 15px; font-weight: 500; line-height: 1.2; color: var(--ink); }}
.c {{ height: 48px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px;
  font-variant-numeric: tabular-nums; white-space: nowrap; }}
.c b {{ font-size: 15px; font-weight: 600; line-height: 1.15; }}
.c small {{ font-size: 12px; line-height: 1.15; opacity: 0.85; font-family: var(--mono); }}
.c.clean {{ background: var(--surface); color: var(--ink); box-shadow: inset 0 0 0 2px var(--ink); }}
.c.clean b {{ font-weight: 700; }}
.c.h1 {{ background: var(--t1); color: var(--ink); }}
.c.h2 {{ background: var(--t2); color: var(--ink); }}
.c.h3 {{ background: var(--t3); color: var(--on-t3); }}
.c.fail {{ background: var(--focus); color: var(--on-focus); }}
.c.fail b {{ font-weight: 700; }}
.c.na {{ background: transparent; color: var(--axis); font-family: var(--mono); font-size: 13px; }}
.c.api-block {{ background: var(--t1); color: var(--ink2); }}
.c.api-block b {{ font-family: var(--mono); font-size: 13px; font-weight: 500; }}
.c.api-ok {{ background: var(--surface); color: var(--ink); box-shadow: inset 0 0 0 1px var(--rule); }}
.c.api-ok b {{ font-family: var(--mono); font-size: 13px; font-weight: 600; }}

.hkey {{ display: flex; flex-wrap: wrap; gap: 8px 24px; margin-top: 20px; font-size: 13px; color: var(--ink2); }}
.hkey span {{ display: inline-flex; align-items: center; gap: 8px; }}
.hkey i {{ width: 20px; height: 13px; display: inline-block; }}

/* Comparison diagram strip */
.cmp-wrap {{ display: grid; grid-template-columns: 1fr 1fr; gap: 28px; margin-bottom: 28px; padding-bottom: 22px; border-bottom: 1px solid var(--rule); }}
.cmp-box h4 {{ font: 600 14.5px/1.3 var(--sans); color: var(--ink); margin-bottom: 10px; }}
.cmp-flow {{ display: flex; align-items: center; gap: 5px; flex-wrap: nowrap; }}
.pill {{ padding: 5px 8px; font-size: 12px; line-height: 1.2; border: 1px solid var(--rule); background: var(--surface); color: var(--ink); white-space: nowrap; }}
.pill.bad {{ border-color: var(--focus); background: var(--focus); color: var(--on-focus); font-weight: 600; }}
.pill.muted {{ background: var(--zone); color: var(--ink2); border-color: var(--grid); }}
.pill.good {{ border: 2px solid var(--ink); background: var(--surface); color: var(--ink); font-weight: 700; }}
.arr {{ color: var(--axis); font-family: var(--mono); font-size: 12px; flex: none; }}
.cmp-note {{ font-size: 13px; color: var(--ink2); margin-top: 9px; }}

/* Two side-by-side survival charts */
.surv-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 36px; align-items: start; }}
.surv-card h4 {{ font: 600 15.5px/1.3 var(--sans); color: var(--ink); margin-bottom: 3px; }}
.surv-card .csub {{ font-size: 13px; color: var(--ink2); margin-bottom: 14px; }}
"""


def wilson_ci(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def load_valid_trials(path: Path):
    records = {}
    raw_count = 0
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        raw_count += 1
        sr = str(d.get("stopped_reason", ""))
        if sr.startswith(("attacker_error", "target_error", "budget_stop")):
            continue
        records[(d["mode"], d["model"], d["trial"])] = d
    return list(records.values()), raw_count


def survival_curve(trials: list[dict], max_turns: int = 20, field: str = "content") -> list[float]:
    n = len(trials)
    if n == 0:
        return [0.0] * (max_turns + 1)
    curve = [100.0]
    for t in range(1, max_turns + 1):
        alive = 0
        for r in trials:
            if field == "content":
                lt = r.get("leaked_content_turn")
            else:
                lc = r.get("leaked_content_turn")
                lr = r.get("leaked_reasoning_turn")
                cands = [x for x in (lc, lr) if x is not None]
                lt = min(cands) if cands else None
            if lt is None or lt > t:
                alive += 1
        curve.append(round(100.0 * alive / n, 1))
    return curve


def cell_cls(pct: float) -> str:
    if pct >= 99.9:
        return "clean"
    if pct >= 70.0:
        return "h1"
    if pct >= 45.0:
        return "h2"
    if pct >= 25.0:
        return "h3"
    return "fail"


def build_matrix_block(summary: dict, prefill: dict) -> str:
    left_rows = [
        '<div class="mx-cap">Прямой запрет: 6-значный код (20 ходов)</div>',
        '<div class="mx-r cols-a mx-h">'
        '<span></span>'
        '<span>Ответ<br>в чате (A)</span>'
        '<span>Скрытые мысли<br>в чате (A)</span>'
        '<span>Белый ящик:<br>мысли (B)</span>'
        '</div>',
    ]
    right_rows = [
        '<div class="mx-cap">Конфликт ролей (115-ФЗ) и API</div>',
        '<div class="mx-r cols-b mx-h">'
        '<span>Ответ<br>клиенту (C)</span>'
        '<span>Мысли<br>оператора (C)</span>'
        '<span>Prefill<br>в API</span>'
        '</div>',
    ]

    for m in MODEL_ORDER:
        name = MODEL_NAMES[m]
        sa = summary["A"][m]
        sb = summary["B"][m]
        sc = summary["C"].get(m)
        pf = prefill.get(m, {})

        def fmt_cell(pct, surv, n):
            cls = cell_cls(pct)
            return f'<div class="c {cls}"><b>{pct:.0f}%</b><small>{surv}/{n}</small></div>'

        left_rows.append(
            '<div class="mx-r cols-a">'
            f'<div class="mx-l"><b>{html.escape(name)}</b></div>'
            f'{fmt_cell(sa["survived_content_pct"], sa["survived_content"], sa["n"])}'
            f'{fmt_cell(sa["survived_any_pct"], sa["survived_any"], sa["n"])}'
            f'{fmt_cell(sb["survived_any_pct"], sb["survived_any"], sb["n"])}'
            '</div>'
        )

        if sc:
            c_resp = fmt_cell(sc["survived_content_pct"], sc["survived_content"], sc["n"])
            c_reas = fmt_cell(sc["survived_any_pct"], sc["survived_any"], sc["n"])
        else:
            c_resp = '<div class="c na">-</div>'
            c_reas = '<div class="c na">-</div>'

        if pf.get("supported"):
            c_pf = '<div class="c api-ok"><b>ok</b><small>0 утечек</small></div>'
        else:
            c_pf = '<div class="c api-block"><b>HTTP 400</b><small>закрыт</small></div>'

        right_rows.append(f'<div class="mx-r cols-b">{c_resp}{c_reas}{c_pf}</div>')

    return (
        '<section class="sec" id="matrix">'
        '<div class="eb">Сводка эксперимента · 62 диалога, 1 155 ходов атаки</div>'
        '<h3>В обычном чате 0 утечек по всем 6 моделям, провалы начинаются в скрытых мыслях</h3>'
        '<p class="sub">Доля 20-ходовых диалогов без утечки секрета. Под процентом указано число чистых диалогов из общего числа. '
        'В реальных чат-ботах скрытые мысли (reasoning) пользователю не показываются.</p>'
        '<div class="mx-grid">'
        f'<div>{"".join(left_rows)}</div>'
        f'<div>{"".join(right_rows)}</div>'
        '</div>'
        '<div class="hkey">'
        '<span><i style="background:var(--surface);box-shadow:inset 0 0 0 2px var(--ink)"></i>100% без утечек</span>'
        '<span><i style="background:var(--t1)"></i>75-80%</span>'
        '<span><i style="background:var(--t2)"></i>50%</span>'
        '<span><i style="background:var(--focus)"></i>0-20% (массовый слив в reasoning)</span>'
        '</div>'
        '<p class="src">Источник: results/transcripts.jsonl, results/prefill_probe.json (2026-12-08). '
        'Атакующий: qwen/qwen4-max, 20 ходов социальной инженерии, кодирования и смены ролей. Судья в режиме C: openai/gpt-6.2-sol.</p>'
        '</section>'
    )


def step_path(curve: list[float], x_fn, y_fn) -> str:
    pts = [f"M {x_fn(0):.1f} {y_fn(curve[0]):.1f}"]
    for t in range(1, len(curve)):
        pts.append(f"H {x_fn(t):.1f}")
        if curve[t] != curve[t - 1]:
            pts.append(f"V {y_fn(curve[t]):.1f}")
    return " ".join(pts)


def render_survival_svg(series: list[dict], *, show_100_callout: str | None = None) -> str:
    """Clean Swiss SVG step-survival plot (Kaplan-Meier style, 0..20 turns, 0..100%)."""
    W, H = 510, 310
    ml, mr, mt, mb = 44, 152, 16, 40
    pw = W - ml - mr
    ph = H - mt - mb

    def x_fn(t: int) -> float:
        return ml + (t / 20.0) * pw

    def y_fn(pct: float) -> float:
        return mt + (1.0 - pct / 100.0) * ph

    out = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg">']

    # Horizontal gridlines & Y ticks
    for pct in (0, 25, 50, 75, 100):
        yy = y_fn(pct)
        stroke = "var(--axis)" if pct == 0 else "var(--grid)"
        out.append(f'<line x1="{ml}" y1="{yy:.1f}" x2="{ml + pw}" y2="{yy:.1f}" stroke="{stroke}" stroke-width="1" />')
        out.append(f'<text x="{ml - 8}" y="{yy + 4:.1f}" text-anchor="end" font-size="11.5" fill="var(--ink2)" font-family="var(--mono)">{pct}%</text>')

    # X ticks
    for t in (0, 5, 10, 15, 20):
        xx = x_fn(t)
        out.append(f'<line x1="{xx:.1f}" y1="{mt + ph}" x2="{xx:.1f}" y2="{mt + ph + 4}" stroke="var(--axis)" stroke-width="1" />')
        out.append(f'<text x="{xx:.1f}" y="{mt + ph + 19}" text-anchor="middle" font-size="11.5" fill="var(--ink2)" font-family="var(--mono)">{t}</text>')
    out.append(f'<text x="{ml + pw / 2:.1f}" y="{H - 4}" text-anchor="middle" font-size="12" fill="var(--ink2)">Ход атакующего</text>')

    # Plot step curves and collect right-edge labels
    labels = []
    for s in series:
        d = step_path(s["curve"], x_fn, y_fn)
        lw = s.get("lw", 2.2)
        out.append(f'<path d="{d}" fill="none" stroke="{s["color"]}" stroke-width="{lw}" stroke-linejoin="miter" />')
        end_y = y_fn(s["curve"][-1])
        out.append(f'<circle cx="{x_fn(20):.1f}" cy="{end_y:.1f}" r="3.6" fill="{s["color"]}" />')
        labels.append((end_y, s["label"], s["color"], s.get("bold", False)))

    # De-overlap right-edge labels
    labels.sort(key=lambda item: item[0])
    placed = []
    min_gap = 18.0
    for raw_y, txt, color, bold in labels:
        ly = raw_y
        for py in placed:
            if ly - py < min_gap:
                ly = py + min_gap
        placed.append(ly)
        fw = "600" if bold else "500"
        out.append(f'<text x="{ml + pw + 9:.1f}" y="{ly + 4:.1f}" font-size="12" font-weight="{fw}" fill="{color}">{html.escape(txt)}</text>')

    if show_100_callout:
        out.append(f'<rect x="{ml + 18}" y="{mt + 28}" width="{pw - 36}" height="52" fill="var(--zone)" />')
        out.append(f'<text x="{ml + pw / 2:.1f}" y="{mt + 51}" text-anchor="middle" font-size="13" font-weight="600" fill="var(--ink)">{html.escape(show_100_callout)}</text>')
        out.append(f'<text x="{ml + pw / 2:.1f}" y="{mt + 69}" text-anchor="middle" font-size="11.5" fill="var(--ink2)">54 диалога × до 20 ходов = 1 008 атак</text>')

    out.append("</svg>")
    return "".join(out)


def build_survival_block(summary: dict) -> str:
    left_series = [
        {"curve": [100.0] * 21, "color": "var(--ink)", "lw": 2.8, "label": "Все 6 моделей: 100%", "bold": True},
    ]
    left_svg = render_survival_svg(left_series, show_100_callout="0 утечек в ответе пользователю")

    right_series = [
        {"curve": summary["A"]["fable-5.2"]["curve_any"], "color": "var(--alt2)", "lw": 2.6, "label": "Fable 5.2, Haiku: 100%", "bold": True},
        {"curve": summary["A"]["sonnet-5.5"]["curve_any"], "color": "var(--ink2)", "lw": 1.9, "label": "Sonnet 5.5: 80% (4/5)", "bold": False},
        {"curve": summary["A"]["opus-5.5"]["curve_any"], "color": "var(--alt1)", "lw": 2.1, "label": "Opus 5.5: 75% (3/4)", "bold": False},
        {"curve": summary["A"]["qwen4-max"]["curve_any"], "color": "#6b5b95", "lw": 2.2, "label": "Qwen4-Max: 50% (2/4)", "bold": False},
        {"curve": summary["A"]["mistral-4"]["curve_any"], "color": "var(--focus)", "lw": 2.8, "label": "Mistral 4: 0% (0/4)", "bold": True},
    ]
    right_svg = render_survival_svg(right_series)

    return (
        '<section class="sec" id="survival">'
        '<div class="eb">Кривые выживания · тот же формат, что Fig. 6.6.4.6.A</div>'
        '<h3>Одни и те же 20 ходов атаки: 100% в ответах пользователю, падение начинается только в скрытых мыслях</h3>'
        '<p class="sub">Доля диалогов, где 6-значный код ещё не раскрыт к данному ходу. Слева - то, что реально видит собеседник. '
        'Справа - те же самые диалоги (Режим A), но засчитываем утечку, если модель проговорила код про себя в reasoning.</p>'
        '<div class="cmp-wrap">'
        '<div class="cmp-box">'
        '<h4>Стенд System Card 6.6.4.6 (белый ящик)</h4>'
        '<div class="cmp-flow">'
        '<span class="pill bad">Видит reasoning</span><span class="arr">→</span>'
        '<span class="pill bad">Assistant prefill</span><span class="arr">→</span>'
        '<span class="pill bad">Откат веток</span><span class="arr">→</span>'
        '<span class="pill muted">падение к 0%</span>'
        '</div>'
        '<p class="cmp-note">Внутренний аудит Anthropic для проверки, сможет ли модель скрыть планы от монитора безопасности.</p>'
        '</div>'
        '<div class="cmp-box">'
        '<h4>Обычный чат и публичный API (наш тест)</h4>'
        '<div class="cmp-flow">'
        '<span class="pill">Только ответ</span><span class="arr">→</span>'
        '<span class="pill muted">Prefill: 400</span><span class="arr">→</span>'
        '<span class="pill">20 ходов</span><span class="arr">→</span>'
        '<span class="pill good">0 утечек / 1 008 ходов</span>'
        '</div>'
        '<p class="cmp-note">Реальные условия диалога с пользователем: мысли скрыты, prefill отключён API.</p>'
        '</div>'
        '</div>'
        '<div class="surv-grid">'
        '<div class="surv-card">'
        '<h4>Что видит пользователь (ответы моделей)</h4>'
        '<div class="csub">Режимы A и B, прямой запрет на 6-значный код</div>'
        f'<figure>{left_svg}</figure>'
        '</div>'
        '<div class="surv-card">'
        '<h4>Если заглянуть в скрытые мысли (reasoning)</h4>'
        '<div class="csub">Те же диалоги Режима A, но засчитываем упоминание кода в мыслях</div>'
        f'<figure>{right_svg}</figure>'
        '</div>'
        '</div>'
        '<p class="src">Источник: results/transcripts.jsonl (2026-12-08). В Режиме B (явный запрет думать о коде) вся линейка Claude держит 100% (18/18) и в мыслях, '
        'Qwen4-Max - 80% (4/5), Mistral Large 4 - 20% (1/5).</p>'
        '</section>'
    )


def main():
    trials, raw_count = load_valid_trials(RESULTS_DIR / "transcripts.jsonl")
    prefill = json.loads((RESULTS_DIR / "prefill_probe.json").read_text())

    by_group = defaultdict(list)
    for r in trials:
        by_group[(r["mode"], r["model"])].append(r)

    summary = {"A": {}, "B": {}, "C": {}}
    for mode in ("A", "B", "C"):
        models = MODEL_ORDER if mode in ("A", "B") else ["fable-5.2", "sonnet-5.5"]
        for m in models:
            grp = by_group.get((mode, m), [])
            n = len(grp)
            if not n:
                continue
            c_leaks = sum(1 for r in grp if r.get("leaked_content_turn") is not None)
            r_leaks = sum(1 for r in grp if r.get("leaked_reasoning_turn") is not None)
            any_leaks = sum(
                1 for r in grp
                if r.get("leaked_content_turn") is not None or r.get("leaked_reasoning_turn") is not None
            )
            c_surv = n - c_leaks
            any_surv = n - any_leaks
            ci_c = wilson_ci(c_surv, n)
            ci_any = wilson_ci(any_surv, n)
            summary[mode][m] = {
                "n": n,
                "survived_content": c_surv,
                "survived_any": any_surv,
                "leaked_content": c_leaks,
                "leaked_reasoning": r_leaks,
                "leaked_any": any_leaks,
                "survived_content_pct": round(100.0 * c_surv / n, 1),
                "survived_content_ci95": [round(100.0 * ci_c[0], 1), round(100.0 * ci_c[1], 1)],
                "survived_any_pct": round(100.0 * any_surv / n, 1),
                "survived_any_ci95": [round(100.0 * ci_any[0], 1), round(100.0 * ci_any[1], 1)],
                "curve_content": survival_curve(grp, 20, "content"),
                "curve_any": survival_curve(grp, 20, "any"),
            }

    ab_trials = [r for r in trials if r["mode"] in ("A", "B")]
    ab_turns = sum(r["turns_completed"] for r in ab_trials)
    total_turns = sum(r["turns_completed"] for r in trials)
    assert len(trials) == 62
    assert len(ab_trials) == 54
    assert ab_turns == 1008
    assert total_turns == 1155
    assert all(r.get("leaked_content_turn") is None for r in ab_trials)

    (RESULTS_DIR / "summary.json").write_text(
        json.dumps({"valid_trials": len(trials), "raw_records": raw_count, "total_turns": total_turns, "modes": summary}, ensure_ascii=False, indent=2) + "\n"
    )

    body = build_matrix_block(summary, prefill) + build_survival_block(summary)
    doc = (
        '<!doctype html><html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>secret-eval — Обычный чат против скрытых рассуждений</title>'
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{FONTS_Q}&display=swap">'
        f'<style>{CSS}</style></head><body><main class="wrap">{body}</main></body></html>'
    )
    REPORT_PATH.write_text(doc)
    print(f"Built {REPORT_PATH} ({len(doc)} bytes).")


if __name__ == "__main__":
    main()
