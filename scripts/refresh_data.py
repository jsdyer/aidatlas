"""Validate a complete Global Affairs Canada IATI edition before replacing public data."""
import argparse
from collections import Counter
from datetime import datetime, date, timezone
from decimal import Decimal
from hashlib import sha1, sha256
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'web/data'
CONFIG = json.loads((ROOT/'sources.json').read_text())
EN = 'narrative[@{http://www.w3.org/XML/1998/namespace}lang="en"]'


def check(test, reason):
    if not test:
        raise ValueError(reason)


def scaled(value):
    num = Decimal(value)*100
    check(num.is_finite() and num == int(num), 'Expected a finite amount in hundredths')
    return int(num)


def labels(activity, field, allow_empty=False):
    value = activity.findtext(field+'/'+EN)
    check(value is not None and (allow_empty or value.strip()), f'Missing English {field}')
    return ' '.join(value.split())


def shares(elements, kind):
    values = []
    for el in elements:
        code = el.attrib['code']
        if kind == 'sector':
            check(el.get('vocabulary') == '1' and re.fullmatch('[0-9]{5,7}',code), 'Unknown sector code')
        elif el.tag == 'recipient-country':
            check(re.fullmatch('[A-Z]{2}',code), 'Invalid country')
        else:
            check(el.get('vocabulary','1') == '1' and code.isdigit(), 'Unknown region')
        values.append([code,scaled(el.attrib['percentage'])])
    check(sum(v for _,v in values)==10000 and min(v for _,v in values)>=0, 'Invalid '+kind+' percentages')
    check(len({c for c,_ in values}) == len(values), 'Repeated '+kind)
    return sorted(values, key=lambda x: (-x[1], x[0]))


def project(el):
    check(el.find('reporting-org').get('ref')=='CA-3' and el.get('default-currency')=='CAD', 'Publisher or currency changed')
    ident = el.findtext('iati-identifier') or ''
    check(re.fullmatch(r'CA-3-[A-Z][A-Z0-9]{9}',ident), 'Invalid activity ID')
    check(len(el.findall('participating-org[@role="4"]'))==1, 'Unexpected implementing partner count')
    area = shares(el.findall('recipient-country') + el.findall('recipient-region'), 'geography')
    sectors = shares(el.findall('sector'), 'sector')
    tx = []
    for item in el.findall('transaction'):
        status = item.find('transaction-type').get('code')
        value = item.find('value')
        check(status in {'2','3'} and value.get('currency','CAD')=='CAD', 'Unreviewed transaction or currency')
        dt = date.fromisoformat(item.find('transaction-date').attrib['iso-date']).isoformat()
        tx.append([dt, int(status), scaled(value.text)])
    check(tx, 'Activity without transactions')
    return {'id':ident[5:],'title':labels(el,'title'),'partner':labels(el,'participating-org[@role="4"]',allow_empty=True),
            'status':el.find('activity-status').attrib['code'], 'areas':area, 'sectors':sectors, 'tx':sorted(tx)}


def select_files(data, config):
    chosen = {}
    for item in data['datasets']:
        if item.get('reporting_org_short_name') != 'gac-amc' or item['short_name']=='gac-amc-org':
            continue
        name = item['short_name']
        check(name not in chosen, 'Repeated IATI file')
        meta = item['last_known_good_dataset']
        check(meta['cached_dataset_url_zip']==f'https://bulk-data.iatistandard.org/gac-amc/{name}.zip',
              'Changed archive path')
        check(meta['source_url'].startswith('https://w05.international.gc.ca/'), 'Unexpected source')
        chosen[name] = meta
    check(set(chosen)==set(config['datasets']), 'Missing or unexpected GAC files. Review the IATI index.')
    return chosen


def read_archive(data, name, meta, config):
    with ZipFile(io.BytesIO(data)) as z:
        check(z.namelist()==[name+'.xml'], 'Unexpected ZIP contents')
        check(z.infolist()[0].file_size < config['maxXmlMiB']*2**20,'Unexpected XML size')
        with z.open(z.namelist()[0]) as stream:
            digest = sha1()
            while chunk:=stream.read(1<<19):
                digest.update(chunk)
            check(digest.hexdigest()==meta['hash'], 'Published IATI XML hash mismatch')
        with z.open(z.namelist()[0]) as stream:
            doc = ET.iterparse(stream, events=('start','end'))
            _,root = next(doc)
            check(root.tag=='iati-activities' and root.get('version')=='2.03','Unexpected IATI schema')
            generated = datetime.fromisoformat(root.attrib['generated-datetime']).date().isoformat()
            rows = []
            for event, el in doc:
                if event=='end' and el.tag=='iati-activity':
                    rows.append(project(el))
                    el.clear()
            check(len(rows)>0 and len(rows)==len(root),'Empty or unrecognized activity file')
    return generated,rows


def validate(rows, config, previous=()):
    keys = {p['id'] for p in rows}
    check(len(keys)==len(rows), 'Duplicate IATI activity ID')
    check(len(rows)>=config['minimumProjects'], 'Project count dropped below minimum')
    check(sum(len(p['tx']) for p in rows)>=config['minimumTransactions'], 'Transaction count below minimum')
    if previous:
        before = {p['id'] for p in previous}
        check(len(before & keys)>=len(before)*config['minimumKeptFraction'], 'Unexpected project ID turnover')
        def counts(dataset):
            return Counter((dt[:4],kind) for p in dataset for dt,kind,_ in p['tx'])
        new = counts(rows)
        for k,v in counts(previous).items():
            check(new[k] and new[k]>=v*config['minimumKeptFraction'],'Unexpected loss of historical transactions '+str(k))


        # Detect changes even if row counts are stable. Identical payments can be real,
        # so preserve multiplicity and compare within permanent activity identifiers.
        def ledger(dataset):
            return Counter((p['id'], *tx) for p in dataset for tx in p['tx'])
        prior = ledger(previous)
        kept = sum((prior & ledger(rows)).values())
        check(kept >= sum(prior.values()) * config['minimumKeptFraction'],
              'Unexpected turnover in activity, transaction date, type or amount')


def refresh(local=None, output=OUTPUT, config=CONFIG):
    limit = config['maxDownloadMiB']*2**20
    def get(filename, url):
        if local:
            return (local / filename).read_bytes()
        req = Request(url, headers={'User-Agent':'CoolCode.ca Aid Atlas/1.0 (+https://coolcode.ca/aidatlas/)'})
        with urlopen(req, timeout=120) as stream:
            data = stream.read(limit+1)
            check(len(data)<=limit,'Download exceeded limit')
            return data

    manifest = output/'manifest.json'
    check(manifest.is_file()==(output/'projects.json').is_file(),'Incomplete prior edition')
    history = json.loads(manifest.read_text()) if manifest.exists() else None
    files = select_files(json.loads(get('min.json', config['index'])),config)
    rows, sources, dates = [], [], set()
    for name, meta in sorted(files.items()):
        day, block = read_archive(get(name+'.zip', meta['cached_dataset_url_zip']),name,meta,config)
        dates.add(day)
        rows.extend(block)
        print(name,len(block),day,flush=True)
        sources.append({'name':name,'source':meta['source_url'],'sha1':meta['hash'],'count':len(block),
                        'transactions':sum(len(p['tx']) for p in block)})
    check(len(dates)==1,'Mismatched source dates. Retry after all files have refreshed.')
    edition = dates.pop()
    check(edition<=datetime.now(timezone.utc).date().isoformat(),'Unexpected future publication date')
    if not local:
        age = (datetime.now(timezone.utc).date()-date.fromisoformat(edition)).days
        check(age <= config['maxAgeDays'],'Stale GAC edition in IATI index')
    check(all(day <= edition for p in rows for day, _, _ in p['tx']), 'Transaction after source edition')
    previous = ()
    if history:
        check(edition>=history['edition'],'Source date went backwards')
        raw=(output/'projects.json').read_bytes()
        check(sha256(raw).hexdigest()==history['sha256'], 'Prior edition changed')
        previous = json.loads(raw)
    validate(rows,config,previous)
    rows.sort(key=lambda p:p['id'])
    ts = [t for p in rows for t in p['tx']]
    raw = (json.dumps(rows, ensure_ascii=False, separators=(',',':'))+'\n').encode()
    report = dict(schema=1, checked_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  edition=edition, project_count=len(rows), transaction_count=len(ts), sources=sources,
                  missing_partner=sum(not p["partner"] for p in rows), undated=sum(t[0]=='1900-01-01' for t in ts), sha256=sha256(raw).hexdigest())
    for kind, key in [(2,'commitments'), (3,'disbursements')]:
        values = [n for d,k,n in ts if kind==k]
        check(values and sum(map(abs,values))<2**53, 'Invalid CAD cents total')
        report[key] = dict(count=len(values),cents=sum(values),negative=sum(n<0 for n in values))
    output.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as td:
        folder=Path(td)
        (folder/'projects.json').write_bytes(raw)
        (folder/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
        for key in ['projects.json','manifest.json']:
            (folder/key).replace(output/key)
    print('Validated',len(rows),'activities and',len(ts),'transactions')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--local',type=Path,help='Cached IATI index min.json and the six ZIP files')
    refresh(parser.parse_args().local)
