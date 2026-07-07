import matplotlib.pyplot as plt

from config import params

def plot_day(result: dict, save_path: str = "v0_clear_sky.png") -> None:
    times = result["times"]
    fig, ax_power = plt.subplots(figsize=(9, 5))

    # Eixo Esquerdo: Potência (Watts)
    ax_power.plot(times, result["pv_power"], label="PV generation (W)")
    ax_power.plot(times, result["load_power"], "--", label="Load (W)")
    ax_power.set_xlabel("Hour of day")
    ax_power.set_ylabel("Power (W)")
    ax_power.set_xlim(0, 24)
    ax_power.set_xticks(range(0, 25, 3))

    # Eixo Direito: Estado de Carga (SOC)
    ax_soc = ax_power.twinx()
    soc_pct = [s * 100 for s in result["soc"]]
    ax_soc.plot(times, soc_pct, color="tab:green", label="SoC (%)")
    ax_soc.axhline(params.MIN_SOC * 100, color="tab:red", lw=1, ls=":")
    ax_soc.set_ylabel("State of charge (%)")
    ax_soc.set_ylim(0, 100)

    # Agregação das Legendas
    lines = ax_power.get_lines() + ax_soc.get_lines()
    ax_power.legend(lines, [line.get_label() for line in lines], loc="upper left")

    fig.tight_layout()
    fig.savefig(save_path, dpi=110)
    print(f"Gráfico gerado com sucesso: {save_path}")