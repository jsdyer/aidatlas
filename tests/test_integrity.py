import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import refresh_data as aid

XML = """<iati-activities version="2.03" generated-datetime="2026-12-16T03:00:00Z">
<iati-activity default-currency="CAD"><reporting-org ref="CA-3"/>
<iati-identifier>CA-3-P012345678</iati-identifier>
<title><narrative xml:lang="en">Water supply</narrative></title>
<participating-org role="4"><narrative xml:lang="en"/></participating-org>
<activity-status code="4"/>
<recipient-country code="PE" percentage="25"/>
<recipient-region vocabulary="1" code="998" percentage="75"/>
<sector vocabulary="1" code="14010" percentage="100"/>
<transaction><transaction-type code="3"/><transaction-date iso-date="2026-01-31"/>
<value currency="CAD">-123.04</value></transaction>
</iati-activity></iati-activities>"""


class Integrity(unittest.TestCase):
    def test_snapshot(self):
        raw = (aid.OUTPUT/'projects.json').read_bytes()
        rows = json.loads(raw)
        meta = json.loads((aid.OUTPUT/'manifest.json').read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(),meta['sha256'])
        aid.validate(rows,aid.CONFIG)
        self.assertEqual(meta['project_count'],len(rows))
        self.assertEqual(meta['transaction_count'],sum(len(p['tx']) for p in rows))
        self.assertEqual(meta['project_count'],sum(x['count'] for x in meta['sources']))
        self.assertEqual(meta['transaction_count'],sum(x['transactions'] for x in meta['sources']))
        self.assertCountEqual([x['name'] for x in meta['sources']],aid.CONFIG['datasets'])
        self.assertEqual(meta['missing_partner'],sum(not p['partner'] for p in rows))
        ref = json.loads((aid.ROOT/'web/reference.json').read_bytes())
        places = set(ref['Country']) | set(ref['Region'])
        self.assertTrue(all(c in places for r in rows for c,_ in r['areas']))
        self.assertTrue(all(c[:3] in ref['SectorCategory'] for r in rows for c,_ in r['sectors']))
        self.assertTrue(all(p['status'] in ref['ActivityStatus'] for p in rows))
        self.assertTrue(all(sum(n for _,n in r[key])==10000 for r in rows for key in ('areas','sectors')))
        for kind,key in [(2,'commitments'),(3,'disbursements')]:
            values = [n for p in rows for dt,k,n in p['tx'] if k==kind]
            self.assertEqual(meta[key],{'count':len(values),'cents':sum(values),'negative':sum(n<0 for n in values)})

    def test_hash_and_signed_cents(self):
        data = io.BytesIO()
        with ZipFile(data,'w') as z:
            z.writestr('test.xml',XML)
        with self.assertRaisesRegex(ValueError,'hash mismatch'):
            aid.read_archive(data.getvalue(),'test',{'hash':'bad'},aid.CONFIG)
        date,rows = aid.read_archive(data.getvalue(),'test',{'hash':hashlib.sha1(XML.encode()).hexdigest()},aid.CONFIG)
        self.assertEqual(date,'2026-12-16')
        self.assertEqual(rows[0]['tx'],[['2026-01-31',3,-12304]])
        self.assertEqual(rows[0]['partner'],'')
        self.assertEqual(rows[0]['areas'],[['998',7500],['PE',2500]])

    def test_invalid_sources(self):
        for src,dst in [('CAD','USD'),('75','25'),('-123.04','1.005'),('2026-01-31','2026-02-30'),
                        ('code="3"','code="8"'),('CA-3-P','CA-4-P')]:
            with self.subTest(src=src),self.assertRaises(ValueError):
                aid.project(ET.fromstring(XML.replace(src,dst))[0])
        with self.assertRaisesRegex(ValueError,'Missing or unexpected'):
            aid.select_files({'datasets':[]},aid.CONFIG)

    def test_same_day_repeats_survive_mixed_recipients_and_reordering(self):
        activity = ET.fromstring(XML.replace('code="998"', 'code="1031"'))[0]
        payment = ET.tostring(activity.find('transaction'), encoding='unicode').replace('-123.04', '345.67')
        activity.extend([ET.fromstring(payment), ET.fromstring(payment)])
        project = aid.project(activity)
        self.assertEqual(project['areas'], [['1031',7500],['PE',2500]])
        self.assertEqual(project['tx'], [['2026-01-31',3,n] for n in (-12304,34567,34567)])
        activity[:] = reversed(list(activity))
        self.assertEqual(aid.project(activity), project)
        # Counts and net amount alone cannot catch offsetting edits to repeated payments.
        changed = {**project, 'tx':[['2026-01-31',3,n] for n in (-12304,34566,34568)]}
        with self.assertRaisesRegex(ValueError, 'Unexpected turnover'):
            aid.validate([changed], {**aid.CONFIG,'minimumProjects':1,'minimumTransactions':1}, [project])

    def test_id_and_history(self):
        cfg = {**aid.CONFIG,'minimumProjects':1,'minimumTransactions':1}
        p = aid.project(ET.fromstring(XML)[0])
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            aid.validate([p,p],cfg)
        with self.assertRaisesRegex(ValueError,'turnover'):
            aid.validate([{**p,'id':'P123456789'}],cfg,[p])
        with self.assertRaisesRegex(ValueError,'Unexpected turnover'):
            aid.validate([p],cfg,[{**p,'tx':[['2026-01-31',3,12304]]}])
        with self.assertRaisesRegex(ValueError,'historical'):
            aid.validate([p],cfg,[{**p,'tx':p['tx']+[['2025-02-01',2,30000]]}])
