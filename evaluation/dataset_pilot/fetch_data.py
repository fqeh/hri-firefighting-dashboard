#!/usr/bin/env python3
"""Download the public extracts used by run_pilot.py. Nothing downloaded is committed."""
import argparse
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
OVERPASS = ('https://overpass-api.de/api/interpreter', 'https://maps.mail.ru/osm/tools/overpass/api/interpreter')
NIFC = ('https://services3.arcgis.com/T4QMspbfLg3qTGWY/arcgis/rest/services/'
        'InterAgencyFirePerimeterHistory_All_Years_View/FeatureServer/0/query')
FOREST = (34.17, -118.10, 34.27, -117.95)         # south, west, north, east: Angeles National Forest
PLANT = (51.776, 4.612, 51.802, 4.662)            # Dordrecht petroleum terminals


def get(url, data=None, timeout=120):
    return json.load(urlopen(Request(url, data=data, headers={'User-Agent': 'osm-evacuation-pilot/1.0'}), timeout=timeout))


def overpass(query):
    for attempt in range(3):
        for server in OVERPASS:                   # public servers often answer 502/504
            try:
                reply = get(server, urlencode({'data': query}).encode())
                if reply['elements'] and not reply.get('remark'):
                    return reply
                print('  incomplete reply:', reply.get('remark'), file=sys.stderr)
            except Exception as error:
                print('  ', server.split('/')[2], error, file=sys.stderr)
        time.sleep(8)
    raise SystemExit('Overpass did not answer; try again later')


def downloads():
    forest, plant = (','.join(map(str, b)) for b in (FOREST, PLANT))
    yield 'forest_roads', lambda: overpass(
        '[out:json][timeout:100];way["highway"~"^(path|track|footway|service|unclassified|residential|tertiary|secondary|'
        f'primary)$"]({forest});out body;>;out skel qt;')
    yield 'plant_roads', lambda: overpass(f'[out:json][timeout:60];way["highway"]({plant});(._;>;);out;')
    yield 'assembly_points', lambda: overpass(f'[out:json][timeout:60];nwr["emergency"="assembly_point"]({plant});out center;')
    s, w, n, e = FOREST
    yield 'fire_perimeters', lambda: get(NIFC + '?' + urlencode(
        {'where': '1=1', 'geometry': f'{w},{s},{e},{n}', 'geometryType': 'esriGeometryEnvelope', 'inSR': 4326, 'outSR': 4326,
         'spatialRel': 'esriSpatialRelIntersects', 'outFields': 'INCIDENT,GIS_ACRES,FIRE_YEAR_INT',
         'returnGeometry': 'true', 'f': 'geojson'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=ROOT / 'results/dataset_pilot/data')
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    for name, download in downloads():
        reply = download()
        if name == 'fire_perimeters':             # largest first, so duplicates keep the same record
            reply['features'].sort(key=lambda f: -(f['properties']['GIS_ACRES'] or 0))
        (args.data / f'{name}.json').write_text(json.dumps(reply))
        print(name, len(reply.get('elements') or reply.get('features')), 'records',
              reply.get('osm3s', {}).get('timestamp_osm_base', ''))
