"""Optional rebuild of static vocabulary and Natural Earth map paths."""
import argparse
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
GEOMETRY = ('https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/'
            'geojson/ne_110m_admin_0_countries.geojson')


def paths(geom):
    polygons = geom['coordinates'] if geom['type'] == 'MultiPolygon' else [geom['coordinates']]
    for polygon in polygons:
        for line in polygon:
            # Compact equirectangular paths, in tenths of degrees.
            yield 'M' + ' '.join(f'{round((x+180)*10)},{round((85-y)*10)}' for x, y in line) + 'Z'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--local', type=Path)
    args = parser.parse_args()

    def load(key, url):
        if args.local:
            return json.loads((args.local / (key+'.json')).read_bytes())
        with urlopen(url, timeout=45) as src:
            return json.load(src)

    ref = {}
    for key in ['Country','Region','Sector','SectorCategory','ActivityStatus']:
        source = load(key, f'https://codelists.codeforiati.org/api/json/en/{key}.json')
        ref[key] = dict(sorted((r['code'], r['name']) for r in source['data']))
    shape = []
    for row in load('map', GEOMETRY)['features']:
        if row['properties']['ADMIN'] != 'Antarctica':
            shape.append([row['properties']['ISO_A2_EH'], ''.join(paths(row['geometry']))])
    if len(shape) < 150 or not ref['Country'].get('EG'):
        raise ValueError('Incomplete reference data')
    (ROOT / 'web/reference.json').write_text(json.dumps({**ref, 'paths':shape}, ensure_ascii=False,
                                           separators=(',', ':'))+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
