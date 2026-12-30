"""Exercise successive solves in one Streamlit session (including failed solves)."""
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / 'streamlit_app.py'
STAGES = ('heat', 'pan', 'evap', 'steam', 'turb', 'cool', 'cond')


class SolveRefreshTests(unittest.TestCase):
    def widget(self, elements, label):
        matches = [item for item in elements if item.label == label]
        self.assertEqual(len(matches), 1, label)
        return matches[0]

    def solve(self, app, success=True):
        self.widget(app.button, '🔄 Solve Entire Plant').click().run()
        self.assertFalse(app.exception, [e.message for e in app.exception])
        solved = app.session_state['solved']
        if success:
            self.assertTrue(all(solved.get(f'{stage}_ok') for stage in STAGES),
                            {stage: solved.get(f'{stage}_error') for stage in STAGES})
        return solved

    def test_changed_inputs_repeat_solve_failure_and_recovery(self):
        app = AppTest.from_file(str(APP), default_timeout=120).run()
        self.solve(app)
        # Cached artifacts from the previous solve must be discarded.
        app.session_state['pfd_cache']['juice_heaters_png'] = b'old image'
        app.session_state['workbook_bytes'] = b'old workbook'
        changes = {
            'Cane throughput (TPD)': 18000.0,
            'Number of mills': 6,
            'Limed juice hot temp (°F)': 215.0,
            'Clarified juice temp (°F)': 200.0,
            'Syrup brix': 66.0,
            'Water in flow (lb/hr)': 750000.0,
            'Water in temp (°F)': 195.0,
            'Live steam generated (psig)': 190.0,
            'Makeup water temp (°F)': 75.0,
        }
        for label, value in changes.items():
            self.widget(app.number_input, label).set_value(value)
        solved = self.solve(app)
        self.assertEqual(app.session_state['pfd_cache'], {})
        self.assertNotIn('workbook_bytes', app.session_state)
        self.assertEqual(solved['juice_heaters'].juice_out.temp_deg_F, 215.0)
        for heater in solved['juice_heaters'].heaters:
            self.assertEqual(heater.juice_out_temp_degF, 215.0)
        self.assertEqual(solved['clar_juice_heater'].cold_stream.temp_deg_F, 200.0)
        self.assertEqual(solved['pan_floor'].syrup.brix, 66.0)
        self.assertEqual(self.widget(app.number_input, 'Target syrup brix').value, 66.0)
        self.assertEqual(len(solved['mill_trbs'].turbines), 6)
        self.assertAlmostEqual(solved['blrs'].psia, 190.0 + 14.696)
        self.assertEqual(solved['condensate_balance'].well_water_temp_F, 75.0)
        feed = next(d for d in solved['condensate_balance'].demands
                    if d.name == 'Boiler Feed Water')
        self.assertEqual((feed.flow_lb_hr, feed.temp_F), (750000.0, 195.0))
        # Check the actual heater output table, not only the cached object.
        tables = [item.value for item in app.dataframe
                  if 'Juice Temp Out (°F)' in item.value.index]
        self.assertEqual(tables[0].loc['Juice Temp Out (°F)'].tolist(), ['215', '215'])
        steam_before = solved['total_exhaust_required']
        solved = self.solve(app)
        self.assertAlmostEqual(solved['total_exhaust_required'], steam_before)

        # A new failed solve must not leave downstream objects accessible to PFDs.
        app.text_input(key='evap_set_0_Effect Areas (ft², comma-sep)').set_value('invalid')
        solved = self.solve(app, success=False)
        self.assertFalse(solved['evap_ok'])
        for key in ('da', 'knf_trbs', 'mill_trbs', 'misc_trbs', 'blrs',
                    'ctwrs', 'condensate_balance', 'exh_dict', 'vapor_check'):
            self.assertIsNone(solved.get(key), key)
        self.assertFalse(any(b.label == 'Generate Deaerator PFD' for b in app.button))
        app.text_input(key='evap_set_0_Effect Areas (ft², comma-sep)').set_value('25000,25000,25000,25000')
        self.solve(app)

        # The final series heater must follow the same target on successive solves.
        self.widget(app.radio, 'Flow arrangement').set_value('series').run()
        for target in (210.0, 220.0):
            self.widget(app.number_input, 'Limed juice hot temp (°F)').set_value(target)
            solved = self.solve(app)
            self.assertEqual(solved['juice_heaters'].juice_out.temp_deg_F, target)
            self.assertEqual(solved['juice_heaters'].heaters[0].juice_out_temp_degF, 180.0)


if __name__ == '__main__':
    unittest.main()
