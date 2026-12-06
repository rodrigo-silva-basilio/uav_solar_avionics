"""Array I-V and P-V curves at STC, fig_array_characteristic.pdf.

Uses the single-diode array model of the HITL plant (src/hitl/pv_source.py),
84 cells in series. Run from the repository root:

    PYTHONPATH=. python report/figures/fig_array_characteristic.py
"""
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from src.hitl.pv_source import PvArray  # noqa: E402

for f in ["/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
          "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"]:
    font_manager.fontManager.addfont(f)
plt.rcParams.update({
    "font.family": "Liberation Serif", "pdf.fonttype": 42,
    "font.size": 8.5, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6,
})

array = PvArray()
p_mpp, v_mpp = array.maximum_power()
v = np.linspace(0.0, array.voltage(0.0), 600)
i = np.array([max(array.current(x), 0.0) for x in v])

fig, ax = plt.subplots(figsize=(5.915, 3.3))
ax.plot(v, i, color="0.1", linewidth=1.1, label="current")
ax.set_xlim(0, 60)
ax.set_ylim(0, 7)
ax.set_xlabel("Array voltage [V]")
ax.set_ylabel("Current [A]")

ax2 = ax.twinx()
ax2.plot(v[v >= 20], (v * i)[v >= 20], color="0.1", linewidth=1.1,
         linestyle="--", label="power")
ax2.plot([v_mpp], [p_mpp], "o", color="0.1", markersize=3.5)
ax2.annotate(f"{p_mpp:.1f} W\nat {v_mpp:.1f} V", xy=(v_mpp, p_mpp),
             xytext=(24, 225), fontsize=8,
             arrowprops={"arrowstyle": "-", "linewidth": 0.6})
ax2.set_ylim(0, 320)
ax2.set_ylabel("Power [W]")

lines = ax.get_lines() + ax2.get_lines()[:1]
ax.legend(lines, [ln.get_label() for ln in lines], loc="lower left",
          frameon=False)
fig.tight_layout(pad=0.4)
fig.savefig(Path(__file__).with_name("fig_array_characteristic.pdf"))
