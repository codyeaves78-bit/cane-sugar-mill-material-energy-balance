"""Manual end-to-end regression audit; run from the repository root."""

import io
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from apparent_to_true import apparent_to_true


STAGES = ("heat", "pan", "evap", "steam", "turb", "cool", "cond")
SCHEMES = {
    "FBDM": "FBDM (Four Boiling Double Magma)",
    "TBDM": "TBDM (Three Boiling Double Magma)",
    "3B": "3B (Three Boiling - Single Magma)",
    "2B": "2B (Two Boiling)",
}


def close(actual, expected, label, tolerance=1.0):
    if not math.isclose(actual, expected, rel_tol=1e-8, abs_tol=tolerance):
        raise AssertionError(f"{label}: {actual:,.3f} != {expected:,.3f}")


def widget(elements, label):
    matches = [item for item in elements if item.label == label]
    if len(matches) != 1:
        raise AssertionError(f"Expected one {label!r} widget, found {len(matches)}")
    return matches[0]


def run_app():
    app = AppTest.from_file("../streamlit_app.py", default_timeout=120).run()
    assert not app.exception, [item.message for item in app.exception]
    return app


def solve(app):
    widget(app.button, "🔄 Solve Entire Plant").click().run()
    assert not app.exception, [item.message for item in app.exception]
    return app.session_state["solved"]


def check_solved(app, name, workbook=False):
    solved = app.session_state["solved"]
    failed = {stage: solved.get(f"{stage}_error") for stage in STAGES
              if not solved.get(f"{stage}_ok")}
    assert not failed, f"{name}: stage failures: {failed}"
    assert not app.error, f"{name}: UI errors: {[item.value for item in app.error]}"

    mills = solved["mills"]
    for component, balance in mills.balance_check.items():
        close(balance["diff_tph"], 0, f"{name} mill {component}", 0.01)
    for component, difference in solved["clar"].balance_check["difference"].items():
        close(difference, 0, f"{name} clarification {component}", 1.0)

    floor = solved["pan_floor"]
    syrup = floor.syrup
    sugar = floor.total_raw_sugar
    molasses = getattr(floor, "_final_molasses_out", None)
    if molasses is None:
        molasses = floor.C_centrifugals.molasses_stream
    water = floor.total_water.flow_lb_per_hr
    vapor = sum(pan.water_evaporated_lb_hr for pan in floor._pans)
    close(syrup.flow_lb_per_hr + water,
          sugar.flow_lb_per_hr + molasses.flow_lb_per_hr + vapor,
          f"{name} pan mass", 2.0)
    close(syrup.solids_flow, sugar.solids_flow + molasses.solids_flow,
          f"{name} pan solids", 2.0)
    close(syrup.pol_flow, sugar.pol_flow + molasses.pol_flow,
          f"{name} pan pol", 2.0)

    pre = solved["pre_3"]
    sets = solved["evap_station"]
    feed = pre.juice_out if pre else solved["cj_after_heat"]
    close(sum(evap.juice_in.flow_lb_per_hr for evap in sets),
          feed.flow_lb_per_hr, f"{name} evaporator feed", 2.0)
    for evap in sets:
        syrup_out = evap.evaporator_list[-1].juice_side_out
        close(evap.juice_in.solids_flow, syrup_out.solids_flow,
              f"{name} {evap.name} solids", 2.0)
        close(evap.juice_in.flow_lb_per_hr - syrup_out.flow_lb_per_hr,
              sum(effect.vapor_out.flow_lb_per_hr for effect in evap.evaporator_list),
              f"{name} {evap.name} evaporation", 2.0)
        for index, effect in enumerate(evap.evaporator_list):
            close(effect.juice_side_in.flow_lb_per_hr,
                  effect.juice_side_out.flow_lb_per_hr + effect.vapor_out.flow_lb_per_hr,
                  f"{name} {evap.name} effect {index + 1} mass", 0.1)
            assert effect.juice_side_out.flow_lb_per_hr > 0
            assert effect.calandria_side.flow_lb_per_hr > 0
            assert math.isfinite(effect.heat_duty_btu_per_hr)
            assert effect.heat_duty_btu_per_hr > 0
            assert effect.heat_xfer_U > 0
            assert effect.calandria_side.sat_temp_deg_F > effect.juice_side_out.temp_deg_F
            if index:
                assert (evap.evaporator_list[index - 1].vapor_pressure_psia
                        > effect.vapor_pressure_psia)

    for grade in range(1, 5):
        close(solved[f"v{grade}_delivered"], solved[f"v{grade}_demand"],
              f"{name} V{grade} supply", 2.0)
    sources = solved["evap_set_steam_sources"]
    exhaust_sets = sum(evap.supply_steam.flow_lb_per_hr for evap in sets
                       if sources[evap.name] == "Exhaust")
    close(solved["exh_dict"]["Exhaust for Evaporators"], exhaust_sets,
          f"{name} evaporator exhaust")
    v1_sets = [evap for evap in sets if sources[evap.name] == "V1"]
    close(solved["v1_set_steam_demand"],
          sum(evap.supply_steam.flow_lb_per_hr for evap in v1_sets),
          f"{name} V1 set demand")
    for evap in v1_sets:
        assert all(effect.vapor_bleed.flow_lb_per_hr == 0 for effect in evap.evaporator_list)
    close(solved["total_exhaust_required"],
          sum(value for key, value in solved["exh_dict"].items()
              if key not in ("Total Exhaust Required",)),
          f"{name} total exhaust")
    close(solved["makeup_steam"],
          max(solved["total_exhaust_required"] - solved["exhaust_available"], 0),
          f"{name} exhaust makeup")
    close(solved["live_steam_total_lb_hr"],
          sum(value for key, value in solved["live_steam_dict"].items()
              if key != "Total Live Steam"),
          f"{name} total live steam")
    bagasse_burned = ((solved["live_steam_total_lb_hr"] + solved["makeup_steam"])
                       / solved["blrs"].steam_available_per_lb_bagasse)
    bagasse_excess = mills.bagasse_stream.flowrate_lb_hr - bagasse_burned
    bagasse_tables = [item.value for item in app.dataframe
                      if "Bagasse stream" in item.value.columns]
    assert len(bagasse_tables) == 1, f"{name}: excess bagasse table missing"
    bagasse_row = bagasse_tables[0].set_index("Bagasse stream").loc["Excess bagasse"]
    close(float(bagasse_row["lb/hr"].replace(",", "")), bagasse_excess,
          f"{name} bagasse excess display", 0.5)

    tower = solved["ctwrs"]
    close(tower.balance_check["diff_lb_hr"], 0, f"{name} cooling tower", 1.0)
    condensate = solved["condensate_balance"]
    close(condensate.dirty_condensate_dict["Evaporator Sets (V1-fed Effect 1s)"],
          sum(evap.clean_condensate for evap in v1_sets),
          f"{name} V1-fed condensate classification")
    close(condensate.total_clean_condensate_lb_hr + condensate.total_dirty_condensate_lb_hr,
          condensate.total_condensate_available_lb_hr, f"{name} condensate supply")
    close(condensate.total_condensate_required_lb_hr + condensate.total_well_water_required_lb_hr,
          condensate.total_water_demand_lb_hr, f"{name} water demand")
    purity_metrics = [item.value for item in app.metric
                      if item.label == "Estimated true purity (%)"]
    assert len(purity_metrics) == 1, f"{name}: true-purity tab missing"
    close(float(purity_metrics[0]), apparent_to_true(81.8, 35.5)["true_purity"],
          f"{name} true purity display", 0.005)

    if workbook:
        widget(app.button, "Build workbook").click().run()
        assert not app.exception, [item.message for item in app.exception]
        content = app.session_state["workbook_bytes"]
        assert len(content) > 100_000, f"{name}: workbook is unexpectedly small"
        book = load_workbook(io.BytesIO(content), data_only=False)
        errors = [(sheet.title, cell.coordinate, cell.value)
                  for sheet in book for row in sheet for cell in row
                  if cell.data_type == "e"]
        assert not errors, f"{name}: workbook error cells: {errors[:5]}"
        steam_sheet = book["Steam Summary"]
        steam_values = {steam_sheet.cell(row, 1).value: steam_sheet.cell(row, 2).value
                        for row in range(1, steam_sheet.max_row + 1)}
        for label, value in {**solved["live_steam_dict"], **solved["exh_dict"]}.items():
            close(steam_values[label], value, f"{name} workbook {label}", 0.01)
        close(steam_values["Exhaust available from turbines"],
              solved["exhaust_available"], f"{name} workbook exhaust available", 0.01)
        close(steam_values["Makeup required"], solved["makeup_steam"],
              f"{name} workbook exhaust makeup", 0.01)
        print(f"{name}: workbook {len(content):,} bytes, {len(book.sheetnames)} sheets")

    print(f"{name}: all stages and balances passed; "
          f"exhaust={solved['total_exhaust_required']:,.0f} lb/hr; "
          f"V1={solved['v1_demand']:,.0f} lb/hr")


def scenario(name, scheme="FBDM", edits=None, workbook=False):
    app = run_app()
    solve(app)
    if scheme != "FBDM" or edits:
        widget(app.radio, "Boiling scheme").set_value(SCHEMES[scheme])
        if edits:
            edits(app)
        app.run()
        solve(app)
    check_solved(app, name, workbook=workbook)
    return app


def set_number(app, label, value):
    widget(app.number_input, label).set_value(value)


def configure_flow_and_pressure(app):
    set_number(app, "Cane throughput (TPD)", 15_000.0)
    widget(app.radio, "Flow arrangement").set_value("series")
    set_number(app, "Pre steam pressure (psia)", 30.2)
    app.number_input(key="evap_set_0_Supply Steam (psia)").set_value(30.7)
    app.number_input(key="evap_set_1_Supply Steam (psia)").set_value(29.2)


def configure_syrup_and_cooling(app):
    app.number_input(key="syrup_brix").set_value(68.0)
    app.number_input(key="ct_downleg_delta_t").set_value(10.0)
    set_number(app, "Cool water temp (°F)", 80.0)
    set_number(app, "Blowdown (%)", 15.0)


def configure_three_sets(app):
    app.checkbox(key="evap_set_2_Active").set_value(True)


def configure_no_pre(app):
    widget(app.checkbox, "Pre-Evaporator active").set_value(False)


def configure_one_set(app):
    app.checkbox(key="evap_set_1_Active").set_value(False)


def configure_one_set_without_pre(app):
    configure_one_set(app)
    configure_no_pre(app)


def configure_v1_set(app):
    app.checkbox(key="evap_set_2_Active").set_value(True)
    app.selectbox(key="evap_set_2_Steam Source").set_value("V1")
    app.number_input(key="evap_set_2_Supply Steam (psia)").set_value(20.0)


def configure_v1_second_set(app):
    app.selectbox(key="evap_set_1_Steam Source").set_value("V1")
    app.number_input(key="evap_set_1_Supply Steam (psia)").set_value(20.0)


def configure_v1_third_set_without_pre(app):
    configure_v1_set(app)
    configure_no_pre(app)
    app.number_input(key="evap_set_2_Supply Steam (psia)").set_value(15.0)


def expect_evap_error(name, edits, expected_text):
    app = run_app()
    solve(app)
    edits(app)
    app.run()
    solved = solve(app)
    assert not solved["evap_ok"], f"{name}: evaporator unexpectedly solved"
    assert expected_text in solved["evap_error"], (name, solved["evap_error"])
    assert not app.exception
    print(f"{name}: rejected with {solved['evap_error']}")


def invalid_areas(app):
    app.text_input(key="evap_set_0_Effect Areas (ft², comma-sep)").set_value("oops")


def no_active_sets(app):
    for set_id in app.session_state["evap_set_ids"]:
        app.checkbox(key=f"evap_set_{set_id}_Active").set_value(False)


def impossible_v1_pressure(app):
    configure_v1_set(app)
    app.number_input(key="evap_set_2_Supply Steam (psia)").set_value(30.0)


def steam_below_last_effect(app):
    app.number_input(key="evap_set_0_Supply Steam (psia)").set_value(2.0)


if __name__ == "__main__":
    scenario("default FBDM", workbook=True)
    for scheme in ("TBDM", "3B", "2B"):
        scenario(f"default {scheme}", scheme=scheme, workbook=True)
    scenario("changed flow and steam pressures", edits=configure_flow_and_pressure)
    scenario("changed syrup and cooling water", edits=configure_syrup_and_cooling)
    scenario("three active sets", edits=configure_three_sets)
    scenario("one active set", edits=configure_one_set)
    scenario("one active set without Pre", edits=configure_one_set_without_pre)
    scenario("pre evaporator off", edits=configure_no_pre)
    scenario("V1-fed third set", edits=configure_v1_set, workbook=True)
    scenario("V1-fed second set", edits=configure_v1_second_set)
    scenario("V1-fed third set without Pre", edits=configure_v1_third_set_without_pre)
    expect_evap_error("malformed effect areas", invalid_areas, "could not convert string to float")
    expect_evap_error("no active evaporator sets", no_active_sets, "Activate at least one")
    expect_evap_error("V1 pressure too high", impossible_v1_pressure, "V1-fed set pressure")
    expect_evap_error("steam below last effect", steam_below_last_effect,
                      "supply steam pressure must exceed last-effect pressure")
