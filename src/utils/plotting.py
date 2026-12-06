"""Plots for the energy model: one day (v0) and a multi-day window (v1)."""
import matplotlib.pyplot as plt

from config import params


def plot_day(result: dict, save_path: str = "v0_clear_sky.png") -> None:
    """Power and SoC over one day (v0)."""
    times = result["times"]
    fig, ax_power = plt.subplots(figsize=(9, 5))

    ax_power.plot(times, result["pv_power"], label="PV generation (W)")
    ax_power.plot(times, result["load_power"], "--", label="Load (W)")
    ax_power.set_xlabel("Hour of day")
    ax_power.set_ylabel("Power (W)")
    ax_power.set_xlim(0, 24)
    ax_power.set_xticks(range(0, 25, 3))
    ax_power.set_ylim(bottom=0)
    ax_power.grid(True, alpha=0.3)

    ax_soc = ax_power.twinx()
    soc_pct = [s * 100 for s in result["soc"]]
    ax_soc.plot(times, soc_pct, color="tab:green", label="SoC (%)")
    ax_soc.axhline(
        params.MIN_SOC * 100, color="tab:red", lw=1, ls=":",
        label=f"Floor ({params.MIN_SOC * 100:.0f}%)",
    )
    ax_soc.set_ylabel("State of charge (%)")
    ax_soc.set_ylim(0, 105)

    # One legend for both axes.
    lines = ax_power.get_lines() + ax_soc.get_lines()
    ax_power.legend(lines, [ln.get_label() for ln in lines], loc="upper left")

    fig.tight_layout()
    fig.savefig(save_path, dpi=110)
    plt.close(fig)
    print(f"Graphic generated: {save_path}")


def plot_persistence(result: dict, save_path: str = "v1_persistence.png") -> None:
    """SoC over a multi-day window on PVGIS irradiance (v1)."""
    days = result["days_axis"]
    soc_pct = [s * 100 for s in result["soc_timeline"]]
    n_days = len(result["per_day"])

    pv = result["pv_timeline"]
    fig, ax = plt.subplots(figsize=(11, 5))

    # Shade the spans with zero PV output, i.e. night in the data.
    in_night = False
    start = 0.0
    for x, p_pv in zip(days, pv, strict=True):
        if p_pv <= 0.0 and not in_night:
            in_night, start = True, x
        elif p_pv > 0.0 and in_night:
            ax.axvspan(start, x, color="0.85", lw=0, zorder=0)
            in_night = False
    if in_night:
        ax.axvspan(start, days[-1], color="0.85", lw=0, zorder=0)

    ax.plot(days, soc_pct, color="tab:green", lw=1.8, label="SoC (%)", zorder=3)
    ax.axhline(
        params.MIN_SOC * 100, color="tab:red", lw=1.2, ls=":",
        label=f"Floor ({params.MIN_SOC * 100:.0f}%)", zorder=2,
    )

    ax.set_xlabel("Day of window (UTC)")
    ax.set_ylabel("State of charge (%)")
    ax.set_xlim(0, n_days)
    ax.set_xticks(range(0, n_days + 1))
    ax.set_ylim(0, 105)
    ax.grid(True, axis="y", alpha=0.3)
    ax.legend(loc="upper right")

    fig.tight_layout()
    fig.savefig(save_path, dpi=110)
    plt.close(fig)
    print(f"Graphic generated: {save_path}")
