"""Fig. 3 of the paper: Proposition 3 as a network-level predictor. Each point is one year (mean over its three
snapshots and seeds 101-110) at one n: the difference to the top-up (C1) predicted from initial balances and widest
paths alone (horizontal) against the simulated difference (vertical), in pp of all payments, with 95% t-intervals
over seeds of the simulated difference. Reads analysis/predictor/pred_year_n.csv (scripts/analyze_predictor.py) and
writes analysis/predictor/fig_predictor.pdf. Run from the repository root:
    python scripts/analyze_predictor.py && python scripts/fig_predictor.py"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

plt.rcParams.update({"font.size": 9, "axes.labelsize": 9, "legend.fontsize": 8, "xtick.labelsize": 7,
                     "ytick.labelsize": 7, "axes.spines.top": False, "axes.spines.right": False,
                     "xtick.direction": "out", "ytick.direction": "out", "legend.frameon": False,
                     "pdf.fonttype": 42, "savefig.bbox": "tight", "savefig.dpi": 400})
yn = pd.read_csv("analysis/predictor/pred_year_n.csv")
ns = [500, 1000, 2000, 4000, 6400]
ramp = ["#c6dbef", "#6baed6", "#2171b5", "#08519c", "#08306b"]
fig, ax = plt.subplots(figsize=(3.5, 2.9), layout="constrained")
lim = (-3.3, 1.6)
ax.plot(lim, lim, color="#9a9a9a", lw=0.8, zorder=0)
ax.axhline(0, color="#d0d0d0", lw=0.6, zorder=0)
ax.axvline(0, color="#d0d0d0", lw=0.6, zorder=0)
for comp, mk in [("lifeline", "o"), ("adaptive", "^")]:
    for n, col in zip(ns, ramp):
        g = yn[yn.n == n]
        x, y = g[f"pred_{comp}_minus_c1"], g[f"obs_{comp}_minus_c1"]
        err = np.vstack([y - g[f"obs_{comp}_minus_c1_lo"], g[f"obs_{comp}_minus_c1_hi"] - y])
        ax.errorbar(x, y, yerr=err, fmt=mk, ms=4.2, mfc=col, mec="#202020", mew=0.5, ecolor="#808080",
                    elinewidth=0.6, capsize=0)
ax.set_xlim(lim)
ax.set_ylim(lim)
ax.set_aspect("equal")
ax.set_xlabel("Predicted difference to top-up (pp)")
ax.set_ylabel("Simulated difference to top-up (pp)")
h = [Line2D([], [], ls="", marker="o", mfc="white", mec="#202020", ms=4.2, label="Lifeline $-$ C1"),
     Line2D([], [], ls="", marker="^", mfc="white", mec="#202020", ms=4.2, label="Adaptive $-$ C1")]
h += [Line2D([], [], ls="", marker="s", mfc=c, mec="#202020", mew=0.4, ms=4.2, label=f"$n$={n:,}")
      for n, c in zip(ns, ramp)]
ax.legend(handles=h, loc="upper left", bbox_to_anchor=(1.01, 1.0), handletextpad=0.3, borderaxespad=0,
          labelspacing=0.35)
fig.savefig("analysis/predictor/fig_predictor.pdf")
plt.close(fig)
print("wrote analysis/predictor/fig_predictor.pdf")
