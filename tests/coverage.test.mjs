import test from 'node:test';
import assert from 'node:assert/strict';
import {compareCoverage} from '../web/coverage.mjs';

const at='2026-12-18T12:00:00Z', next='2026-12-19T12:00:00Z';
const now=Date.parse(next);
const ref={Country:{EG:'Egypt',JM:'Jamaica',PE:'Peru'}};
const items=[{codes:['EG','JM','EG']},{codes:['EG']},{codes:['89']}];
const doc=()=>({status:'ok',checkedAt:at,sample:{total:4,checkedAt:at,countries:{EG:3,PE:2}}});
const compare=(data,time=now)=>compareCoverage(data,items,ref,time);

test('whole activities, country membership, regions, multiple places and one-sided coverage',()=>{
  const {rows,warning}=compare(doc());
  assert.equal(warning,'');
  assert.deepEqual(rows.map(r=>[r.code,r.files,r.datastore]),[['',3,4],['EG',2,3],['JM',1,0],['PE',0,2]]);
});
test('failures keep both dates and label old counts',()=>{
  const failed={...doc(),status:'rejected',checkedAt:next};
  assert.match(compare(failed).warning,/refused.*2026-12-19.*previous/);
  assert.equal(compare({...failed,sample:null}).rows.length,0);
  assert.match(compare(doc(),now+8*86400000).warning,/overdue/);
});
test('missing or invalid observations cannot appear as zero or checked',()=>{
  for(const mutate of [d=>d.sample=null,d=>d.sample.total=0,d=>d.checkedAt=next,d=>d.status='invalid',
    d=>d.sample.countries.EG=6,d=>d.sample.countries={'BAD':1},d=>d.sample.countries={},d=>d.status='unrecognized']){
    const d=doc(); mutate(d); assert.throws(()=>compare(d));
  }
});
