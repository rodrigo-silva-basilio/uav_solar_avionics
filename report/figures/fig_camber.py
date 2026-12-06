"""Section geometry and curvature factor, fig_camber.pdf.

Left: the NACA four-digit section of pdu_camber.py with the two cell rows
(x/c 0.07 to 0.93) and their mean normals. Right: TABLE_ETA of
camber_factor.py at three diffuse fractions. Run from the repository root:

    PYTHONPATH=. python report/figures/fig_camber.py
"""
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from src.analysis.camber_factor import (TABLE_DIFFUSE, TABLE_ELEVATION,  # noqa: E402
                                        TABLE_ETA)
from src.analysis.pdu_camber import (SECTION_CAMBER, SECTION_CAMBER_POS,  # noqa: E402
                                     SECTION_THICKNESS, row_tilts_deg,
                                     upper_surface)

for f in ["/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
          "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"]:
    font_manager.fontManager.addfont(f)
plt.rcParams.update({
    "font.family": "Liberation Serif", "pdf.fonttype": 42,
    "font.size": 8.5, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6,
})

ROW_START, ROW_END = 0.07, 0.93

fig, (left, right) = plt.subplots(1, 2, figsize=(5.915, 2.5),
                                  gridspec_kw={"width_ratios": [1.25, 1]})

# Upper surface plus a symmetric-thickness lower line, for the outline only.
x_up, y_up = upper_surface()
xs = np.linspace(0.0, 1.0, 400)
t = SECTION_THICKNESS
half = 5 * t * (0.2969 * np.sqrt(xs) - 0.1260 * xs - 0.3516 * xs**2
                + 0.2843 * xs**3 - 0.1015 * xs**4)
m, p = SECTION_CAMBER, SECTION_CAMBER_POS
mean = np.where(xs < p, m / p**2 * (2 * p * xs - xs**2),
                m / (1 - p)**2 * ((1 - 2 * p) + 2 * p * xs - xs**2))
left.plot(x_up, y_up, color="0.1", linewidth=0.9)
left.plot(xs, mean - half, color="0.1", linewidth=0.9)

edges = np.linspace(ROW_START, ROW_END, 3)
for k, tilt in enumerate(row_tilts_deg(ROW_START, ROW_END)):
    lo, hi = edges[k], edges[k + 1]
    sel = (x_up >= lo) & (x_up <= hi)
    left.plot(x_up[sel], y_up[sel], color="0.1", linewidth=2.6)
    xm = 0.5 * (lo + hi)
    ym = np.interp(xm, x_up, y_up)
    beta = np.deg2rad(tilt)
    # Positive tilt faces forward, and the leading edge is drawn on the left.
    left.annotate("", xy=(xm - 0.22 * np.sin(beta), ym + 0.22 * np.cos(beta)),
                  xytext=(xm, ym),
                  arrowprops={"arrowstyle": "-|>", "linewidth": 0.8,
                              "color": "0.1"})
    left.text(xm - 0.22 * np.sin(beta), ym + 0.24 * np.cos(beta),
              f"row {k + 1}", ha="center", va="bottom", fontsize=7.5)

left.annotate("sun", xy=(0.12, 0.13), xytext=(-0.05, 0.22), fontsize=7.5,
              arrowprops={"arrowstyle": "-|>", "linewidth": 0.8,
                          "color": "0.4"})
left.set_title(f"Chordwise section, {SECTION_CAMBER:.0%} camber",
               fontsize=8.5)
left.set_xlim(-0.08, 1.05)
left.set_ylim(-0.12, 0.42)
left.set_aspect("equal")
left.axis("off")

eta = np.array(TABLE_ETA)
for frac, marker in [(0.0, "o"), (0.25, "s"), (0.5, "^")]:
    col = TABLE_DIFFUSE.index(frac)
    right.plot(TABLE_ELEVATION, eta[:, col], color="0.15", linewidth=0.8,
               marker=marker, markersize=2.5, label=f"diffuse {frac:.0%}")
right.set_xlim(0, 80)
right.set_ylim(0.4, 1.02)
right.set_xlabel("Solar elevation [deg]")
right.set_ylabel(r"$\eta_{\mathrm{camber}}$")
right.set_title("Curvature factor", fontsize=8.5)
right.grid(color="0.85", linewidth=0.5)
right.legend(loc="lower right", frameon=False, fontsize=7.5)

fig.tight_layout(pad=0.4)
fig.savefig(Path(__file__).with_name("fig_camber.pdf"))
