import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import datastore as d

FIRST='2026-12-17T06:00:00Z'
NEXT='2026-12-18T06:00:00Z'
SYNTHETIC='test-only-credential'


def body(counts=None):
    return {'responseHeader':{'status':0},
            'response':{'start':0,'numFound':4,'numFoundExact':True,
                        'docs':[{'reporting_org_ref':'CA-3','name':'discard this text'}]},
            'facet_counts':{'facet_fields':{d.FIELD:counts if counts is not None else ['JO',2,'EG',3]}}}


def raw(payload):
    return json.dumps(payload).encode()


def good(key):
    return raw(body())


class Coverage(unittest.TestCase):
    def test_counts_only_and_order_independent(self):
        a=d.collect(None,FIRST,SYNTHETIC,3,good)
        self.assertEqual(a['sample'],dict(checkedAt=FIRST,total=4,countries={'EG':3,'JO':2}))
        for counts in [['EG',3,'JO',2], {'EG':3,'JO':2}]:
            self.assertEqual(d.parse(raw(body(counts)),3)['countries'],a['sample']['countries'])
        self.assertNotIn('discard',json.dumps(a))
        self.assertNotIn(SYNTHETIC,json.dumps(a))

    def test_incomplete_facets_and_false_scope_are_rejected(self):
        for counts in [[],['EG',-1],['EG',3,'EG',2],['EG',True],['EG',5],['EG',3,'JO'],['bad',1]]:
            with self.assertRaises(ValueError):d.parse(raw(body(counts)),3)
        for field,value in [('docs',[{'reporting_org_ref':'other'}]),('numFoundExact',False),('start',1)]:
            doc=body()
            doc['response'][field]=value
            with self.assertRaises(ValueError):d.parse(raw(doc),3)
        doc=body()
        doc['responseHeader']['partialResults']=True
        with self.assertRaises(ValueError):d.parse(raw(doc),3)
        with self.assertRaises(ValueError):d.parse(good(None),5)
        with self.assertRaises(ValueError):d.parse(b'a'*(d.MAX_SIZE+1),1)

    def test_credential_sent_only_in_header(self):
        with patch.object(d,'build_opener') as op:
            response=op.return_value.open.return_value.__enter__.return_value
            response.status=200
            response.read.return_value=b'{}'
            self.assertEqual(d.fetch(SYNTHETIC),b'{}')
            request=op.return_value.open.call_args.args[0]
            self.assertEqual(request.get_header('Ocp-apim-subscription-key'),SYNTHETIC)
            self.assertNotIn(SYNTHETIC,request.full_url)
            self.assertEqual(urlsplit(request.full_url).netloc,'api.iatistandard.org')
            params=parse_qs(urlsplit(request.full_url).query)
            self.assertEqual(params['q'],['reporting_org_ref:"CA-3"'])
            self.assertEqual(params['facet.field'],['recipient_country_code'])
            self.assertIsNone(op.call_args.args[0].redirect_request(None))

    def test_only_checked_sample_survives_errors(self):
        prior=d.collect(None,FIRST,SYNTHETIC,3,good)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'coverage.json'
            self.assertEqual(d.health(path)[0]['status'],'pending')
            for code,state in [(401,'rejected'),(403,'rejected'),(429,'quota'),(502,'upstream'),
                               (408,'upstream'),(400,'invalid'),(0,'missing'),(-1,'upstream')]:
                def fail(_):
                    if code == -1: raise URLError(SYNTHETIC)
                    raise HTTPError('test',code,SYNTHETIC,{},None)
                doc=d.collect(prior,NEXT,SYNTHETIC if code else '',3,fail)
                self.assertEqual(doc['sample'],prior['sample'])
                self.assertNotIn(SYNTHETIC,json.dumps(doc))
                path.write_text(json.dumps(doc))
                self.assertEqual(d.health(path),[dict(key=d.KEY,status=state,checkedAt=NEXT,lastSuccessAt=FIRST)])
            doc=d.collect(prior,NEXT,SYNTHETIC,3,lambda _:raw(body(['EG',1])))
            self.assertEqual(doc['status'],'invalid')
            self.assertEqual(doc['sample'],prior['sample'])
            with self.assertRaises(ValueError):d.collect(prior,FIRST,SYNTHETIC,3,good)
            with self.assertRaises(ValueError):d.validate(dict(doc,status='ok'))
            with self.assertRaises(ValueError):d.validate(dict(doc,extra='unexpected'))
