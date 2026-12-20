"""One bounded IATI Datastore v3 request. Publish aggregate counts and fixed outcomes only."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
KEY = 'IATI_API_KEY'
ENDPOINT = 'https://api.iatistandard.org/datastore/activity/select'
FIELD = 'recipient_country_code'
QUERY = {'q':'reporting_org_ref:"CA-3"', 'wt':'json', 'fl':'reporting_org_ref', 'rows':1,
         'facet':'true', 'facet.field':FIELD, 'facet.limit':300, 'facet.mincount':1}
PATH = ROOT / 'web/data/coverage.json'
CLOCK = '%Y-%m-%dT%H:%M:%SZ'
STATES = {'ok', 'missing', 'rejected', 'invalid', 'quota', 'upstream'}
MAX_SIZE = 128_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(key):
    req = Request(ENDPOINT+'?'+urlencode(QUERY), headers={
        'Accept':'application/json', 'Ocp-Apim-Subscription-Key':key,
        'User-Agent':'CoolCode Aid Atlas/1.0 (+https://coolcode.ca/aidatlas/)'})
    with build_opener(NoRedirect()).open(req, timeout=30) as r:
        require(r.status == 200)
        return r.read(MAX_SIZE+1)


def require(condition):
    if not condition:
        raise ValueError('Invalid IATI coverage')


def checked_time(s):
    dt = datetime.strptime(s, CLOCK)
    require(dt.strftime(CLOCK) == s)
    return dt


def validate_counts(total, countries):
    require(type(total) is int and 0 < total <= 1_000_000)
    require(isinstance(countries, dict) and 0 < len(countries) < QUERY['facet.limit'])
    for code, count in countries.items():
        require(re.fullmatch('[A-Z]{2}', code) and type(count) is int and 0 < count <= total)


def validate(doc):
    require(set(doc) == {'checkedAt', 'status', 'sample'} and doc['status'] in STATES)
    checked = checked_time(doc['checkedAt'])
    sample = doc['sample']
    if sample is None:
        require(doc['status'] != 'ok')
    else:
        require(set(sample) == {'total','countries','checkedAt'})
        captured = checked_time(sample['checkedAt'])
        require(captured <= checked and (captured == checked) == (doc['status']=='ok'))
        validate_counts(sample['total'], sample['countries'])


def unique(pairs):
    obj = dict(pairs)
    require(len(pairs)==len(obj))
    return obj


def parse(raw, minimum):
    require(len(raw)<=MAX_SIZE)
    payload = json.loads(raw, object_pairs_hook=unique)
    header = payload.get('responseHeader', {})
    require(header.get('status',0) == 0 and header.get('partialResults', False) in (False,'false'))
    result = payload['response']
    require(result.get('start',0)==0 and result.get('numFoundExact',True) is True)
    docs = result['docs']
    require(len(docs)==1 and docs[0]['reporting_org_ref'] in ('CA-3',['CA-3']))
    counts = payload['facet_counts']['facet_fields'][FIELD]
    if isinstance(counts,list):
        require(len(counts)%2==0)
        counts = unique(list(zip(counts[::2],counts[1::2])))
    total = result['numFound']
    validate_counts(total, counts)
    require(total >= minimum)
    return {'total':total, 'countries':dict(sorted(counts.items()))}


def collect(previous, now, key, minimum, request=fetch):
    prior = None
    if previous is not None:
        validate(previous)
        require(checked_time(previous['checkedAt']) < checked_time(now))
        prior = previous['sample']
    doc = dict(status='missing', checkedAt=now, sample=prior)
    if key:
        try:
            counts = parse(request(key), minimum)
            if prior:
                require(counts['total'] >= prior['total'] * .9)
                require(len(counts['countries']) >= len(prior['countries']) * .9)
            sample = {**counts, 'checkedAt':now}
            require(key not in json.dumps(sample))
            doc.update(status='ok', sample=sample)
        except HTTPError as error:
            doc['status'] = ('rejected' if error.code in (401,403) else 'quota' if error.code==429
                             else 'upstream' if error.code >= 500 or error.code in (408, 425) else 'invalid')
        except (TimeoutError, URLError, OSError):
            doc['status'] = 'upstream'
        except Exception:
            # Never log HTTP details, response bodies, request headers or parsing exceptions.
            doc['status'] = 'invalid'
    validate(doc)
    return doc


def health(path):
    if not path.exists():
        return [dict(key=KEY,status='pending',checkedAt=None,lastSuccessAt=None)]
    doc = json.loads(path.read_bytes())
    validate(doc)
    return [dict(key=KEY,status=doc['status'],checkedAt=doc['checkedAt'],
                 lastSuccessAt=(doc['sample'] or {}).get('checkedAt'))]


def main():
    previous = json.loads(PATH.read_bytes()) if PATH.exists() else None
    config = json.loads((ROOT/'sources.json').read_bytes())
    doc = collect(previous,datetime.now(timezone.utc).strftime(CLOCK),
                  os.environ.get(KEY,'').strip(),config['minimumProjects'])
    temp = PATH.with_suffix('.tmp')
    temp.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
    temp.replace(PATH)
    print('IATI Datastore coverage',doc['status'])
    if doc['status'] != 'ok':
        if not os.getenv('GITHUB_OUTPUT'):
            raise SystemExit(1)
        with open(os.environ['GITHUB_OUTPUT'],'a') as out:
            print('failed=true',file=out)


if __name__=='__main__':
    main()
