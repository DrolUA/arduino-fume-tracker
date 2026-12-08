import unittest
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
