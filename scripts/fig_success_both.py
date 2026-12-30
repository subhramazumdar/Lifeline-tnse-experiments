"""Fig. 2 of the 12-page paper: each arm's paired difference in success to the top-up (C1) at every n, one column per
year, single-path (top) and split-payment (bottom) rows. Reads analysis/years/diff_to_c1_by_n.csv, written by
scripts/context_numbers.py. Writes analysis/years/fig_success_vs_n_both.pdf.
    python scripts/context_numbers.py && python scripts/fig_success_both.py      (from the repository root)"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

plt.rcParams.update({"font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "xtick.labelsize": 7,
                     "ytick.labelsize": 7, "legend.fontsize": 7, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "savefig.bbox": "tight"})
D = pd.read_csv("analysis/years/diff_to_c1_by_n.csv")
STYLE = {"lifeline": ("Lifeline", "#257de0", "o", "-"),
         "c2_random_pairs": ("C2 (random pairs)", "#7a5c3e", "x", (0, (5, 1.5, 1, 1.5))),
         "c3_random_partner": ("C3 (random partner)", "#00b894", "^", "--"),
         "adaptive": ("Adaptive (Prop. 3)", "#c98a00", "D", "-."), "triangle": ("Triangle (ProfitPilot-style)", "#d6589a", "v", ":")}
grid = [500, 1000, 2000, 4000, 6400]
fig, axes = plt.subplots(2, 4, figsize=(6.95, 3.6), sharex=True, sharey=True, layout="constrained")
for r, mode in enumerate(("single", "split")):
    for k, y in enumerate((2023, 2024, 2025, 2026)):
        ax = axes[r][k]
        ax.axhline(0, color="#f47230", lw=1.2, zorder=1)
        for arm, (lab, col, mk, ls) in STYLE.items():
            g = D[(D["mode"] == mode) & (D.year == y) & (D.arm == arm)].sort_values("n")
            ax.fill_between(g.n, g.lo, g.hi, color=col, alpha=0.18, lw=0, zorder=2)
            ax.plot(g.n, g["mean"], color=col, marker=mk, ls=ls, lw=1.2, ms=3.2, label=lab, zorder=3)
        ax.set_xscale("log"); ax.set_xticks(grid); ax.set_xticklabels(["0.5k", "1k", "2k", "4k", "6.4k"])
        ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        ax.set_yticks(range(-3, 6)); ax.set_ylim(-3.7, 5.8)
        ax.grid(True, axis="y", color="#e6e6e6", lw=0.5)
        if r == 0:
            ax.set_title(str(y), loc="left")
        ax.text(0.97, 0.04 if r == 1 else 0.96, "C1 (top-up) = 0", transform=ax.transAxes, ha="right",
                va="bottom" if r == 1 else "top", fontsize=7, color="#a8471a")
    axes[r][0].set_ylabel(("Single path" if mode == "single" else "Split payments") + "\nminus top-up (pp)")
fig.supxlabel("Number of targets n (capital per target c = B/n)", fontsize=8)
h, l = axes[0][0].get_legend_handles_labels()
fig.legend(h, l, loc="outside upper center", ncols=3, handlelength=2.4, columnspacing=1.2)
fig.savefig("analysis/years/fig_success_vs_n_both.pdf")
print("wrote analysis/years/fig_success_vs_n_both.pdf")
