# Offline terrain coaching

`coach_test.py` replays a completed recording. It looks ahead into recorded altitude, so it is not live guidance. A live version would need a source of upcoming terrain and separate validation.

At every reading, the replay compares the current valid altitude with the latest valid altitude 125 seconds ahead. No fix beyond 15 seconds is used. If there is no fix near the target, or timestamps are missing, duplicate, backwards, or separated by more than 10 seconds, the terrain comparison is unavailable. This is a sampled elevation difference, not a grade estimate; GPS altitude noise can affect it.

The state begins with no advice. At speed of at least 25 mph, an elevation change of +5 m starts hold speed - climb aheadand -5 m starts coast - dip aheadfrom pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text().replace('        self.assertIn("no current advice", result.stdout)', '        self.assertIn("reading 2 (10.0s): no current advice", result.stdout)\n        self.assertIn("terrain unavailable", result.stdout)')
p.write_text(s)
PY Once active, climb persists while the change is at least +3 m, and coast persists while it is at most -3 m. An opposite change reaching 5 m reverses the advice immediately. Otherwise it clears. Missing terrain or speed, low speed, and timestamp discontinuity also clear it. The replay prints every state transition, including no current advicewhen advice clears, together with the reason.

Run `python3 coach_test.py path/to/recording.json` and `python3 -m unittest -v test_coaching`. The thresholds and tolerance are explicit constants in the script; they have not been validated for live vehicle use.
