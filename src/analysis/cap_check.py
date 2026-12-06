"""Effect of a harvest power cap on persistence.

Wraps each generation function in min(P, P_cap) and compares the v1
persistence run with and without the cap, using the same integrator, battery
model and SoC floor. The cap limits harvest only. The load can still exceed
P_cap from the battery, and a cap shows up through the SoC floor.

P_cap is in watts at the node returned by the generation function, i.e. array
output after the MPPT stage, where harvest enters the SoC balance.

Level 1 is the inductor thermal envelope calculated from datasheet figures
(inductor_envelope). Level 1.5 adds a measured thermal resistance. Only the
latter is used for a verdict in the report.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from src.model.simulation import simulate_persistence

GenerationFn = Callable[[float], float]


def cap_generation(gen_fn: GenerationFn, p_cap: float) -> GenerationFn:
    """Wrap a generation function with a harvest cap: min(P_MPP(t), P_cap)."""
    def capped(t: float) -> float:
        return min(gen_fn(t), p_cap)

    return capped


def _harvested_wh(run: dict) -> float:
    """Total harvested energy over the run, summed across day results."""
    return sum(d["generated_wh"] for d in run["per_day"])


def _first_floor_day(run: dict) -> int | None:
    """Zero-based index of the first day that reaches the SoC floor, or None."""
    for i, d in enumerate(run["per_day"]):
        if d["floor_hit"]:
            return i
    return None


def run_cap_check(
    profiles: Sequence[GenerationFn],
    p_cap: float,
    initial_soc: float | None = None,
) -> dict:
    """Run the v1 model without and with the cap and return the differences.

    Differential because the baseline already reaches the SoC floor, and a
    pass/fail reading of the capped run alone says nothing. Both runs start
    from the same initial_soc (MAX_SOC by default).
    """
    base = simulate_persistence(profiles, initial_soc)
    capped_profiles = [cap_generation(f, p_cap) for f in profiles]
    capped = simulate_persistence(capped_profiles, initial_soc)

    h_base = _harvested_wh(base)
    h_cap = _harvested_wh(capped)
    rel = (h_cap - h_base) / h_base if h_base else 0.0

    return {
        "p_cap_w": p_cap,
        # delta < 0 is energy removed at the peak.
        "harvested_wh": {
            "base": h_base,
            "capped": h_cap,
            "delta": h_cap - h_base,
            "rel_delta": rel,  # fraction of harvest above the cap (dimensionless)
        },
        "min_margin": {
            "base": base["min_margin"],
            "capped": capped["min_margin"],
            "delta": capped["min_margin"] - base["min_margin"],
        },
        "hours_at_floor": {
            "base": base["hours_at_floor"],
            "capped": capped["hours_at_floor"],
            "delta": capped["hours_at_floor"] - base["hours_at_floor"],
        },
        "unmet_wh": {
            "base": base["unmet_wh"],
            "capped": capped["unmet_wh"],
            "delta": capped["unmet_wh"] - base["unmet_wh"],
        },
        "first_floor_day": {
            "base": _first_floor_day(base),
            "capped": _first_floor_day(capped),
        },
        "persistent": {"base": base["persistent"], "capped": capped["persistent"]},
        "_base": base,      # full runs, retained for plotting and inspection
        "_capped": capped,
    }


def interpret_branch(
    res: dict,
    harvest_bite_rel: float = 0.01,
    margin_eps: float = 0.005,
    unmet_bite_rel: float = 0.05,
) -> dict:
    """Classify the effect of the cap, with a guard for a failing baseline.

    Parameters
    ----------
    harvest_bite_rel
        Fraction of harvest curtailed above which the cap counts as engaging.
    margin_eps
        Drop in the minimum SoC margin (fraction; 0.005 is 0.5 points) beyond
        which the cap counts as constraining persistence.
    unmet_bite_rel
        Relative growth in unmet energy above which the cap counts as
        constraining persistence, when the baseline has unmet energy.

    Notes
    -----
    If the baseline does not persist, there is nothing for the cap to degrade
    and the minimum SoC margin is pinned at the floor. No verdict is forced in
    that case, and the harvest curtailed is reported instead. Otherwise the
    thresholds are on magnitude, so that a single integration step at the
    floor does not flip the result.
    """
    h = res["harvested_wh"]
    bites_harvest = abs(h["rel_delta"]) > harvest_bite_rel

    if not res["persistent"]["base"]:
        return {
            "baseline_persists": False,
            "bites_harvest": bites_harvest,
            "bites_persistence": None,
            "branch": "INCONCLUSIVE: baseline non-persistent (branch ill-posed)",
            "harvest_curtailed_wh": -h["delta"],   # energy removed by the cap
            "unmet_delta_wh": res["unmet_wh"]["delta"],
            "note": (
                "The minimum SoC margin is saturated at the floor and does not "
                "discriminate. The honest measure of the cap cost is the "
                "harvested energy curtailed, not the in-window unmet-energy "
                "delta, which underestimates it over a short window."
            ),
        }

    u = res["unmet_wh"]
    base_unmet = u["base"]
    unmet_grows = (
        (u["delta"] / base_unmet) > unmet_bite_rel
        if base_unmet > 0
        else u["delta"] > 0
    )
    bites_persist = (res["min_margin"]["delta"] < -abs(margin_eps)) or unmet_grows

    if not bites_harvest and not bites_persist:
        branch = "does not constrain feasibility (cap never engages)"
    elif bites_harvest and not bites_persist:
        branch = (
            "does not constrain feasibility "
            "(curtails surplus only; persistence intact)"
        )
    else:
        branch = (
            "constrains feasibility "
            "(cap topples an otherwise-persistent mission)"
        )

    return {
        "baseline_persists": True,
        "bites_harvest": bites_harvest,
        "bites_persistence": bites_persist,
        "branch": branch,
    }


def print_cap_check(
    res: dict,
    harvest_bite_rel: float = 0.01,
    margin_eps: float = 0.005,
    unmet_bite_rel: float = 0.05,
) -> None:
    """Print a differential cap-check report and the branch verdict."""
    h, m = res["harvested_wh"], res["min_margin"]
    f, u = res["hours_at_floor"], res["unmet_wh"]
    ff = res["first_floor_day"]
    v = interpret_branch(res, harvest_bite_rel, margin_eps, unmet_bite_rel)

    print(f"=== CAP-CHECK  (P_cap = {res['p_cap_w']:.1f} W) ===")
    print(f"{'metric':<22}{'base':>14}{'capped':>14}{'delta':>14}")
    print("-" * 64)
    print(f"{'harvested [Wh]':<22}{h['base']:>14.1f}{h['capped']:>14.1f}"
          f"{h['delta']:>14.1f}")
    print(f"{'  (relative)':<22}{'':>14}{'':>14}{h['rel_delta']:>13.2%}")
    print(f"{'min SoC margin':<22}{m['base']:>14.4f}{m['capped']:>14.4f}"
          f"{m['delta']:>14.4f}")
    print(f"{'hours at floor':<22}{f['base']:>14.2f}{f['capped']:>14.2f}"
          f"{f['delta']:>14.2f}")
    print(f"{'unmet energy [Wh]':<22}{u['base']:>14.1f}{u['capped']:>14.1f}"
          f"{u['delta']:>14.1f}")
    print(f"{'first floor day':<22}{str(ff['base']):>14}{str(ff['capped']):>14}")
    print(f"{'persistent':<22}{str(res['persistent']['base']):>14}"
          f"{str(res['persistent']['capped']):>14}")
    print("-" * 64)

    if not v["baseline_persists"]:
        print("baseline persists:  False")
        print(f"harvest curtailed:  {v['harvest_curtailed_wh']:.1f} Wh "
              f"(energy-gap worsening)")
        print(f"unmet delta:        {v['unmet_delta_wh']:.1f} Wh "
              f"(in-window; underestimates the cap cost)")
        print(f"VERDICT: {v['branch']}")
        print(f"  note: {v['note']}")
    else:
        print(f"engages harvest:    {v['bites_harvest']}")
        print(f"constrains persist: {v['bites_persistence']}")
        print(f"VERDICT: {v['branch']}")

    print()
    print("NOTE: the provisional Level 1 figure is internal guidance, not a "
          "reportable verdict. The report uses the characterised Level 1.5 "
          "figure.")
