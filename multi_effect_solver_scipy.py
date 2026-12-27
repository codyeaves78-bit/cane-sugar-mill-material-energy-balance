"""
multi_effect_solver_scipy.py
============================

Root-based replacement for solve_evaporator_sets (multi_effect_solver_vers_2.py).

It balances juice flow across parallel evaporator sets so every set reaches the
same average U_ratio (U_calc / U_dessin), same as your fixed-point version -- but
with two swaps:

  * outer loop  : scipy.optimize.root on the juice fractions instead of the
                  fixed ``n_iterations`` damped fixed-point.
  * inner solve : EvaporatorSetSciPy.adjust_pressure_profile_scipy() instead of
                  the hand-rolled pressure loop.

These two changes are a PACKAGE DEAL, not independent options. root estimates its
Jacobian by nudging each fraction and watching the set U-averages move; if the
inner per-set solve only converges to ~1e-4 (the old solver's stdev threshold),
those nudges are buried in inner-solve noise and root fails. The scipy inner
solve converges to ~1e-10, giving the outer root a clean signal. Using root
outside the old inner solver does NOT work -- verified.

Measured on a 3-set station (4+4+3 effects): ~1.8x faster than the old baseline
(~111 ms vs ~205 ms) and it drives the U-average spread to ~1e-13 in ~8 residual
evaluations, versus the fixed-point stalling at ~8e-4 after 10 iterations.

Signature matches solve_evaporator_sets so it is a drop-in; the return value is
the same list of solved set objects (EvaporatorSetSciPy instances here).
"""

from time import time

import numpy as np
from scipy.optimize import root

from SugarStream import SugarStream
from SteamStream import EvaporatorSteam
from EvaporatorSet import EvaporatorSetSciPy


def solve_evaporator_sets_scipy(
    juice_brix: float,
    juice_purity: float,
    juice_flow_lb_per_hr: float,
    juice_temp_deg_F: float,
    set_configs: list,
    juice_pressure_psia: float = 40,
    juice_level_ft: float = 0,
    target_brix_out: float = 65,
    dessin_coefficient: float = 18000,
    liquid_level_ft: float = 2,
    injection_water_temp_F: float = 90,
    condenser_leg_temp_drop_F: float = 5,
    method: str = "hybr",
    bounded: bool = False,
    verbose: bool = True,
) -> list:
    """Balance juice across parallel evaporator sets with scipy.optimize.root.

    Parameters mirror solve_evaporator_sets. Two are new:

    method : str
        scipy.optimize.root method for the outer fraction solve. 'hybr' is the
        robust default.
    bounded : bool
        If True, use least_squares with fraction bounds (0, 1) instead of root.
        Only needed if the station is driven from arbitrary input that could
        start the fractions in a non-physical place; the weight-based initial
        guess used here is a good physical start, so the default (False) is fine
        for normal use.

    Returns
    -------
    list[EvaporatorSetSciPy]
        Solved set objects, in set_configs order. Call .neat_display() on any of
        them for the full effect-by-effect breakdown.

    Raises
    ------
    ValueError
        If inputs are nonphysical or the final solution fails balance and
        pressure-profile checks.
    """
    start = time()
    n_sets = len(set_configs)
    set_names = [cfg.get("name", f"Set {i + 1}") for i, cfg in enumerate(set_configs)]
    if n_sets == 0:
        raise ValueError("Activate at least one evaporator set.")
    if not np.isfinite(target_brix_out) or not juice_brix < target_brix_out < 100:
        raise ValueError("Target syrup brix must exceed inlet juice brix and remain below 100.")
    for name, cfg in zip(set_names, set_configs):
        areas = cfg["effect_areas_ft2"]
        steam_psia = cfg["supply_steam_psia"]
        last_psia = cfg["last_effect_psia"]
        if len(areas) == 0 or any(not np.isfinite(area) or area <= 0 for area in areas):
            raise ValueError(f"{name}: effect areas must all be positive.")
        if not np.isfinite(steam_psia) or not np.isfinite(last_psia) or last_psia <= 0 or steam_psia <= last_psia:
            raise ValueError(f"{name}: supply steam pressure must exceed last-effect pressure.")

    def validate_solutions(solved_sets):
        """Do not publish an unconverged or physically impossible juice split."""
        for evap in solved_sets:
            out = evap.evaporator_list[-1].juice_side_out
            flows = [evap.juice_in.flow_lb_per_hr, out.flow_lb_per_hr,
                     evap.supply_steam.flow_lb_per_hr, evap.U_ratio_avg]
            if any(not np.isfinite(value) or value <= 0 for value in flows):
                raise ValueError(f"{evap.name}: evaporator solve produced invalid flows or U ratio.")
            if not np.isfinite(out.brix) or abs(out.brix - evap.target_brix_out) > 0.05:
                raise ValueError(f"{evap.name}: evaporator solve missed the target syrup brix.")
            previous_pressure = evap.supply_steam.P_psia
            for effect in evap.evaporator_list:
                if (not np.isfinite(effect.vapor_pressure_psia)
                        or effect.vapor_pressure_psia >= previous_pressure
                        or not np.isfinite(effect.delta_T_juice_steam)
                        or effect.delta_T_juice_steam <= 0
                        or not np.isfinite(effect.juice_side_out.flow_lb_per_hr)
                        or effect.juice_side_out.flow_lb_per_hr <= 0
                        or not np.isfinite(effect.calandria_side.flow_lb_per_hr)
                        or effect.calandria_side.flow_lb_per_hr <= 0
                        or not np.isfinite(effect.vapor_out.flow_lb_per_hr)
                        or effect.vapor_out.flow_lb_per_hr < 0):
                    raise ValueError(f"{evap.name}: evaporator solve produced an invalid effect profile.")
                previous_pressure = effect.vapor_pressure_psia

    # ── 1. Clarified juice feed ───────────────────────────────────────────
    clarified_juice = SugarStream(
        brix=juice_brix, purity=juice_purity, flow_lb_per_hr=juice_flow_lb_per_hr,
        temp_deg_F=juice_temp_deg_F, pressure_psia=juice_pressure_psia,
        level_ft=juice_level_ft,
    )

    # ── 2. Seed juice fractions from HS×ΔP/n_eff weights (config-level) ────
    # Seed each set at CONSTRUCTION with its weighted share, not an equal split.
    # A small set initialized for a huge equal-split load starts with a wildly
    # off steam guess, and once the outer solve shrinks its fraction the stale
    # warm-start can walk solve_for_steam into a flat-brix region (zero secant
    # slope). Seeding with the real ballpark avoids that.
    cfg_weights = np.array([
        sum(c["effect_areas_ft2"]) / len(c["effect_areas_ft2"])
        * (c["supply_steam_psia"] - c["last_effect_psia"])
        for c in set_configs
    ], dtype=float)
    seed_fracs = cfg_weights / cfg_weights.sum()

    # ── 3. Build sets ─────────────────────────────────────────────────────
    sets = []
    for i, cfg in enumerate(set_configs):
        n_eff = len(cfg["effect_areas_ft2"])
        juice_i = SugarStream.copy(clarified_juice, flow_lb_per_hr=seed_fracs[i] * juice_flow_lb_per_hr)
        sets.append(EvaporatorSetSciPy(
            juice_in=juice_i,
            supply_steam=EvaporatorSteam(cfg["supply_steam_psia"]),
            last_effect_pressure_psia=cfg["last_effect_psia"],
            target_brix_out=cfg.get("target_brix_out", target_brix_out),
            effect_areas_ft2=cfg["effect_areas_ft2"],
            vapor_bleeds=cfg.get("vapor_bleeds", [0] * (n_eff - 1)),
            dessin_coefficient=cfg.get("dessin_coefficient", dessin_coefficient),
            liquid_level_ft=cfg.get("liquid_level_ft", liquid_level_ft),
            injection_water_temp_F=cfg.get("injection_water_temp_F", injection_water_temp_F),
            condenser_leg_temp_drop_F=cfg.get("condenser_leg_temp_drop_F", condenser_leg_temp_drop_F),
            name=set_names[i],
        ))

    # refine the starting fractions from the built objects (same formula, reads
    # the actual stored pressures) and warm up each set once so the outer solve
    # starts from good per-set steam values.
    set_weights = np.array([s.weight_for_init_distr for s in sets], dtype=float)
    fracs0 = set_weights / set_weights.sum()

    if verbose:
        header = "  ".join(f"{n}: {f:.4f}" for n, f in zip(set_names, fracs0))
        print(f"\nInitial fractions (HS x dP / n_eff):\n  {header}")

    # single set: nothing to balance
    if n_sets == 1:
        sets[0].juice_in.flow_lb_per_hr = juice_flow_lb_per_hr
        sets[0].adjust_pressure_profile_scipy()
        validate_solutions(sets)
        if verbose:
            print(f"\nSingle set -- no balancing needed  ({(time()-start)*1000:.1f} ms)")
        return sets

    # initial per-set solve (warm-up) at the seed fractions
    for i, evap in enumerate(sets):
        evap.juice_in.flow_lb_per_hr = float(fracs0[i]) * juice_flow_lb_per_hr
        evap.adjust_pressure_profile_scipy()

    # ── 3. Outer residual: equalize U_ratio_avg across sets ───────────────
    # Free unknowns are the first n_sets-1 fractions; the last set takes the
    # remainder so total juice is conserved by construction.
    def residuals(x_free):
        fracs = np.append(x_free, 1.0 - x_free.sum())
        for i, evap in enumerate(sets):
            evap.juice_in.flow_lb_per_hr = float(fracs[i]) * juice_flow_lb_per_hr
            evap.adjust_pressure_profile_scipy()      # tightly-converged inner solve
        u = np.array([s.U_ratio_avg for s in sets])
        return np.diff(u)                             # all equal <=> all diffs zero

    # ── 4. Solve the fraction split ───────────────────────────────────────
    if bounded:
        from scipy.optimize import least_squares
        sol = least_squares(residuals, fracs0[:-1], bounds=(0.0, 1.0))
        x = sol.x
        nfev = sol.nfev
    else:
        sol = root(residuals, fracs0[:-1], method=method, tol=1e-4)
        x = sol.x
        nfev = sol.nfev

    residuals(x)                                      # leave sets in converged state
    fracs = np.append(x, 1.0 - x.sum())

    if (not np.all(np.isfinite(fracs)) or np.any(fracs <= 0)
            or np.any(fracs >= 1)):
        raise ValueError(f"Evaporator juice distribution is invalid: {fracs}.")
    if not np.all(np.isfinite(sol.fun)) or np.max(np.abs(sol.fun)) > 0.001:
        raise ValueError(f"Evaporator juice distribution did not converge: {sol.message}")
    validate_solutions(sets)

    # ── 5. Summary ────────────────────────────────────────────────────────
    if verbose:
        elapsed = (time() - start) * 1000
        u = [s.U_ratio_avg for s in sets]
        print(f"\nConverged in {nfev} evals  ({elapsed:.1f} ms)")
        for i in range(n_sets):
            print(f"  {set_names[i]:<22}  {fracs[i]*100:6.2f}% of juice"
                  f"  ({fracs[i]*juice_flow_lb_per_hr:>12,.0f} lb/hr)"
                  f"  U_ratio_avg={u[i]:.6f}")
        print(f"  total fraction check: {fracs.sum():.6f}")

    return sets


if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore")
    solve_evaporator_sets_scipy(
        juice_brix=14, juice_purity=90, juice_flow_lb_per_hr=1_500_000,
        juice_temp_deg_F=220, juice_pressure_psia=40, target_brix_out=65,
        dessin_coefficient=18000, liquid_level_ft=2,
        set_configs=[
            {"name": "Set 1 (4-eff 25k ft2)", "effect_areas_ft2": [25000]*4,
             "supply_steam_psia": 30, "last_effect_psia": 2.4, "vapor_bleeds": [100000, 50000, 50000]},
            {"name": "Set 2 (4-eff 12k ft2)", "effect_areas_ft2": [12000]*4,
             "supply_steam_psia": 25, "last_effect_psia": 2.4, "vapor_bleeds": [50000, 20000]},
            {"name": "Set 3 (3-eff 11-9k ft2)", "effect_areas_ft2": [11000, 9000, 9000],
             "supply_steam_psia": 16, "last_effect_psia": 2.4, "vapor_bleeds": [50000]},
        ],
    )
