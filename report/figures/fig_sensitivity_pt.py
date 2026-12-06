"""Sensitivity bar chart, fig_sensitivity_pt.pdf (Portuguese).

Amplitudes are the swings printed by `python -m src.analysis.sensitivity`
(Table 3.7, tab:sensitivity).
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

for f in ["/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
          "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"]:
    font_manager.fontManager.addfont(f)
plt.rcParams.update({
    "font.family": "Liberation Serif", "pdf.fonttype": 42,
    "font.size": 8.5, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6,
})

labels = ["Desajuste e cablagem", "Curvatura na direção da corda",
          "Capacidade da bateria", "Eficiência de conversão",
          "Eficiência de seguimento", "NOCT"]
amp = [186, 149, 137, 115, 114, 84]  # W h

fig, ax = plt.subplots(figsize=(5.915, 3.336))
y = list(range(len(labels)))[::-1]
ax.barh(y, amp, height=0.6, color="0.72", edgecolor="0.1", linewidth=0.6)
for yi, a in zip(y, amp, strict=True):
    ax.text(a + 8, yi, f"{a}", va="center", fontsize=8)
ax.set_yticks(y)
ax.set_yticklabels(labels)
ax.set_xlim(0, 250)
ax.set_ylim(-0.6, len(labels) - 0.2)
ax.set_xlabel("Variação da energia não fornecida ao longo da janela [W h]")
ax.grid(axis="x", color="0.85", linewidth=0.5)
ax.set_axisbelow(True)
ax.text(1.0, 1.01, "janela de missão: 1999 W h (fora da escala)", transform=ax.transAxes,
        ha="right", va="bottom", fontsize=7.5, style="italic")
fig.tight_layout(pad=0.4)
fig.savefig("fig_sensitivity_pt.pdf")
fig.savefig("fig_sensitivity_pt_preview.png", dpi=110)
