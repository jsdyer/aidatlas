// Count each activity once per recipient country. Regional codes never enter this list.
const messages = {
  missing:'The Datastore check is not configured.',
  rejected:'The Datastore refused access.',
  quota:'The Datastore request limit was reached.',
  upstream:'The Datastore was unavailable.',
  invalid:'The Datastore response could not be verified.',
  ok:''
};
function check(value) {
  if (!value) throw Error('Invalid Datastore coverage');
}
function instant(s) {
  const ms = Date.parse(s);
  check(Number.isFinite(ms) && new Date(ms).toISOString().replace('.000Z','Z')===s);
  return ms;
}

export function compareCoverage(doc, items, ref, now=Date.now()) {
  const {checkedAt,status,sample} = doc;
  const checked = instant(checkedAt);
  check(checked <= now+300000 && Object.hasOwn(messages,status));
  const notes = [];
  if (now-checked > 8*86400000) notes.push('The weekly Datastore check is overdue.');
  if (status!=='ok') notes.push(messages[status]+' Last attempted '+checkedAt.slice(0,10)+' UTC.');
  if (sample===null) {
    check(status!=='ok');
    return {rows:[],warning:notes.join(' ')+' No previous comparison is available.'};
  }
  const captured = instant(sample.checkedAt);
  check(captured<=checked && (captured===checked)===(status==='ok'));
  const {countries,total} = sample;
  check(Number.isInteger(total) && total>0 && total<=1000000 && countries && !Array.isArray(countries));
  const keys = Object.keys(countries);
  check(keys.length>0 && keys.length<300);
  for (const c of keys) {
    check(/^[A-Z]{2}$/.test(c) && Number.isInteger(countries[c]) && countries[c]>0 && countries[c]<=total);
  }
  const local = new Map();
  for (const p of items) {
    for (const c of new Set(p.codes)) {
      if (Object.hasOwn(ref.Country,c)) local.set(c,(local.get(c)||0)+1);
    }
  }
  const rows = Array.from(new Set([...keys,...local.keys()]),code=>({
    code, label:ref.Country[code] || code, files:local.get(code)||0, datastore:countries[code]||0
  })).sort((a,b)=>a.label.localeCompare(b.label,'en'));
  rows.unshift({code:'',label:'All activities',files:items.length,datastore:total});
  if (status!=='ok') notes.push('Showing the previous Datastore counts.');
  return {rows,warning:notes.join(' ')};
}
