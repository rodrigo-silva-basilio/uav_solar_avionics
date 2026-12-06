"""Window and year sweeps, fig_sweeps_pt.pdf (Portuguese).

Values are those of the window-sweep and year-sweep tables in Chapter 3
(tab:window-sweep, tab:year-sweep), from `python -m src.analysis.window_sweep`.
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
    "mathtext.fontset": "stix", "font.size": 8.5, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6,
})

days = [181, 196, 212, 227, 243, 258, 273, 288]
harvest = [13690, 12165, 12404, 9215, 10448, 6185, 6219, 5121]  # W h
unmet = [0, 0, 0, 367, 0, 1676, 1484, 1999]                     # W h
years = [2016, 2017, 2018, 2019, 2020]
p_sust = [52.7, 53.3, 50.2, 36.8, 36.8]                         # W

fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.64, 2.91),
                             gridspec_kw={"width_ratios": [1.25, 1]})

# Left: start-day sweep, harvest bars and unmet energy on a second axis.
x = range(len(days))
a1.bar(x, harvest, width=0.6, color="0.78", edgecolor="0.2", linewidth=0.5,
       label="energia recolhida")
a1.set_xticks(list(x))
a1.set_xticklabels([str(d) for d in days])
a1.set_ylabel("Energia [W h]")
a1.set_xlabel("Dia de início da janela")
a1.set_ylim(0, 17500)
a1.set_title("Varrimento de janela, 2020", fontsize=8.5)
b1 = a1.twinx()
b1.plot(list(x), unmet, color="black", marker="o", markersize=2.5,
        linewidth=0.8, linestyle="--", label="energia não fornecida")
b1.set_ylabel("Não fornecida [W h]")
b1.set_ylim(-70, 2450)
h1, l1 = a1.get_legend_handles_labels()
h2, l2 = b1.get_legend_handles_labels()
a1.legend(h1 + h2, l1 + l2, loc="upper center", bbox_to_anchor=(0.42, 1.0),
          fontsize=7.5, frameon=True, framealpha=1.0, edgecolor="0.6")

# Right: year sweep at the mission window, against the load.
a2.bar(range(len(years)), p_sust, width=0.6, color="0.78", edgecolor="0.2",
       linewidth=0.5)
a2.axhline(45, color="black", linestyle="--", linewidth=0.8)
a2.text(4.3, 45.8, "carga de 45 W", ha="right", va="bottom", fontsize=7.5,
        style="italic")
a2.set_xticks(range(len(years)))
a2.set_xticklabels([str(y) for y in years])
a2.set_ylim(0, 60)
a2.set_ylabel("Potência sustentável [W]")
a2.set_xlabel("Ano, janela fixa no dia 258")
a2.set_title("Varrimento de ano", fontsize=8.5)
fig.tight_layout(pad=0.4, w_pad=1.2)
fig.savefig("fig_sweeps_pt.pdf")
fig.savefig("fig_sweeps_pt_preview.png", dpi=110)
