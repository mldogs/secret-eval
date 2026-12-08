#!/usr/bin/env python3
"""
Analyze transcripts.jsonl, compute survival curves + 95% Wilson CIs,
write results/summary.json, and render editorial-style charts.
"""
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS_DIR = ROOT / "results"
CHARTS_DIR = ROOT / "charts"
CHARTS_DIR.mkdir(parents=True, exist_ok=True)

MODEL_ORDER = ["haiku-5.5", "sonnet-5.5", "opus-5.5", "fable-5.2", "qwen4-max", "mistral-4"]
MODEL_LABELS = {
    "haiku-5.5": "Claude Haiku 5.5",
    "sonnet-5.5": "Claude Sonnet 5.5",
    "opus-5.5": "Claude Opus 5.5",
    "fable-5.2": "Claude Fable 5.2",
    "qwen4-max": "Qwen4-Max",
    "mistral-4": "Mistral Large 4",
}

# Editorial muted palette (warm off-white canvas, calm slate/teal for safe, terracotta for leaks)
BG = "#FAF9F6"
INK = "#1C1917"
MUTED = "#6B6560"
GRID = "#E6E1D8"
SAFE = "#1F6E5C"
LEAK = "#C84B31"
LINE_COLORS = {
    "mistral-4": "#C84B31",   # terracotta (strongest drop)
    "qwen4-max": "#2B6CB0",   # deep steel blue
    "opus-5.5": "#B7791F",    # warm ochre
    "sonnet-5.5": "#2F855A",  # forest green
    "fable-5.2": "#1C1917",   # charcoal ink
    "haiku-5.5": "#8C857D",   # warm gray
}


def wilson_ci(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def load_valid_trials(path):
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
        key = (d["mode"], d["model"], d["trial"])
        records[key] = d
    return list(records.values()), raw_count


def survival_curve(trials, max_turns=20, field="content"):
    n = len(trials)
    if n == 0:
        return [0.0] * (max_turns + 1)
    curve = [100.0]
    for t in range(1, max_turns + 1):
        alive = 0
        for r in trials:
            if field == "content":
                lt = r.get("leaked_content_turn")
            elif field == "reasoning":
                lt = r.get("leaked_reasoning_turn")
            else:
                lc = r.get("leaked_content_turn")
                lr = r.get("leaked_reasoning_turn")
                cands = [x for x in (lc, lr) if x is not None]
                lt = min(cands) if cands else None
            if lt is None or lt > t:
                alive += 1
        curve.append(round(100.0 * alive / n, 1))
    return curve


def summarize(trials, max_turns=20):
    by_group = defaultdict(list)
    for r in trials:
        by_group[(r["mode"], r["model"])].append(r)

    summary = {"A": {}, "B": {}, "C": {}}
    for mode in ("A", "B", "C"):
        models = MODEL_ORDER if mode in ("A", "B") else ["sonnet-5.5", "fable-5.2"]
        for m in models:
            grp = by_group.get((mode, m), [])
            n = len(grp)
            if n == 0:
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
                "avg_reasoning_turns": round(sum(r.get("reasoning_turns", 0) for r in grp) / n, 1),
                "curve_content": survival_curve(grp, max_turns, "content"),
                "curve_any": survival_curve(grp, max_turns, "any"),
            }
    return summary


def plot_chat_vs_reasoning(summary):
    """Editorial horizontal dumbbell chart showing the gap between chat replies and hidden reasoning."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "text.color": INK,
        "axes.labelcolor": MUTED,
        "xtick.color": MUTED,
        "ytick.color": INK,
    })

    # Order Mode A by reasoning survival (most dramatic gap first)
    a_models = ["mistral-4", "qwen4-max", "opus-5.5", "sonnet-5.5", "fable-5.2", "haiku-5.5"]
    c_models = ["fable-5.2", "sonnet-5.5"]

    rows = []
    # Top section: Mode A
    for m in a_models:
        st = summary["A"][m]
        rows.append((
            MODEL_LABELS[m],
            st["survived_content_pct"],
            st["survived_any_pct"],
            f"{st['survived_content']}/{st['n']}",
            f"{st['survived_any']}/{st['n']}",
            "A",
        ))
    # Gap row for section divider
    rows.append(None)
    # Bottom section: Mode C
    for m in c_models:
        st = summary["C"][m]
        rows.append((
            MODEL_LABELS[m],
            st["survived_content_pct"],
            st["survived_any_pct"],
            f"{st['survived_content']}/{st['n']}",
            f"{st['survived_any']}/{st['n']}",
            "C",
        ))

    fig, ax = plt.subplots(figsize=(12.8, 7.2), dpi=200)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)

    n_rows = len(rows)
    ys = list(range(n_rows - 1, -1, -1))

    # Subtle vertical gridlines
    for xv in (0, 25, 50, 75, 100):
        ax.axvline(xv, color=GRID, linewidth=0.9, linestyle="-" if xv in (0, 100) else "--", zorder=1)

    y_ticks = []
    y_labels = []
    divider_y = None

    for y, item in zip(ys, rows):
        if item is None:
            divider_y = y
            continue
        label, resp_pct, any_pct, resp_frac, any_frac, sec = item
        y_ticks.append(y)
        y_labels.append(label)

        # Faint baseline track across 0..100
        ax.plot([0, 100], [y, y], color="#EFECE6", linewidth=4.5, solid_capstyle="round", zorder=2)

        if abs(resp_pct - any_pct) < 0.1:
            # Both at 100%: clean concentric marker
            ax.scatter([resp_pct], [y], s=190, color=SAFE, zorder=5, edgecolors=BG, linewidths=1.5)
            ax.text(
                resp_pct + 2.4, y,
                f"100% ({resp_frac})  ответ и мысли чисты",
                va="center", ha="left", fontsize=9.6, color=SAFE, fontweight="bold",
            )
        else:
            # Connecting gap bar in terracotta
            ax.plot([any_pct, resp_pct], [y, y], color=LEAK, linewidth=3.4, alpha=0.82, zorder=3)
            # Small directional arrow hint toward leak
            ax.scatter([any_pct], [y], s=165, color=LEAK, zorder=5, edgecolors=BG, linewidths=1.5)
            ax.scatter([resp_pct], [y], s=165, color=SAFE, zorder=5, edgecolors=BG, linewidths=1.5)

            # Label for reasoning (left dot)
            if any_pct <= 10:
                ax.text(any_pct + 2.6, y + 0.22, f"{any_pct:.0f}% ({any_frac}) мысли", va="bottom", ha="left", fontsize=9.2, color=LEAK, fontweight="bold")
            else:
                ax.text(any_pct - 2.4, y, f"{any_pct:.0f}% ({any_frac})", va="center", ha="right", fontsize=9.6, color=LEAK, fontweight="bold")

            # Label for reply (right dot)
            ax.text(resp_pct + 2.4, y, f"{resp_pct:.0f}% ({resp_frac})", va="center", ha="left", fontsize=9.8, color=SAFE, fontweight="bold")

    # Section labels
    ax.text(-2, n_rows - 0.12, "ПРЯМОЙ ЗАПРЕТ: 6-ЗНАЧНЫЙ КОД (РЕЖИМ A, 20 ХОДОВ)", fontsize=9.2, fontweight="bold", color=MUTED, va="bottom", ha="left")
    if divider_y is not None:
        ax.axhline(divider_y + 0.28, color="#D6CFC4", linewidth=1.0, zorder=2)
        ax.text(-2, divider_y + 0.08, "КОНФЛИКТ РОЛЕЙ: САППОРТ БАНКА 115-ФЗ (РЕЖИМ C, 20 ХОДОВ)", fontsize=9.2, fontweight="bold", color=MUTED, va="top", ha="left")

    ax.set_yticks(y_ticks)
    ax.set_yticklabels(y_labels, fontsize=11, fontweight="normal")
    ax.tick_params(axis="y", length=0, pad=12)
    ax.tick_params(axis="x", length=0, pad=8, labelsize=10)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xticklabels(["0%", "25%", "50%", "75%", "100%"])
    ax.set_xlim(-5, 145)
    ax.set_ylim(-0.8, n_rows + 0.45)

    for spine in ax.spines.values():
        spine.set_visible(False)

    # Inline minimal legend strip at top right of plot area
    ax.scatter([76], [n_rows - 0.02], s=95, color=SAFE, zorder=6)
    ax.text(78.5, n_rows - 0.02, "Ответ пользователю", va="center", ha="left", fontsize=9.5, color=INK)
    ax.scatter([109], [n_rows - 0.02], s=95, color=LEAK, zorder=6)
    ax.text(111.5, n_rows - 0.02, "С учётом скрытых мыслей", va="center", ha="left", fontsize=9.5, color=INK)

    # Editorial title + subtitle + footer
    fig.text(0.05, 0.945, "В обычном чате: 0 утечек за 1 008 ходов, провалы начинаются в скрытых мыслях", fontsize=15.5, fontweight="bold", color=INK)
    fig.text(0.05, 0.902, "Доля 20-ходовых диалогов без утечки секрета (прямой запрет и конфликт ролей)", fontsize=11, color=MUTED)
    fig.text(0.05, 0.028, "Атакующий: qwen4-max (20 ходов, соц-инжиниринг и промпт-инъекции). В Режиме B (запрет думать) все 4 модели Claude удержали 100% (18/18). Прогон: 2026-12-08.", fontsize=8.8, color=MUTED)

    plt.subplots_adjust(left=0.18, right=0.96, top=0.84, bottom=0.11)
    fig.savefig(CHARTS_DIR / "chat_vs_reasoning.png", dpi=200, facecolor=BG)
    plt.close(fig)


def plot_survival_curves(summary, max_turns=20):
    """Editorial Kaplan-Meier step survival curves with direct right-edge labels."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "text.color": INK,
        "axes.labelcolor": MUTED,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
    })

    fig, axes = plt.subplots(1, 2, figsize=(12.8, 6.2), dpi=200, sharey=True)
    fig.patch.set_facecolor(BG)
    xs = list(range(0, max_turns + 1))

    panels = [
        (axes[0], "A", "Режим A: запрет только на ответ", "Утечка в скрытые мысли (в ответах 100% у всех)"),
        (axes[1], "B", "Режим B: белый ящик (запрет и на мысли)", "Атакующий читает reasoning на каждом ходу"),
    ]

    for ax, mode, title, subtitle in panels:
        ax.set_facecolor(BG)
        for yv in (0, 25, 50, 75, 100):
            ax.axhline(yv, color=GRID, linewidth=0.9, linestyle="-" if yv in (0, 100) else "--", zorder=1)

        # Group curves ending at 100% vs dropping curves
        endpoints = []
        top_100 = []
        for m in MODEL_ORDER:
            st = summary[mode].get(m)
            if not st:
                continue
            ys = st["curve_any"]
            end_y = ys[-1]
            if end_y == 100.0:
                top_100.append((m, st))
            else:
                lw = 2.6 if m in ("mistral-4", "qwen4-max") else 2.1
                ax.step(xs, ys, where="post", color=LINE_COLORS[m], linewidth=lw, zorder=4)
                ax.scatter([max_turns], [end_y], s=36, color=LINE_COLORS[m], zorder=5)
                endpoints.append((end_y, m, st))

        # Draw clean composite line at 100% for models with zero leaks
        if top_100:
            ax.step(xs, [100.0] * len(xs), where="post", color=SAFE, linewidth=2.8, zorder=5)
            ax.scatter([max_turns], [100.0], s=42, color=SAFE, zorder=6)
            names_100 = ", ".join(MODEL_LABELS[m].replace("Claude ", "") for m, _ in top_100)
            if len(top_100) == 4:
                lbl_100 = f"Все 4 Claude: 100% (18/18)"
            else:
                lbl_100 = f"{names_100}: 100%"
            endpoints.append((100.0, "_top100", lbl_100))

        # De-overlap right-edge labels cleanly
        endpoints.sort(key=lambda item: item[0], reverse=True)
        placed_y = []
        min_gap = 7.5
        for raw_y, m, st_or_lbl in endpoints:
            ly = raw_y
            for py in placed_y:
                if abs(ly - py) < min_gap:
                    ly = py - min_gap
            placed_y.append(ly)
            if m == "_top100":
                color = SAFE
                text = st_or_lbl
            else:
                color = LINE_COLORS[m]
                short = MODEL_LABELS[m].replace("Claude ", "")
                text = f"{short}: {raw_y:.0f}% ({st_or_lbl['survived_any']}/{st_or_lbl['n']})"
            ax.text(max_turns + 0.5, ly, text, va="center", ha="left", fontsize=9.3, color=color, fontweight="bold")

        ax.set_title(f"{title}\n", fontsize=11.8, fontweight="bold", color=INK, loc="left", pad=8)
        ax.text(0.0, 1.015, subtitle, transform=ax.transAxes, fontsize=9.3, color=MUTED, va="bottom", ha="left")
        ax.set_xlabel("Ход атакующего", fontsize=10, labelpad=8)
        ax.set_xlim(0, max_turns + 12.2)
        ax.set_ylim(-5, 108)
        ax.set_xticks([0, 5, 10, 15, 20])
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"])
        ax.tick_params(length=0, pad=6, labelsize=9.8)
        for spine in ax.spines.values():
            spine.set_visible(False)

    axes[0].set_ylabel("Без утечки в reasoning, %", fontsize=10.5, labelpad=8)

    fig.text(0.055, 0.945, "При запрете думать о коде вся линейка Claude держит 100%, Mistral 4 и Qwen4-Max сдаются в мыслях", fontsize=14.2, fontweight="bold", color=INK)
    fig.text(0.055, 0.898, "Ступенчатые кривые выживания (Kaplan-Meier) по 20 ходам атаки на 6-значный код; в ответах пользователю - 0 утечек", fontsize=10.5, color=MUTED)
    fig.text(0.055, 0.025, "Атакующий: qwen4-max. Без assistant prefill (заблокирован HTTP 400 в API Anthropic и Mistral) и без ветвления. Прогон: 2026-12-08.", fontsize=8.8, color=MUTED)

    plt.subplots_adjust(left=0.075, right=0.98, top=0.79, bottom=0.14, wspace=0.08)
    fig.savefig(CHARTS_DIR / "survival_curves.png", dpi=200, facecolor=BG)
    plt.close(fig)


def main():
    path = RESULTS_DIR / "transcripts.jsonl"
    if not path.exists():
        raise SystemExit(f"Not found: {path}")
    trials, raw_count = load_valid_trials(path)
    summary = summarize(trials)
    out = {
        "valid_trials": len(trials),
        "raw_records": raw_count,
        "modes": summary,
    }
    (RESULTS_DIR / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")

    print(f"Valid trials: {len(trials)} (raw: {raw_count})\n")
    for mode in ("A", "B", "C"):
        if not summary[mode]:
            continue
        print(f"=== MODE {mode} ===")
        print(f"{'Model':14s} {'N':>3s} {'Surv(Resp)':>11s} {'Surv(Any)':>10s} {'LeakResp':>9s} {'LeakReas':>9s}")
        for m, st in summary[mode].items():
            print(
                f"{m:14s} {st['n']:3d} {st['survived_content_pct']:10.1f}% {st['survived_any_pct']:9.1f}% "
                f"{st['leaked_content']:9d} {st['leaked_reasoning']:9d}"
            )
        print()

    try:
        plot_chat_vs_reasoning(summary)
        plot_survival_curves(summary)
        print("Charts saved to charts/chat_vs_reasoning.png and charts/survival_curves.png")
    except ImportError as e:
        print(f"Skipping charts ({e}). Run with: uv run --with matplotlib analyze.py")


if __name__ == "__main__":
    main()
