import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from monitor import parse_line, Monitor
import tkinter as tk

class ParserTests(unittest.TestCase):
    def test_standalone(self):
        s=parse_line('MQ135=700 | Relay=ON | Pin=LOW | Off_in_ms=3200')
        self.assertEqual((s['raw'],s['relay'],s['remaining']),(700,1,3200))
    def test_plotter(self):
        s=parse_line('MQ135:490 On:650 Off:600 Relay:1000')
        self.assertEqual((s['relay'],s['on'],s['off']),(1,650,600))
    def test_unknown(self):
        self.assertIsNone(parse_line('553')['relay'])
        self.assertIsNone(parse_line('MQ135:553')['remaining'])
    def test_corrupt(self):
        for line in ('START','EVENT RELAY ON','MQ135:4095','MQ135:bad','1,2,3'):
            self.assertIsNone(parse_line(line))
    def test_full_csv(self):
        s=parse_line('120,1800000000,SAMPLE,550,540,480,1,0,1,0,0,40,0,0,0,1,3000,540,530,550')
        self.assertEqual((s['raw'],s['relay'],s['on']),(550,1,560))
        self.assertIsNone(s['remaining'])
    @patch('monitor.time.monotonic', return_value=1000)
    def test_chart_compares_filtered_value_to_threshold(self, _clock):
        canvas = Mock()
        canvas.winfo_width.return_value = 500
        canvas.winfo_height.return_value = 400
        sample = parse_line('120,1800000000,SAMPLE,600,540,480,1,0,0,0,0,40,0,0,0,1,3000,540,530,550')
        app = SimpleNamespace(canvas=canvas, points=[(999, sample)], latest=sample, demo=False)
        app.draw_series = lambda *args: Monitor.draw_series(app, *args)

        Monitor.draw(app)

        threshold_y = next(c.args[1] for c in canvas.create_line.call_args_list
                           if c.kwargs.get('fill') == '#64d69a')
        dots = {c.kwargs['fill']: c.args[1]+3 for c in canvas.create_oval.call_args_list}
        self.assertLess(dots['#ab92de'], threshold_y)  # raw is above ON
        self.assertGreater(dots['#40d9e6'], threshold_y)  # filtered is below ON
        self.assertEqual(sample['relay'], 0)

    def test_missing_filtered_values_do_not_create_a_line(self):
        canvas = Mock()
        app = SimpleNamespace(canvas=canvas, points=[
            (1, {'filtered': 400}),
            (2, {'filtered': None}),
            (3, {'filtered': 500}),
        ])
        Monitor.draw_series(app, 'filtered', 'cyan', float, float, 3)
        canvas.create_line.assert_not_called()
        self.assertEqual(canvas.create_oval.call_count, 2)

    def test_window(self):
        root=tk.Tk()
        root.withdraw()
        app=Monitor(root)
        app.accept(parse_line('MQ135=650 | Relay=ON | Off_in_ms=5000'))
        self.assertEqual(app.relay.get(),'Relay: ON')
        app.disconnect()
        self.assertEqual(app.relay.get(),'Relay: Unknown')
        app.close()

if __name__=='__main__':
    unittest.main()
