// Amounts remain signed integer CAD cents until presentation.
export const undated = '1900-01-01';
export const clean = s => s.normalize('NFD').replace(/\p{M}+/gu, '').toLowerCase().trim();
export const areaName = (c, ref) => ref.Country[c] || ref.Region[c] || c;
// Region codes range from two to four digits. Use the publisher's lists, never code length.
export function geography(code, ref) {
  if (code === 'shared') return 'shared';
  if (Object.hasOwn(ref.Country,code)) return 'country';
  if (Object.hasOwn(ref.Region,code)) return 'region';
  throw Error('Unrecognized recipient code: '+code);
}
export const groupName = (code, ref) => ref.SectorCategory[code.slice(0,3)] || 'Sector '+code;
export const purpose = (code, ref) => ref.Sector[code] || groupName(code, ref);
export const inYear = (day, year) => !year || (day !== undated && day.slice(0,4) === year);

export function indexProjects(projects, ref) {
  const places = new Set(), sectors = new Set(), years = new Set();
  const items = projects.map(p => {
    const codes = p.areas.map(([c]) => c);
    const groups = p.sectors.map(([c]) => c.slice(0,3));
    for (const c of codes) places.add(c);
    for (const c of groups) sectors.add(c);
    for (const [day] of p.tx) if (day !== undated) years.add(day.slice(0,4));
    const text = clean(['CA-3-'+p.id, p.title, p.partner, ...codes.map(c => areaName(c,ref)),
      ...p.sectors.map(([c]) => c+' '+purpose(c,ref)+' '+groupName(c,ref))].join(' '));
    // Keep every listed geography including rounded zero shares. Never distribute a transaction by project weights.
    const key = codes.length === 1 ? codes[0] : 'shared';
    return {...p, codes, groups, text, key, geography:geography(key,ref)};
  });
  return {items, places, sectors, years:[...years].sort().reverse()};
}

export function totals(p, year) {
  const t = {paid:0, committed:0, payments:0, commitments:0};
  for (const [day, kind, amount] of p.tx) {
    if (!inYear(day,year)) continue;
    if (kind === 2) { t.committed += amount; t.commitments++; }
    else if (kind === 3) { t.paid += amount; t.payments++; }
    else throw Error('Unknown transaction');
  }
  return t;
}

export function select(items, {year='', sector='', query='', place='', metric='paid'}={}) {
  const exact = query.startsWith('partner:') ? query.slice(8).trim() : '';
  const words = clean(exact ? '' : query).split(/\s+/);
  const rows = [], amounts = new Map();
  let paid = 0, committed = 0, shared = 0, single = 0, regional = 0, singleCount = 0;
  for (const p of items) {
    if ((exact && namedPartner(p.partner)!==exact) || (sector && !p.groups.includes(sector)) || !words.every(w => p.text.includes(w))) continue;
    const t = totals(p,year);
    if (year && !t.payments && !t.commitments) continue;
    const k = p.key;
    if (metric === 'paid' ? t.payments : t.commitments) {
      amounts.set(k,(amounts.get(k) || 0) + t[metric]);
    }
    if (place && !(place === 'shared' ? k === place : p.codes.includes(place))) continue;
    paid += t.paid;
    committed += t.committed;
    if (k === 'shared') shared += t[metric];
    else if (p.geography === 'country') single += t[metric];
    else regional += t[metric];
    if (k !== 'shared') singleCount++;
    rows.push({p,...t});
  }
  const count = metric === 'paid' ? 'payments' : 'commitments';
  rows.sort((a,b) => Number(!a[count])-Number(!b[count]) || b[metric]-a[metric] ||
    a.p.id.localeCompare(b.p.id));
  return {rows, amounts, paid, committed, shared, single, regional, singleCount};
}

export function rowsCSV(rows, year, ref, edition, place='') {
  const quote = value => {
    let text = String(value);
    if (typeof value === 'string' && /^\s*[=+\-@\t\r]/.test(text)) text = "'"+text;
    return '"' + text.replaceAll('"','""') + '"';
  };
  const selection = !place ? 'All places' : place === 'shared' ? 'Multiple places' : areaName(place,ref);
  const csv = [['GAC edition','Calendar year','IATI ID','Project','Implementing partner',
    'All listed places','All purpose codes','Project commitments CAD','Net project disbursements CAD',
    'Place filter','Counts toward selected total']];
  for (const r of rows) csv.push([edition,year || 'All incl. undated','CA-3-'+r.p.id,r.p.title,r.p.partner,
    r.p.codes.map(c => areaName(c,ref)).join(' | '), r.p.sectors.map(([c]) => c).join(' | '),
    r.commitments ? r.committed/100 : '', r.payments ? r.paid/100 : '',
    selection, !place || place === r.p.key ? 'Yes' : 'No']);
  return csv.map(row => row.map(quote).join(',')).join('\r\n')+'\r\n';
}

// Same scope as the headline. An annual total never assigns part of a shared project.
export function byYear(items, filters) {
  const {rows} = select(items, {...filters,year:''});
  const buckets = new Map();
  for (const {p} of rows) {
    if (filters.place && p.key!==filters.place) continue;
    for (const [dt, kind, amount] of p.tx) {
      const y = dt === undated ? '' : dt.slice(0,4);
      if (!buckets.has(y)) buckets.set(y,{year:y, paid:0, committed:0, payments:0, commitments:0});
      const row = buckets.get(y);
      if (kind===2) { row.committed+=amount; row.commitments++; }
      else { row.paid+=amount; row.payments++; }
    }
  }
  return [...buckets.values()].sort((a,b)=>b.year.localeCompare(a.year));
}

export function namedPartner(name) {
  return name && clean(name) !== 'uncoded' ? name.trim() : '';
}

export function grantLinks(name, reviewed) {
  const partner = namedPartner(name);
  if (!partner) return [];
  const links = [];
  if (reviewed.includes(partner)) links.push(['Search Grant Trail for '+partner,
    'https://coolcode.ca/granttrail/#q='+encodeURIComponent(partner)]);
  const query = '"'+partner.replaceAll('"','').trim()+'"';
  links.push(['Search federal grants for '+partner,
    'https://search.open.canada.ca/grants/?search_text='+encodeURIComponent(query)]);
  return links;
}
