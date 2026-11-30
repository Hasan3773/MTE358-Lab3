#!/usr/bin/env python3
# ──────────────────────────────────────────────────────────────────────────────
# grade.py — Wrapper that runs tests_local and emits JSON for Gradescope
#
# Total Points: 10.0
#   • T1_REACHABILITY      : 1.5 pts
#   • T1_LPM_AND_TIEBREAK  : 1.5 pts
#   • T1_TTL_POLICIES      : 1.5 pts
#   • T1_STDOUT_FORMAT     : 0.5 pts
#   • T2_DIJKSTRA_TABLES   : 2.5 pts
#   • T2_MESH_CONNECTIVITY : 2.5 pts
# ──────────────────────────────────────────────────────────────────────────────

import json
from io import StringIO
from contextlib import redirect_stdout
import tests_local

if __name__ == '__main__':
    buf = StringIO()

    with redirect_stdout(buf):
        tests_local.run()

    out = buf.getvalue()

    checks = {
        'T1_REACHABILITY':      ('T1_REACHABILITY      : PASS', 1.5),
        'T1_LPM_AND_TIEBREAK':  ('T1_LPM_AND_TIEBREAK  : PASS', 1.5),
        'T1_TTL_POLICIES':      ('T1_TTL_POLICIES      : PASS', 1.5),
        'T1_STDOUT_FORMAT':     ('T1_STDOUT_FORMAT     : PASS', 0.5),
        'T2_DIJKSTRA_TABLES':   ('T2_DIJKSTRA_TABLES   : PASS', 2.5),
        'T2_MESH_CONNECTIVITY': ('T2_MESH_CONNECTIVITY : PASS', 2.5),
    }

    score = 0.0
    results = {'raw': out}
    flags = {}

    for key, (needle, pts) in checks.items():
        ok = needle in out
        flags[key] = 'PASS' if ok else 'FAIL'
        if ok:
            score += pts

    results.update({
        't1_reachability': flags['T1_REACHABILITY'],
        't1_lpm_and_tiebreak': flags['T1_LPM_AND_TIEBREAK'],
        't1_ttl_policies': flags['T1_TTL_POLICIES'],
        't1_stdout_format': flags['T1_STDOUT_FORMAT'],
        't2_dijkstra_tables': flags['T2_DIJKSTRA_TABLES'],
        't2_mesh_connectivity': flags['T2_MESH_CONNECTIVITY'],
    })

    print(json.dumps({'score': round(score, 2), 'results': results}, indent=2))
