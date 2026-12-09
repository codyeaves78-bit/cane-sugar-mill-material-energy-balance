"""
Standalone Streamlit app for the Pan Floor / Crystallization section of:
https://github.com/codyeaves78-bit/cane-sugar-mill-material-energy-balance

Place this file in the root directory of the cloned repository and run:
    streamlit run Jimmy_Pan_Floor_app.py
"""

import inspect
import io

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from Centrifugal import Centrifugal
from Crystallizer_and_Reheater import Crystallizer, Reheater
from FourBoilingDoubleMagma import FourBoilingDoubleMagma
from Pan import Pan
from SugarStream import SugarStream
from ThreeBoiling import ThreeBoiling
from ThreeBoilingDoubleMagma import ThreeBoilingDoubleMagma
from TwoBoiling import TwoBoiling
from excel_export import new_workbook
from pan_floor_streamlit_table import (
    COLUMNS as PAN_FLOOR_TABLE_COLUMNS,
    four_boiling_rows,
    massecuite_summary_table,
    steam_consumption_table,
    three_boiling_rows,
    three_boiling_single_magma_rows,
    two_boiling_rows,
)

STEAM_TYPES = ["Exhaust", "V1", "V2", "V3", "V4"]
WATER_LB_PER_GAL = 8.337
PAN_SOLVER_ITERATIONS = 20

SECTION_PALETTE = [
    "#e3f2fd", "#e8f5e9", "#fff8e1", "#f3e5f5", "#fbe9e7",
    "#e0f2f1", "#fce4ec", "#ede7f6", "#f1f8e9", "#e0f7fa",
    "#fff3e0", "#f9fbe7", "#efebe9", "#eceff1",
]


def _make_syrup_stream(
    flow_lb_per_hr: float,
    brix: float,
    purity: float,
    temp_deg_F: float,
) -> SugarStream:
    """Construct a SugarStream safely regardless of exact keyword parameter names."""
    sig = inspect.signature(SugarStream.__init__)
    kwargs = {}
    for pname, param in sig.parameters.items():
        if pname == "self":
            continue
        low = pname.lower()
        if "flow" in low:
            kwargs[pname] = float(flow_lb_per_hr)
        elif "brix" in low:
            kwargs[pname] = float(brix)
        elif "purity" in low:
            kwargs[pname] = float(purity)
        elif "temp" in low:
            kwargs[pname] = float(temp_deg_F)
        elif "name" in low:
            kwargs[pname] = "Syrup"
        elif param.default is inspect.Parameter.empty and "pol" in low:
            kwargs[pname] = float(brix) * float(purity) / 100.0
    return SugarStream(**kwargs)


def pan_editor(key: str, defaults: list[dict]) -> dict[str, Pan]:
    df = pd.DataFrame(defaults)
    edited = st.data_editor(
        df,
        hide_index=True,
        use_container_width=True,
        num_rows="fixed",
        key=key,
        column_config={
            "Steam Type": st.column_config.SelectboxColumn(options=STEAM_TYPES),
        },
    )
    pans: dict[str, Pan] = {}
    for _, row in edited.iterrows():
        pans[row["Grade"]] = Pan(
            feed_streams=None,
            heating_surface_ft2=float(row["Heating Surface (ft²)"]),
            inches_vacuum=float(row["Vacuum (in Hg)"]),
            supersaturation=float(row["Supersaturation"]),
            head_ft=float(row["Head (ft)"]),
            masse_brix=float(row["Masse Brix"]),
            ml_purity=float(row["Mother Liquor Purity"]),
            calandria_pressure_psia=float(row["Calandria (psia)"]),
            heat_loss_factor=float(row["Heat Loss Factor"]),
            steam_type=STEAM_TYPES.index(row["Steam Type"]),
            name=f"{row['Grade']} Pans",
        )
    return pans


def cen_editor(key: str, defaults: list[dict]) -> dict[str, Centrifugal]:
    df = pd.DataFrame(defaults)
    edited = st.data_editor(
        df,
        hide_index=True,
        use_container_width=True,
        num_rows="fixed",
        key=key,
    )
    cens: dict[str, Centrifugal] = {}
    for _, row in edited.iterrows():
        cens[row["Grade"]] = Centrifugal(
            massecuite=None,
            massecuite_flow_lb_hr=0,
            target_molasses_brix=float(row["Molasses Brix Out"]),
            purity_rise=float(row["Purity Rise"]),
            sugar_purity=float(row["Sugar Purity"]),
            sugar_moisture=float(row["Sugar Moisture"]),
            sugar_temp=float(row["Sugar Temp"]),
            molasses_temp=float(row["Molasses Temp"]),
            name=f"{row['Grade']} Centrifugals",
        )
    return cens


def main() -> None:
    st.set_page_config(
        page_title="Jimmy's Pan Floor & Crystallization",
        layout="wide",
    )

    st.title("Pan Floor & Crystallization Material & Energy Balance")
    st.caption(
        "Standalone Pan Floor app using the boiling-scheme solver from "
        "codyeaves78-bit/cane-sugar-mill-material-energy-balance."
    )

    # -----------------------------------------------------------------
    # 1. Boiling Scheme & Syrup Feed
    # -----------------------------------------------------------------
    scheme = st.radio(
        "Boiling scheme",
        [
            "FBDM (Four Boiling Double Magma)",
            "TBDM (Three Boiling Double Magma)",
            "3B (Three Boiling - Single Magma)",
            "2B (Two Boiling)",
        ],
        horizontal=True,
    )
    is_fbdm = scheme.startswith("FBDM")
    is_tbdm = scheme.startswith("TBDM")
    is_3b = scheme.startswith("3B")
    scheme_key = "FBDM" if is_fbdm else ("TBDM" if is_tbdm else ("3B" if is_3b else "2B"))

    st.markdown("**Syrup Feed & Mill Basis**")
    feed_mode = st.radio(
        "Syrup input method",
        ["Direct Syrup Flow (lb/hr)", "From Cane Grinding Rate (TPD)"],
        horizontal=True,
    )

    if feed_mode == "Direct Syrup Flow (lb/hr)":
        fc1, fc2, fc3, fc4, fc5 = st.columns(5)
        syrup_lb_hr = fc1.number_input(
            "Syrup flow (lb/hr)", value=350000.0, min_value=1000.0, step=5000.0, key="syrup_flow_direct"
        )
        syrup_brix = fc2.number_input(
            "Syrup Brix (%)", value=65.0, min_value=40.0, max_value=80.0, step=0.5, key="syrup_brix"
        )
        syrup_purity = fc3.number_input(
            "Syrup Purity (%)", value=85.0, min_value=50.0, max_value=99.0, step=0.5, key="syrup_purity"
        )
        syrup_temp_F = fc4.number_input(
            "Syrup Temp (°F)", value=135.0, min_value=80.0, max_value=212.0, step=1.0, key="syrup_temp"
        )
        cane_tpd = fc5.number_input(
            "Cane TPD (for ft³/ton cane)", value=20000.0, min_value=100.0, step=500.0, key="cane_tpd_direct"
        )
    else:
        fc1, fc2, fc3, fc4, fc5, fc6 = st.columns(6)
        cane_tpd = fc1.number_input(
            "Cane grinding rate (TPD)", value=20000.0, min_value=100.0, step=500.0, key="cane_tpd_calc"
        )
        cj_pct_cane = fc2.number_input(
            "Clarified juice % cane", value=105.0, min_value=50.0, max_value=150.0, step=1.0, key="cj_pct_cane"
        )
        cj_brix = fc3.number_input(
            "Clarified juice Brix (%)", value=15.0, min_value=8.0, max_value=25.0, step=0.25, key="cj_brix"
        )
        syrup_brix = fc4.number_input(
            "Syrup Brix (%)", value=65.0, min_value=40.0, max_value=80.0, step=0.5, key="syrup_brix"
        )
        syrup_purity = fc5.number_input(
            "Syrup Purity (%)", value=85.0, min_value=50.0, max_value=99.0, step=0.5, key="syrup_purity"
        )
        syrup_temp_F = fc6.number_input(
            "Syrup Temp (°F)", value=135.0, min_value=80.0, max_value=212.0, step=1.0, key="syrup_temp"
        )
        cj_lb_hr = (cane_tpd * 2000.0 / 24.0) * (cj_pct_cane / 100.0)
        syrup_lb_hr = cj_lb_hr * (cj_brix / syrup_brix)
        st.caption(
            f"Clarified juice: {cj_lb_hr:,.0f} lb/hr @ {cj_brix:.2f} Bx  →  "
            f"Syrup feed: {syrup_lb_hr:,.0f} lb/hr @ {syrup_brix:.2f} Bx"
        )

    syrup = _make_syrup_stream(
        flow_lb_per_hr=syrup_lb_hr,
        brix=syrup_brix,
        purity=syrup_purity,
        temp_deg_F=syrup_temp_F,
    )

    # -----------------------------------------------------------------
    # 2. Global Pan Floor Settings
    # -----------------------------------------------------------------
    st.markdown("**Global pan floor settings**")
    ad1, ad2, ad3, ad4, ad5, ad6 = st.columns(6)
    pf_injection_water_temp_F = ad1.number_input(
        "Injection water temp (°F)", value=90.0, step=1.0, key="pf_inj_water"
    )
    pf_condenser_leg_temp_drop_F = ad2.number_input(
        "Condenser leg ΔT (°F)", value=5.0, step=0.5, key="pf_cond_leg"
    )
    pf_c_magma_brix = ad3.number_input("C magma brix", value=92.0, step=0.5, key="pf_c_magma_brix")
    pf_c_remelt_brix = ad4.number_input("C remelt brix", value=58.0, step=0.5, key="pf_c_remelt_brix")
    if not is_3b and scheme_key != "2B":
        pf_b_magma_brix = ad5.number_input("B magma brix", value=92.0, step=0.5, key="pf_b_magma_brix")
        pf_b_remelt_brix = ad6.number_input("B remelt brix", value=58.0, step=0.5, key="pf_b_remelt_brix")
    else:
        pf_b_magma_brix = pf_b_remelt_brix = None

    dil1, dil2 = st.columns(2)
    pf_a_mol_dilution_brix = dil1.number_input(
        "A molasses dilution brix", value=77.0, step=0.5, key="pf_a_mol_dilution_brix"
    )
    if scheme_key != "2B":
        pf_b_mol_dilution_brix = dil2.number_input(
            "B molasses dilution brix", value=77.0, step=0.5, key="pf_b_mol_dilution_brix"
        )
    else:
        pf_b_mol_dilution_brix = None

    # -----------------------------------------------------------------
    # 3. Pans & Centrifugals Editors
    # -----------------------------------------------------------------
    st.markdown("**Pans**")
    if is_fbdm:
        pan_defaults = [
            dict(Grade="A1", **{"Heating Surface (ft²)": 16000.0, "Vacuum (in Hg)": 23.5, "Supersaturation": 1.2,
                                "Head (ft)": 2.0, "Masse Brix": 92.0, "Mother Liquor Purity": 78.0,
                                "Calandria (psia)": 21.696, "Heat Loss Factor": 0.02, "Steam Type": "V1"}),
            dict(Grade="A2", **{"Heating Surface (ft²)": 6000.0, "Vacuum (in Hg)": 23.5, "Supersaturation": 1.2,
                                "Head (ft)": 2.0, "Masse Brix": 92.0, "Mother Liquor Purity": 75.0,
                                "Calandria (psia)": 21.696, "Heat Loss Factor": 0.02, "Steam Type": "V1"}),
            dict(Grade="B", **{"Heating Surface (ft²)": 7500.0, "Vacuum (in Hg)": 25.0, "Supersaturation": 1.2,
                               "Head (ft)": 2.0, "Masse Brix": 94.0, "Mother Liquor Purity": 58.0,
                               "Calandria (psia)": 29.696, "Heat Loss Factor": 0.05, "Steam Type": "Exhaust"}),
            dict(Grade="Grain", **{"Heating Surface (ft²)": 3000.0, "Vacuum (in Hg)": 25.5, "Supersaturation": 1.2,
                                   "Head (ft)": 2.0, "Masse Brix": 88.0, "Mother Liquor Purity": 48.0,
                                   "Calandria (psia)": 29.696, "Heat Loss Factor": 0.05, "Steam Type": "Exhaust"}),
            dict(Grade="C", **{"Heating Surface (ft²)": 12000.0, "Vacuum (in Hg)": 26.5, "Supersaturation": 1.2,
                               "Head (ft)": 2.0, "Masse Brix": 95.5, "Mother Liquor Purity": 38.0,
                               "Calandria (psia)": 21.696, "Heat Loss Factor": 0.05, "Steam Type": "V1"}),
        ]
        cen_defaults = [
            dict(Grade="A1", **{"Molasses Brix Out": 80.0, "Purity Rise": 0.0, "Sugar Purity": 99.7,
                                "Sugar Moisture": 0.2, "Sugar Temp": 150.0, "Molasses Temp": 145.0}),
            dict(Grade="A2", **{"Molasses Brix Out": 80.0, "Purity Rise": 0.0, "Sugar Purity": 99.3,
                                "Sugar Moisture": 0.2, "Sugar Temp": 150.0, "Molasses Temp": 145.0}),
            dict(Grade="B", **{"Molasses Brix Out": 82.0, "Purity Rise": 0.0, "Sugar Purity": 92.0,
                               "Sugar Moisture": 5.0, "Sugar Temp": 150.0, "Molasses Temp": 145.0}),
            dict(Grade="C", **{"Molasses Brix Out": 82.0, "Purity Rise": 0.0, "Sugar Purity": 82.0,
                               "Sugar Moisture": 5.0, "Sugar Temp": 150.0, "Molasses Temp": 145.0}),
        ]
    elif is_tbdm or is_3b:
        pan_defaults = [
            dict(Grade="A", **{"Heating Surface (ft²)": 22500.0, "Vacuum (in Hg)": 23.5, "Supersaturation": 1.2,
                               "Head (ft)": 2.0, "Masse Brix": 92.0, "Mother Liquor Purity": 76.0,
                               "Calandria (psia)": 21.696, "Heat Loss Factor": 0.02, "Steam Type": "V1"}),
            dict(Grade="B", **{"Heating Surface (ft²)": 7500.0, "Vacuum (in Hg)": 25.0, "Supersaturation": 1.2,
                               "Head (ft)": 2.0, "Masse Brix": 94.0, "Mother Liquor Purity": 58.0,
                               "Calandria (psia)": 29.696, "Heat Loss Factor": 0.05, "Steam Type": "Exhaust"}),
            dict(Grade="Grain", **{"Heating Surface (ft²)": 3000.0, "Vacuum (in Hg)": 25.5, "Supersaturation": 1.2,
                                   "Head (ft)": 2.0, "Masse Brix": 88.0, "Mother Liquor Purity": 48.0,
                                   "Calandria (psia)": 29.696, "Heat Loss Factor": 0.05, "Steam Type": "Exhaust"}),
            dict(Grade="C", **{"Heating Surface (ft²)": 12000.0, "Vacuum (in Hg)": 26.5, "Supersaturation": 1.2,
                               "Head (ft)": 2.0, "Masse Brix": 95.5, "Mother Liquor Purity": 38.0,
                               "Calandria (psia)": 21.696, "Heat Loss Factor": 0.05, "Steam Type": "V1"}),
        ]
        cen_defaults = [
            dict(Grade="A", **{"Molasses Brix Out": 80.0, "Purity Rise": 0.0, "Sugar Purity": 99.7,
                               "Sugar Moisture": 0.2, "Sugar Temp": 150.0, "Molasses Temp": 145.0}),
            dict(Grade="B", **{"Molasses Brix Out": 82.0, "Purity Rise": 0.0, "Sugar Purity": 92.0,
                               "Sugar Moisture": 5.0, "Sugar Temp": 150.0, "Molasses Temp": 145.0}),
            dict(Grade="C", **{"Molasses Brix Out": 82.0, "Purity Rise": 0.0, "Sugar Purity": 82.0,
                               "Sugar Moisture": 5.0, "Sugar Temp": 150.0, "Molasses Temp": 145.0}),
        ]
    else:
        pan_defaults = [
            dict(Grade="A", **{"Heating Surface (ft²)": 22500.0, "Vacuum (in Hg)": 23.5, "Supersaturation": 1.2,
                               "Head (ft)": 2.0, "Masse Brix": 92.0, "Mother Liquor Purity": 70.0,
                               "Calandria (psia)": 21.696, "Heat Loss Factor": 0.02, "Steam Type": "V1"}),
            dict(Grade="Grain", **{"Heating Surface (ft²)": 3000.0, "Vacuum (in Hg)": 25.5, "Supersaturation": 1.2,
                                   "Head (ft)": 2.0, "Masse Brix": 88.0, "Mother Liquor Purity": 45.0,
                                   "Calandria (psia)": 29.696, "Heat Loss Factor": 0.05, "Steam Type": "Exhaust"}),
            dict(Grade="C", **{"Heating Surface (ft²)": 12000.0, "Vacuum (in Hg)": 26.5, "Supersaturation": 1.2,
                               "Head (ft)": 2.0, "Masse Brix": 95.5, "Mother Liquor Purity": 35.0,
                               "Calandria (psia)": 21.696, "Heat Loss Factor": 0.05, "Steam Type": "V1"}),
        ]
        cen_defaults = [
            dict(Grade="A", **{"Molasses Brix Out": 80.0, "Purity Rise": 0.0, "Sugar Purity": 99.4,
                               "Sugar Moisture": 0.3, "Sugar Temp": 150.0, "Molasses Temp": 145.0}),
            dict(Grade="C", **{"Molasses Brix Out": 78.0, "Purity Rise": 0.0, "Sugar Purity": 78.0,
                               "Sugar Moisture": 5.0, "Sugar Temp": 150.0, "Molasses Temp": 145.0}),
        ]

    pans = pan_editor(f"pan_editor_{scheme_key}", pan_defaults)
    st.markdown("**Centrifugals**")
    cens = cen_editor(f"cen_editor_{scheme_key}", cen_defaults)

    # -----------------------------------------------------------------
    # 4. C Crystallizer & Reheater
    # -----------------------------------------------------------------
    st.markdown("**C Crystallizer / Reheater** (low-grade cooling train)")
    cc1, cc2, cc3 = st.columns(3)
    cryst_temp_out = cc1.number_input("Crystallizer masse out (°F)", value=120.0, step=1.0)
    cryst_ml_purity_out = cc2.number_input("Crystallizer Mother Liquor Purity out (%)", value=38.0, step=1.0)
    reheat_temp_out = cc3.number_input("Reheater masse out (°F)", value=140.0, step=1.0)
    st.caption("Cooling water fixed 85→105°F, reheat water fixed 150→135°F.")

    C_crystallizers = Crystallizer(
        massecuite_in=None,
        massecuite_flow_lb_hr=0,
        masse_temp_out_deg_F=cryst_temp_out,
        ml_purity_out=cryst_ml_purity_out,
        water_temp_in_deg_F=85,
        water_temp_out_deg_F=105,
        name="C Crystallizers",
    )
    C_reheaters = Reheater(
        massecuite_in=None,
        massecuite_flow_lb_hr=0,
        masse_temp_out_deg_F=reheat_temp_out,
        water_temp_in_deg_F=150,
        water_temp_out_deg_F=135,
        name="C Reheaters",
    )

    # -----------------------------------------------------------------
    # 5. Split Fractions
    # -----------------------------------------------------------------
    st.markdown("**Split fractions**")
    if is_fbdm:
        s1, s2, s3, s4 = st.columns(4)
        syrup_to_A1 = s1.number_input("Syrup to A1 pans (%)", value=75.0, step=1.0)
        syrup_to_A2 = s2.number_input("Syrup to A2 pans (%)", value=20.0, step=1.0)
        a1_to_A2 = s3.number_input("A1 mol to A2 (%)", value=80.0, step=1.0)
        a1_to_grain = s4.number_input("A1 mol to grain (%)", value=3.0, step=1.0)
        s5, s6, s7, s8 = st.columns(4)
        a2_to_grain = s5.number_input("A2 mol to grain (%)", value=0.0, step=1.0)
        b_to_grain = s6.number_input("B mol to grain (%)", value=10.0, step=1.0)
        b_A1_footing = s7.number_input("B magma A1 footing (%)", value=10.0, step=1.0)
        b_A2_footing = s8.number_input("B magma A2 footing (%)", value=10.0, step=1.0)
        s9, _ = st.columns(2)
        c_B_footing = s9.number_input("C magma B footing (%)", value=84.0, step=1.0)
    elif is_tbdm:
        s1, s2, s3, s4 = st.columns(4)
        c_remelt = s1.number_input("C magma remelt (%)", value=16.0, step=1.0)
        b_remelt = s2.number_input("B magma remelt (%)", value=80.0, step=1.0)
        syrup_grain = s3.number_input("Syrup to grain (%)", value=1.0, step=1.0)
        a_to_grain = s4.number_input("A mol to grain (%)", value=3.0, step=1.0)
        s5, s6, s7, s8 = st.columns(4)
        b_to_grain = s5.number_input("B mol to grain (%)", value=10.0, step=1.0)
        a_top_off = s6.number_input("A mol top-off (%)", value=0.0, step=1.0)
        b_top_off = s7.number_input("B mol top-off (%)", value=0.0, step=1.0)
        c_top_off = s8.number_input("C mol top-off (%)", value=0.0, step=1.0)
        if b_top_off or c_top_off:
            st.caption(
                "Molasses top-off recycles already-boiled molasses back through its own pan – "
                "usually undesirable, since the extra pass raises color."
            )
    elif is_3b:
        s1, s2, s3, s4 = st.columns(4)
        c_magma_A_footing = s1.number_input("C magma A footing (%)", value=40.0, step=1.0)
        c_magma_B_footing = s2.number_input("C magma B footing (%)", value=40.0, step=1.0)
        syrup_grain = s3.number_input("Syrup to grain (%)", value=1.0, step=1.0)
        a_to_grain = s4.number_input("A mol to grain (%)", value=3.0, step=1.0)
        s5, s6, s7, s8 = st.columns(4)
        b_to_grain = s5.number_input("B mol to grain (%)", value=10.0, step=1.0)
        a_top_off = s6.number_input("A mol top-off (%)", value=0.0, step=1.0)
        b_top_off = s7.number_input("B mol top-off (%)", value=0.0, step=1.0)
        c_top_off = s8.number_input("C mol top-off (%)", value=0.0, step=1.0)
        st.caption(
            f"C magma remainder to remelt: {max(100.0 - c_magma_A_footing - c_magma_B_footing, 0.0):.1f}%"
        )
        if b_top_off or c_top_off:
            st.caption(
                "Molasses top-off recycles already-boiled molasses back through its own pan – "
                "usually undesirable, since the extra pass raises color."
            )
    else:
        s1, s2, s3, s4 = st.columns(4)
        c_remelt = s1.number_input("C magma remelt (%)", value=20.0, step=1.0)
        syrup_grain = s2.number_input("Syrup to grain (%)", value=1.0, step=1.0)
        syrup_to_C = s3.number_input("Syrup to C pans (%)", value=5.0, step=1.0)
        a_to_grain = s4.number_input("A mol to grain (%)", value=3.0, step=1.0)
        s5, s6 = st.columns(2)
        a_top_off = s5.number_input("A mol top-off (%)", value=30.0, step=1.0)
        c_top_off = s6.number_input("C mol top-off (%)", value=0.0, step=1.0)
        if c_top_off:
            st.caption(
                "Molasses top-off recycles already-boiled molasses back through its own pan – "
                "usually undesirable, since the extra pass raises color."
            )

    # -----------------------------------------------------------------
    # 6. Solve Button & Calculation
    # -----------------------------------------------------------------
    solve_clicked = st.button("Solve Pan Floor", type="primary")
    if solve_clicked or "pan_floor" not in st.session_state:
        try:
            if is_fbdm:
                pan_floor = FourBoilingDoubleMagma(
                    syrup=syrup,
                    A1_pans=pans["A1"], A2_pans=pans["A2"], B_pans=pans["B"], C_pans=pans["C"],
                    grain_pans=pans["Grain"],
                    A1_centrifugals=cens["A1"], A2_centrifugals=cens["A2"], B_centrifugals=cens["B"],
                    C_centrifugals=cens["C"],
                    C_crystallizers=C_crystallizers, C_reheaters=C_reheaters,
                    syrup_to_A1_pans_pct=syrup_to_A1, syrup_to_A2_pans_pct=syrup_to_A2,
                    a1_mol_to_A2_pct=a1_to_A2, a1_mol_to_grain_pct=a1_to_grain, a2_mol_to_grain_pct=a2_to_grain,
                    b_mol_to_grain_pct=b_to_grain, b_magma_A1_footing_pct=b_A1_footing,
                    b_magma_A2_footing_pct=b_A2_footing, c_magma_B_footing_pct=c_B_footing,
                    b_magma_brix=pf_b_magma_brix, c_magma_brix=pf_c_magma_brix,
                    b_remelt_brix=pf_b_remelt_brix, c_remelt_brix=pf_c_remelt_brix,
                    a1_mol_dilution_brix=pf_a_mol_dilution_brix,
                    a2_mol_dilution_brix=pf_a_mol_dilution_brix,
                    b_mol_dilution_brix=pf_b_mol_dilution_brix,
                    injection_water_temp_F=pf_injection_water_temp_F,
                    condenser_leg_temp_drop_F=pf_condenser_leg_temp_drop_F,
                    iterations=PAN_SOLVER_ITERATIONS,
                )
            elif is_tbdm:
                pan_floor = ThreeBoilingDoubleMagma(
                    syrup=syrup,
                    A_pans=pans["A"], B_pans=pans["B"], C_pans=pans["C"], grain_pans=pans["Grain"],
                    A_centrifugals=cens["A"], B_centrifugals=cens["B"], C_centrifugals=cens["C"],
                    C_crystallizers=C_crystallizers, C_reheaters=C_reheaters,
                    c_magma_remelt_pct=c_remelt, b_magma_remelt_pct=b_remelt, syrup_to_grain_pct=syrup_grain,
                    a_mol_to_grain_pct=a_to_grain, b_mol_to_grain_pct=b_to_grain, a_mol_top_off_pct=a_top_off,
                    b_mol_top_off_pct=b_top_off, c_mol_top_off_pct=c_top_off,
                    b_magma_brix=pf_b_magma_brix, c_magma_brix=pf_c_magma_brix,
                    b_remelt_brix=pf_b_remelt_brix, c_remelt_brix=pf_c_remelt_brix,
                    a_mol_dilution_brix=pf_a_mol_dilution_brix,
                    b_mol_dilution_brix=pf_b_mol_dilution_brix,
                    injection_water_temp_F=pf_injection_water_temp_F,
                    condenser_leg_temp_drop_F=pf_condenser_leg_temp_drop_F,
                    iterations=PAN_SOLVER_ITERATIONS,
                )
            elif is_3b:
                pan_floor = ThreeBoiling(
                    syrup=syrup,
                    A_pans=pans["A"], B_pans=pans["B"], C_pans=pans["C"], grain_pans=pans["Grain"],
                    A_centrifugals=cens["A"], B_centrifugals=cens["B"], C_centrifugals=cens["C"],
                    C_crystallizers=C_crystallizers, C_reheaters=C_reheaters,
                    c_magma_A_footing_pct=c_magma_A_footing, c_magma_B_footing_pct=c_magma_B_footing,
                    syrup_to_grain_pct=syrup_grain, a_mol_to_grain_pct=a_to_grain,
                    b_mol_to_grain_pct=b_to_grain, a_mol_top_off_pct=a_top_off,
                    b_mol_top_off_pct=b_top_off, c_mol_top_off_pct=c_top_off,
                    c_magma_brix=pf_c_magma_brix, c_remelt_brix=pf_c_remelt_brix,
                    a_mol_dilution_brix=pf_a_mol_dilution_brix,
                    b_mol_dilution_brix=pf_b_mol_dilution_brix,
                    injection_water_temp_F=pf_injection_water_temp_F,
                    condenser_leg_temp_drop_F=pf_condenser_leg_temp_drop_F,
                    iterations=PAN_SOLVER_ITERATIONS,
                )
            else:
                pan_floor = TwoBoiling(
                    syrup=syrup,
                    A_pans=pans["A"], C_pans=pans["C"], grain_pans=pans["Grain"],
                    A_centrifugals=cens["A"], C_centrifugals=cens["C"],
                    C_crystallizers=C_crystallizers, C_reheaters=C_reheaters,
                    c_magma_remelt_pct=c_remelt, syrup_to_grain_pct=syrup_grain, syrup_to_C_pct=syrup_to_C,
                    a_mol_to_grain_pct=a_to_grain, a_mol_top_off_pct=a_top_off, c_mol_top_off_pct=c_top_off,
                    c_magma_brix=pf_c_magma_brix, c_remelt_brix=pf_c_remelt_brix,
                    a_mol_dilution_brix=pf_a_mol_dilution_brix,
                    injection_water_temp_F=pf_injection_water_temp_F,
                    condenser_leg_temp_drop_F=pf_condenser_leg_temp_drop_F,
                    iterations=PAN_SOLVER_ITERATIONS,
                )
            st.session_state["pan_floor"] = pan_floor
            st.session_state["pan_scheme"] = scheme_key
            st.session_state["pan_cane_tpd"] = cane_tpd
            st.session_state["pan_error"] = None
            st.session_state.pop("pan_pfd_bytes", None)
        except Exception as exc:
            st.session_state["pan_floor"] = None
            st.session_state["pan_error"] = str(exc)

    # -----------------------------------------------------------------
    # 7. Results Display
    # -----------------------------------------------------------------
    pan_floor = st.session_state.get("pan_floor")
    if st.session_state.get("pan_error"):
        st.error(f"Pan floor failed to solve: {st.session_state['pan_error']}")
        return

    if pan_floor is None:
        return

    if st.session_state.get("pan_scheme") != scheme_key:
        st.info(
            f"Last solved as **{st.session_state.get('pan_scheme')}** — the boiling scheme above has "
            f"since changed to **{scheme_key}**. Click **Solve Pan Floor** to re-solve."
        )
        return

    st.divider()

    raw_sugar = pan_floor.total_raw_sugar
    final_molasses = getattr(pan_floor, "_final_molasses_out", pan_floor.C_centrifugals.molasses_stream)
    final_molasses_gal_per_day = (
        final_molasses.flow_lb_per_hr * 24.0 / (WATER_LB_PER_GAL * final_molasses.specific_gravity)
    )

    st.markdown(
        """<style>
        .st-key-pan_floor_summary_metrics [data-testid="stMetricValue"] { font-size: 1.1rem; }
        .st-key-pan_floor_summary_metrics [data-testid="stMetricLabel"] { font-size: 0.8rem; }
        .st-key-pan_floor_summary_metrics [data-testid="stMetricDelta"] { font-size: 0.8rem; }
        </style>""",
        unsafe_allow_html=True,
    )
    with st.container(key="pan_floor_summary_metrics"):
        m1, m2, m3 = st.columns(3)
        m1.metric(
            "Entering Syrup",
            f"{pan_floor.syrup.flow_lb_per_hr:,.0f} lb/hr",
            f"{pan_floor.syrup.brix:.2f} brix, {pan_floor.syrup.purity:.2f} purity",
            delta_color="off",
        )
        m2.metric(
            "Total Raw Sugar",
            f"{raw_sugar.flow_lb_per_hr:,.0f} lb/hr   |   {raw_sugar.flow_lb_per_hr * 24:,.0f} lb/day",
            f"{raw_sugar.pol:.2f} pol, {raw_sugar.purity:.2f} purity",
            delta_color="off",
        )
        m3.metric(
            "Total Final Molasses",
            f"{final_molasses.flow_lb_per_hr:,.0f} lb/hr  |  {final_molasses_gal_per_day:,.0f} Gal per day",
            f"{final_molasses.brix:.2f} brix, {final_molasses.purity:.2f} purity",
            delta_color="off",
        )

    tab_tables, tab_pfd, tab_export = st.tabs(["Balance Tables", "Process Flow Diagram", "Excel Export"])

    with tab_tables:
        st.markdown("**Massecuite Summary**")
        st.dataframe(
            massecuite_summary_table(pan_floor, st.session_state.get("pan_cane_tpd", cane_tpd)),
            use_container_width=True,
        )

        st.markdown("**Steam Consumption Table**")
        st.dataframe(steam_consumption_table(pan_floor), use_container_width=True)

        st.markdown("**Pan Floor Output Table**")
        if is_fbdm:
            pan_floor_rows = four_boiling_rows(pan_floor)
        elif is_tbdm:
            pan_floor_rows = three_boiling_rows(pan_floor)
        elif is_3b:
            pan_floor_rows = three_boiling_single_magma_rows(pan_floor)
        else:
            pan_floor_rows = two_boiling_rows(pan_floor)

        pan_floor_df = pd.DataFrame(pan_floor_rows, columns=PAN_FLOOR_TABLE_COLUMNS)
        section_order = list(dict.fromkeys(pan_floor_df["Section"]))
        section_colors = {s: SECTION_PALETTE[i % len(SECTION_PALETTE)] for i, s in enumerate(section_order)}

        def _section_row_style(row):
            color = section_colors.get(row["Section"])
            style = f"background-color: {color}; color: #1b1b1b" if color else ""
            return [style] * len(row)

        st.dataframe(
            pan_floor_df.style.apply(_section_row_style, axis=1),
            column_config={
                col: st.column_config.NumberColumn(format="%,.2f")
                for col in [
                    "Flow lb/hr", "Pol %", "Brix %", "Purity", "Pol lb/hr", "Brix lb/hr",
                    "Cu Ft./hr", "Specific Gravity", "Temperature",
                    "Crystal Content (Massecuite Only)",
                    "Predicted ML Purity (Birkett, Massecuite Only)",
                ]
            },
            use_container_width=True,
            hide_index=True,
        )

    with tab_pfd:
        if st.button("Generate Pan Floor PFD"):
            fig = pan_floor.generate_pfd(show=False)
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
            plt.close(fig)
            st.session_state["pan_pfd_bytes"] = buf.getvalue()

        if "pan_pfd_bytes" in st.session_state:
            st.image(st.session_state["pan_pfd_bytes"], use_container_width=True)

    with tab_export:
        wb = new_workbook()
        pan_floor.to_excel(wb)
        xlsx_buf = io.BytesIO()
        wb.save(xlsx_buf)
        st.download_button(
            label=f"Download {scheme_key} Pan Floor Excel Workbook",
            data=xlsx_buf.getvalue(),
            file_name=f"pan_floor_{scheme_key.lower()}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


if __name__ == "__main__":
    main()