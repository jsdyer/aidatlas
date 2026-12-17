"""Refresh the reviewed name overlaps without coupling either official import to the other."""
import json
from pathlib import Path
import sys
import unicodedata
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def folded(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.strip().lower())
                   if not unicodedata.category(c).startswith('M'))


def matches(projects, records):
    recipients = {folded(str(row.get(field) or '')) for row in records for field in ('recipient', 'alias')}
    return sorted({p['partner'] for p in projects if folded(p['partner']) not in ('', 'uncoded')
                   and folded(p['partner']) in recipients})


if __name__ == '__main__':
    if len(sys.argv) > 1:
        grant_bytes = Path(sys.argv[1]).read_bytes()
    else:
        with urlopen('https://coolcode.ca/granttrail/data/records.json', timeout=45) as res:
            grant_bytes = res.read(16_000_001)
    records = json.loads(grant_bytes)
    projects = json.loads((ROOT/'web/data/projects.json').read_bytes())
    config_file = ROOT/'web/config.json'
    config = json.loads(config_file.read_bytes())
    names = matches(projects, records)
    if not names or not all(row.get('recipient') for row in records):
        raise ValueError('Review Grant Trail coverage before replacing the name list')
    config['grantTrail'] = names
    print(f'{len(names)} reviewed names across {len(records)} grant rows')
    config_file.write_text(json.dumps(config, ensure_ascii=False, indent=2)+'\n')
