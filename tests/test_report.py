import csv
import tempfile
import unittest
from pathlib import Path
from tools.report import summarize


class ReportTests(unittest.TestCase):
    def test_last_counters_multiple_boots_and_bad_tail(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name, rows in [('RUN00000.CSV', [(10, 10, 5, 200, 1), (20, 20, 15, 250, 0)]),
                               ('RUN00001.CSV', [(10, 8, 3, 300, 1)])]:
                p = Path(folder) / name
                paths.append(p)
                with p.open('w', newline='') as f:
                    w = csv.writer(f)
                    w.writerow(['uptime_s', 'fan_total_s', 'session_total_s', 'mq_raw', 'session'])
                    w.writerows(rows)
                    f.write('broken,tail\n')
            report = summarize(paths + paths)
            self.assertEqual(sum(r['soldering_s'] for r in report), 18)
            self.assertEqual(sum(r['fan_s'] for r in report), 28)
            self.assertEqual([r['peak_adc'] for r in report], [250, 300])
            self.assertEqual([r['open_session'] for r in report], [False, True])
            self.assertEqual(sum(r['invalid_rows'] for r in report), 2)

    def test_empty_file_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'empty.csv'
            p.write_text('uptime_s\n')
            with self.assertRaises(ValueError):
                summarize([p])


if __name__ == '__main__':
    unittest.main()

