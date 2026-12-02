#!/usr/bin/env python3
"""Which oil sites on OpenStreetMap have several distinct assembly points? (about 45 MB download)"""
import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_data import ROOT, overpass                                          # noqa: E402

TAGS = '["industrial"~"refinery|^oil$|petroleum|petrochem"]'
QUERIES = {'survey_assembly_points': '[out:json][timeout:90];nwr["emergency"="assembly_point"];out center;',
           'survey_sites': f'[out:json][timeout:90];(way{TAGS};relation{TAGS};);out tags bb;'}


def distinct(points, apart=100):
    kept = []
    for p in points:
        if all(math.hypot((p[0] - q[0]) * 110540, (p[1] - q[1]) * 111320 * math.cos(math.radians(p[0]))) > apart for q in kept):
            kept.append(p)
    return kept


def survey(points, sites, margin):
    """Distinct assembly points within `margin` degrees of each site's bounding box."""
    grid, rows = defaultdict(list), []
    for p in points:
        grid[int(p[0] * 20), int(p[1] * 20)].append(p)
    for site in sites:
        b = site.get('bounds')
        if not b or b['maxlat'] - b['minlat'] > .15 or b['maxlon'] - b['minlon'] > .2:
            continue                              # no outline, or too large for a bounding box to mean anything
        near = [p for i in range(int(b['minlat'] * 20) - 1, int(b['maxlat'] * 20) + 2)
                for j in range(int(b['minlon'] * 20) - 1, int(b['maxlon'] * 20) + 2) for p in grid.get((i, j), ())
                if b['minlat'] - margin <= p[0] <= b['maxlat'] + margin and b['minlon'] - margin <= p[1] <= b['maxlon'] + margin]
        n = len(distinct(near))
        if n:
            rows.append((n, site['tags'].get('name') or site['tags'].get('operator') or '(unnamed)', site['tags']['industrial']))
    return sorted(rows, key=lambda r: -r[0])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=ROOT / 'results/dataset_pilot/data')
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    loaded = {}
    for name, query in QUERIES.items():
        path = args.data / f'{name}.json'
        if not path.is_file():
            path.write_text(json.dumps(overpass(query)))
        loaded[name] = json.loads(path.read_text())
    points = [(e.get('lat') or e['center']['lat'], e.get('lon') or e['center']['lon'])
              for e in loaded['survey_assembly_points']['elements']]
    sites = loaded['survey_sites']['elements']
    print(len(points), 'assembly points;', len(sites), 'sites:', Counter(s['tags']['industrial'] for s in sites).most_common(5))
    for label, margin, chosen in (('inside the site', .0005, sites),
                                  ('within about 600 m', .006, [s for s in sites if s['tags']['industrial'] != 'oil'])):
        rows = survey(points, chosen, margin)
        print(f'{label}: {len(rows)} sites with at least 1, {sum(r[0] > 1 for r in rows)} with 2 or more')
        for row in rows[:8]:
            print('  ', *row)
