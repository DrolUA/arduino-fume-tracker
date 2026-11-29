"""Summarize selected boot logs; no inferred calendar dates or smoke-based work time."""
import argparse
import csv
from pathlib import Path


def summarize(paths):
    results = []
    for path in sorted(set(Path(p).resolve() for p in paths)):
        last = None
        peak = 0
        bad = 0
        with path.open(encoding='utf-8-sig', newline='') as stream:
            for row in csv.DictReader(stream):
                try:
                    values = [int(row[k]) for k in
                              ('uptime_s', 'fan_total_s', 'session_total_s', 'mq_raw', 'session')]
                    if any(v < 0 for v in values) or values[3] > 1023 or values[4] not in (0, 1):
                        raise ValueError('invalid values')
                    if last and any(values[i] < last[i] for i in range(3)):
                        raise ValueError('nonmonotonic counters')
                except (ValueError, TypeError, KeyError):
                    bad += 1
                    continue
                last = values
                peak = max(peak, values[3])
        if last:
            results.append(dict(file=path.name, fan_s=last[1], soldering_s=last[2],
                                peak_adc=peak, open_session=bool(last[4]), invalid_rows=bad))
        else:
            raise ValueError(f'No valid records: {path}')
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs', nargs='+', help='CSV files or glob patterns; select the desired period')
    args = parser.parse_args()
    import glob
    paths = []
    for pattern in args.logs:
        matches = glob.glob(pattern)
        if not matches:
            parser.error(f'No files match: {pattern}')
        paths.extend(matches)
    rows = summarize(paths)
    for row in rows:
        print(row)
    print(f"Soldering (marked sessions): {sum(r['soldering_s'] for r in rows)/3600:.3f} h")
    print(f"Fan: {sum(r['fan_s'] for r in rows)/3600:.3f} h")
    print('Totals cover selected complete boot logs, not automatic calendar weeks.')
    print('Power loss may omit the final logging interval; open sessions are flagged above.')


if __name__ == '__main__':
    main()

