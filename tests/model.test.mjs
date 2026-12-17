import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {grantLinks, indexProjects, byYear, select, rowsCSV, totals} from '../web/model.mjs';

const get = path => JSON.parse(fs.readFileSync(new URL('../web/'+path, import.meta.url)));
const ref = get('reference.json'), projects = get('data/projects.json'), meta = get('data/manifest.json');
const catalogue = indexProjects(projects,ref);

test('all projects and signed cents reconcile across every calendar year and geography',()=>{
  const r = select(catalogue.items);
  assert.equal(r.rows.length,meta.project_count);
  assert.equal(r.committed,meta.commitments.cents);
  assert.equal(r.paid,meta.disbursements.cents);
  assert.equal([...r.amounts.values()].reduce((a,b)=>a+b,0),r.paid);
  assert.equal(r.shared+r.single+r.regional,r.paid);
  const all = byYear(catalogue.items,{});
  assert.equal(all.reduce((n,t)=>n+t.paid,0),r.paid);
  assert.equal(all.reduce((n,t)=>n+t.committed,0),r.committed);
  assert.equal(all.filter(t=>!t.year).reduce((n,t)=>n+t.commitments+t.payments,0),meta.undated);
});

test('a new arbitrary project is searchable with accent folding and sector prefix',()=>{
  const newItem = {id:'X002345678',title:'École en ville', partner:'Énergie',
    areas:[['CA',5000],['EG',5000]], sectors:[['11220',10000]],
    tx:[['1900-01-01',2,7600],['2025-11-03',3,4000],['2025-11-03',3,4000],['2025-12-04',3,-400]]};
  const {items,sectors,places,years} = indexProjects([newItem],ref);
  assert.ok(sectors.has('112') && places.has('CA') && places.has('EG'));
  assert.deepEqual(years,['2025']);
  const r=select(items,{query:'ecole energie',place:'EG',sector:'112',year:'2025'});
  assert.equal(r.paid,7600);
  assert.equal(r.committed,0);
  assert.equal(r.shared,7600);
  assert.equal(r.single,0);
  assert.equal(r.amounts.has('EG'),false);
  assert.equal(r.rows[0].payments,3);
  assert.equal(byYear(items,{place:'EG'}).length,0);
  assert.equal(byYear(items,{place:'shared'}).length,2);
  assert.equal(select(items,{year:'1900'}).rows.length,0);
  assert.equal(select(items,{sector:'140'}).rows.length,0);
  assert.equal(select(items,{query:'CA-3-X002345678'}).rows.length,1);
  assert.equal(totals(items[0],'').committed,7600);
});

test('all examples exist and the Egypt illustration matches the actual ledger',()=>{
  for(const example of get('config.json').examples) {
    const matches = select(catalogue.items,example).rows;
    assert.ok(matches.length,example.label);
    if(example.project==='P002365004') {
      const {p} = matches[0];
      assert.equal(p.id,example.project);
      assert.equal(totals(p,'2024').committed,100000000);
      assert.equal(totals(p,'2025').paid,100000000);
      assert.equal(totals(p,'2025').payments,2);
    }
  }
});

test('CSV protects formulas, quotes commas and preserves signed amounts and blank entries',()=>{
  const row = {p:{title:' =SUM("x",1)',partner:'@external',id:'P1',codes:['EG'],sectors:[['11220',10000]]},
               committed:0, commitments:0, paid:-287, payments:1};
  const csv=rowsCSV([row],'2025',ref,'2026-01-01');
  assert.match(csv, /"'\s=SUM\(""x"",1\)","'@external"/);
  assert.ok(csv.endsWith('"","-2.87"\r\n'));
});

test('Partner handoffs exclude placeholders and use the reviewed Grant Trail overlap', () => {
  for (const value of ['','Uncoded',' unCODED ']) assert.deepEqual(grantLinks(value,[value]),[]);
  const list=get('config.json').grantTrail;
  assert.ok(list.includes('McGill University'));
  assert.equal(grantLinks('CARE Canada',list).length,1);
  assert.equal(new URL(grantLinks('CARE Canada',list)[0][1]).searchParams.get('search_text'),'"CARE Canada"');
  assert.ok(grantLinks('McGill University',list)[0][1].endsWith('#q=McGill%20University'));
  assert.ok(grantLinks('Catalyste+',list)[0][1].endsWith('Catalyste%2B'));
  const {rows}=select(catalogue.items,{query:'partner:McGill University'});
  assert.ok(rows.length>1 && rows.every(r=>r.p.partner==='McGill University'));
});
