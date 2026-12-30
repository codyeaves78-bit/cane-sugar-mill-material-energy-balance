import unittest

import pandas as pd

from table_display import format_rate_table


class RateTableDisplayTests(unittest.TestCase):
    def test_column_units_and_balance_checks(self):
        original = pd.DataFrame({
            "Stream": ["Feed", "Difference"],
            "Flow (lb/hr)": [1234567.89, -0.00001],
            "Bagasse (TPD)": [19000, 0.125],
            "Water (TPH)": [1234.567, 0.0],
            "Pressure (psia)": [29.7, 20.0],
        })
        shown = format_rate_table(original)
        self.assertEqual(shown.loc[0, "Flow (lb/hr)"], "1,234,568")
        self.assertEqual(shown.loc[1, "Flow (lb/hr)"], "0")
        self.assertEqual(shown.loc[0, "Bagasse (TPD)"], "19,000.00")
        self.assertEqual(shown.loc[0, "Water (TPH)"], "1,234.57")
        self.assertEqual(shown.loc[0, "Pressure (psia)"], 29.7)
        self.assertEqual(original.loc[0, "Flow (lb/hr)"], 1234567.89)

    def test_rate_rows_and_preformatted_values(self):
        original = pd.DataFrame({
            "Metric": ["Steam required (lb/hr)", "Cane (TPD)", "Temperature (°F)"],
            "Value": ["1,234,567.80", 19000, 212.56],
        })
        shown = format_rate_table(original)
        self.assertEqual(shown.loc[0, "Value"], "1,234,568")
        self.assertEqual(shown.loc[1, "Value"], "19,000.00")
        self.assertEqual(shown.loc[2, "Value"], "213")

    def test_heat_transfer_and_water_display_precision(self):
        original = pd.DataFrame({
            "Metric": ["Vapor h_fg (BTU/lb)", "U calc (BTU/hr·ft²·°F)",
                       "Avg U ratio (calc/Dessin)", "Injection Water (GPM)",
                       "Heating surface (ft²)", "Heat duty (BTU/hr)"],
            "Value": ["923.72", 256.51, 1.234, "1,234.56", 35000.4, 1234567.891],
        })
        shown = format_rate_table(original)
        self.assertEqual(shown["Value"].tolist(), [
            "924", "257", 1.234, "1,235", "35,000", "1,234,567.89"
        ])

        columns = pd.DataFrame({
            "Steam Temp (°F)": [220.56], "U (BTU/hr·ft²·°F)": [178.6],
            "GPM": [1250.4], "Duty (MM BTU/hr)": [12.345],
        })
        shown_columns = format_rate_table(columns)
        self.assertEqual(shown_columns.iloc[0].tolist(), ["221", "179", "1,250", "12.35"])

    def test_brix_pol_purity_and_percent_on_cane(self):
        original = pd.DataFrame({
            "Stream": ["Juice"],
            "Brix %": [12.5],
            "Pol %": [10.125],
            "Purity %": [88.5],
            "% on Cane": [7],
            "Pol lb/hr": [1234.6],
        })
        shown = format_rate_table(original)
        self.assertEqual(shown.iloc[0].tolist(), [
            "Juice", "12.50", "10.12", "88.50", "7.00", "1,235"
        ])

        rows = pd.DataFrame({"Metric": ["Brix (%)", "Pol", "Purity", "Wash water (% on cane)"],
                             "Value": [92, "84.567", 78.2, 5]})
        self.assertEqual(format_rate_table(rows)["Value"].tolist(),
                         ["92.00", "84.57", "78.20", "5.00"])

    def test_pan_volume_and_specific_gravity(self):
        columns = pd.DataFrame({
            "Cubic Ft/hr": ["1,234.56"],
            "Specific Gravity": [1.235],
        })
        self.assertEqual(format_rate_table(columns).iloc[0].tolist(), ["1,235", "1.24"])

        rows = pd.DataFrame({"Metric": ["Cu Ft./hr", "Specific Gravity"],
                             "Value": [1234.56, "1.235"]})
        self.assertEqual(format_rate_table(rows)["Value"].tolist(), ["1,235", "1.24"])

    def test_specific_heat_keeps_two_decimals_despite_fahrenheit_unit(self):
        rows = pd.DataFrame({
            "Metric": ["Juice cp (Btu/lb·°F)", "Syrup cp", "Specific heat (BTU/lb·°F)"],
            "Heater 1": ["0.9271", 0.834, 0.9964],
        })
        self.assertEqual(format_rate_table(rows)["Heater 1"].tolist(),
                         ["0.93", "0.83", "1.00"])

        columns = pd.DataFrame({"Juice cp (Btu/lb·°F)": [0.9271]})
        self.assertEqual(format_rate_table(columns).iat[0, 0], "0.93")


if __name__ == "__main__":
    unittest.main()
