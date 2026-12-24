"""Exercise annotated PFDs against each model's runnable example."""
import ast
import importlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


class PanFloorDiagramTests(unittest.TestCase):
    def test_all_schemes(self):
        cases = [
            ('FourBoilingDoubleMagma', 'four_boiling_diagram', 5),
            ('ThreeBoilingDoubleMagma', 'three_boiling_diagram', 4),
            ('ThreeBoiling', 'three_boiling_single_magma_diagram', 4),
            ('TwoBoiling', 'two_boiling_diagram', 3),
        ]
        for model_name, diagram_name, pan_count in cases:
            with self.subTest(model=model_name):
                module = importlib.import_module(model_name)
                # Construct the existing engineering example without executing
                # its print, GUI, or workbook-export side effects.
                tree = ast.parse(Path(module.__file__).read_text())
                main = next(n for n in tree.body if isinstance(n, ast.If)
                            and '__name__' in ast.unparse(n.test))
                assignment = next(n for n in main.body if isinstance(n, ast.Assign)
                                  and any(isinstance(t, ast.Name) and t.id == 'pan_floor'
                                          for t in n.targets))
                namespace = vars(module).copy()
                exec(compile(ast.Module(body=[assignment], type_ignores=[]),
                             model_name, 'exec'), namespace)
                floor = namespace['pan_floor']
                diagram = importlib.import_module(diagram_name)
                before = diagram._collect_streams(floor)
                _, _, (water, evaporation) = diagram._collect_water(floor)
                with tempfile.TemporaryDirectory() as tmp:
                    for tables in (False, True):
                        fig = floor.generate_pfd(show=False, include_table=tables)
                        try:
                            self.assertEqual(fig.dpi, 100)
                            self.assertEqual(len(fig.axes), 3 if tables else 1)
                            fig.canvas.draw()
                            texts = [t.get_text() for t in fig.axes[0].texts]
                            self.assertEqual(sum('Massecuite [' in t for t in texts), pan_count)
                            summary = next(t for t in texts if 'Fresh water:' in t)
                            self.assertIn(f'{water:,.0f} lb/hr', summary)
                            self.assertIn(f'{evaporation:,.0f} lb/hr', summary)
                            self.assertIn('Pan heating steam', summary)
                            for number, _, flow, brix, purity in before:
                                matching = [t for t in texts if f'[{number}]\n' in t]
                                for text in matching:
                                    self.assertIn(f'{flow:,.0f} lb/hr', text)
                                    self.assertIn(f'Brix: {brix:.2f}%', text)
                                    self.assertIn(f'Purity: {purity:.1f}%', text)
                            if tables:
                                cells = fig.axes[2].tables[0].get_celld()
                                values = [cell.get_text().get_text() for cell in cells.values()]
                                self.assertIn('TOTAL', values)
                                pans = [getattr(floor, name) for name in
                                        ('A1_pans', 'A2_pans', 'A_pans', 'B_pans', 'grain_pans', 'C_pans')
                                        if hasattr(floor, name)]
                                self.assertIn(f'{sum(p.steam_flow_lb_hr for p in pans):,.0f}', values)
                        finally:
                            plt.close(fig)
                    with patch('matplotlib.figure.Figure.savefig') as save:
                        fig = floor.generate_pfd(show=False, save_path='example.png',
                                                 display_dpi=80, export_dpi=200)
                        self.assertEqual(fig.dpi, 80)
                        self.assertEqual(save.call_args.kwargs['dpi'], 200)
                        plt.close(fig)
                    for extension in ('pdf', 'svg'):
                        path = Path(tmp) / f'diagram.{extension}'
                        fig = floor.generate_pfd(show=False, save_path=path)
                        plt.close(fig)
                        self.assertGreater(path.stat().st_size, 1000)
                self.assertEqual(diagram._collect_streams(floor), before)


if __name__ == '__main__':
    unittest.main()
