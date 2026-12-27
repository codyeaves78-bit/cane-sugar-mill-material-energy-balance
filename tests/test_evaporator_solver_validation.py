import unittest

from multi_effect_solver_scipy import solve_evaporator_sets_scipy


class EvaporatorSolverValidationTests(unittest.TestCase):
    def setUp(self):
        self.inputs = {
            "juice_brix": 14.0,
            "juice_purity": 88.0,
            "juice_flow_lb_per_hr": 100_000.0,
            "juice_temp_deg_F": 205.0,
            "target_brix_out": 65.0,
            "set_configs": [{
                "name": "Test Set",
                "effect_areas_ft2": [12_000.0, 12_000.0],
                "supply_steam_psia": 25.0,
                "last_effect_psia": 2.4,
            }],
            "verbose": False,
        }

    def test_supply_steam_must_exceed_last_effect(self):
        self.inputs["set_configs"][0]["supply_steam_psia"] = 2.0
        with self.assertRaisesRegex(ValueError, "supply steam pressure must exceed"):
            solve_evaporator_sets_scipy(**self.inputs)

    def test_effect_areas_must_be_positive(self):
        self.inputs["set_configs"][0]["effect_areas_ft2"] = [12_000.0, 0.0]
        with self.assertRaisesRegex(ValueError, "effect areas must all be positive"):
            solve_evaporator_sets_scipy(**self.inputs)

    def test_target_brix_must_exceed_feed(self):
        self.inputs["target_brix_out"] = 12.0
        with self.assertRaisesRegex(ValueError, "Target syrup brix must exceed"):
            solve_evaporator_sets_scipy(**self.inputs)


if __name__ == "__main__":
    unittest.main()
