import matplotlib.pyplot as plt
from config import params


def plot_day(result: dict, save_path: str = "v0_clear_sky.png") -> None:
    times = result["times"]
    fig, ax_power = plt.subplots(figsize=(9, 5))

    # Left axis: power (W)
    ax_power.plot(times, result["pv_power"], label="PV generation (W)")
    ax_power.plot(times, result["load_power"], "--", label="Load (W)")
    ax_power.set_xlabel("Hour of day")
    ax_power.set_ylabel("Power (W)")
    ax_power.set_xlim(0, 24)
    ax_power.set_xticks(range(0, 25, 3))
    ax_power.set_ylim(bottom=0)
    ax_power.grid(True, alpha=0.3)

    # Right axis: state of charge (%)
    ax_soc = ax_power.twinx()
    soc_pct = [s * 100 for s in result["soc"]]
    ax_soc.plot(times, soc_pct, color="tab:green", label="SoC (%)")
    ax_soc.axhline(
        params.MIN_SOC * 100, color="tab:red", lw=1, ls=":", label="Floor (20%)"
    )
    ax_soc.set_ylabel("State of charge (%)")
    ax_soc.set_ylim(0, 105)

    # Merge legends from both axes.
    lines = ax_power.get_lines() + ax_soc.get_lines()
    ax_power.legend(lines, [ln.get_label() for ln in lines], loc="upper left")

    fig.tight_layout()
    fig.savefig(save_path, dpi=110)
    print(f"Graphic generated: {save_path}")
