import {compareCoverage} from './coverage.mjs';
import {grantLinks, namedPartner, indexProjects, byYear, areaName, geography, groupName, purpose, select, totals, rowsCSV, undated} from './model.mjs';

const $ = id => document.getElementById(id);
const make = (tag, text, cls) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
};
const link = (text, href) => Object.assign(make('a',text), {href});
const svg = name => document.createElementNS('http://www.w3.org/2000/svg',name);
const commas = n => n.toLocaleString('en-CA');
const full = new Intl.NumberFormat('en-CA',{style:'currency', currency:'CAD'});
const short = new Intl.NumberFormat('en-CA',{style:'currency', currency:'CAD', notation:'compact',maximumSignificantDigits:3});
const exact = cents => full.format(cents/100);
const compact = cents => short.format(cents/100);
const display = (amount, count) => count ? compact(amount) : '—';
const fmtDate = s => new Date(s).toLocaleDateString('en-CA',{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});

async function get(path) {
  const res = await fetch(new URL(path,import.meta.url));
  if (!res.ok) throw Error(path);
  return res.json();
}

async function load() {
  const [ref, config, meta, projects] = await Promise.all(
    ['reference.json','config.json','data/manifest.json','data/projects.json'].map(get));
  const index = indexProjects(projects,ref);
  const verify = select(index.items);
  if (meta.schema !== 1 || projects.length !== meta.project_count || verify.paid !== meta.disbursements.cents ||
      verify.committed !== meta.commitments.cents || verify.rows.reduce((n,t)=>n+t.commitments+t.payments,0) !== meta.transaction_count)
    throw Error('Snapshot does not reconcile');
  const placeName = code => Object.hasOwn(ref.Country,code) || Object.hasOwn(ref.Region,code) ?
    areaName(code,ref) : 'Unknown place';
  const fields = ['query','place','sector','year'];
  const current = String(Number(meta.edition.slice(0,4))-1);
  const defaults = {year:config.initialYear === 'previous' && index.years.includes(current) ? current : ''};
  let metric = 'paid', regional = false, expanded=false, page = 1, result;

  function options(el, codes, label) {
    for (const c of codes.sort((a,b) => label(a).localeCompare(label(b)))) el.append(new Option(label(c),c));
  }
  for (const [kind,label] of [['country','Countries and territories'],['region','Regions and unspecified']]) {
    const group = Object.assign(make('optgroup'),{label});
    options(group, [...index.places].filter(c => geography(c,ref)===kind), placeName);
    $('place').append(group);
  }
  options($('sector'),[...index.sectors],code => groupName(code,ref));
  for (const y of index.years) $('year').append(new Option(y+(meta.edition.startsWith(y)?' to date':''),y));
  const read = () => Object.fromEntries(fields.map(id => [id,$(id).value]));
  const unavailable = code => code && code !== 'shared' && !index.places.has(code);
  function set(filters) {
    // A saved code missing in this edition must never silently show the all-places total.
    $('place').querySelector('option:disabled')?.remove();
    if (unavailable(filters.place)) {
      const option = new Option(placeName(filters.place)+' (unavailable)',filters.place);
      option.disabled = true;
      $('place').append(option);
    }
    for (const id of fields) {
      $(id).value = id==='place' ? filters.place || '' : (filters[id] || '').slice(0,$(id).maxLength>0?$(id).maxLength:140);
      if ($(id).selectedIndex === -1) $(id).value = '';
    }
  }
  function shareURL(project) {
    const search = new URLSearchParams({...read(),metric});
    if (regional) search.set('rank','regions');
    if (project) search.set('project',project);
    const url = new URL(location.href);
    url.hash = search.toString();
    return url.href;
  }
  async function copy(target, project) {
    const text = shareURL(project);
    try {
      await navigator.clipboard.writeText(text);
      target.textContent = 'Link copied with your filters.';
    } catch {
      const input = Object.assign(make('input'),{value:text, readOnly:true});
      input.setAttribute('aria-label','Link to copy');
      target.replaceChildren('Copy this link ', input);
      input.select();
    }
  }

  $('edition').textContent = 'Global Affairs Canada edition of '+fmtDate(meta.edition)+'. Checked '+fmtDate(meta.checked_at)+
    ' UTC. '+commas(meta.project_count)+' activities and '+commas(meta.transaction_count)+' transactions across '+meta.sources.length+' files.';
  $('unknown').textContent = commas(meta.undated)+' transactions dated 1900-01-01 are treated as undated and included only in All years. '+
    commas(meta.missing_partner)+' activities leave the partner blank. '+
    commas(projects.filter(p=>p.partner && !namedPartner(p.partner)).length)+' list “Uncoded” instead of a name.';
  const paths = ref.paths.map(([code,d]) => {
    const path = svg('path');
    path.setAttribute('d',d);
    path.dataset.code = code;
    const title = svg('title');
    path.append(title);
    path.addEventListener('pointermove',e => {
      if (e.pointerType === 'touch' || !title.textContent) return;
      $('tip').textContent = title.textContent;
      $('tip').hidden = false;
      $('tip').style.left = Math.max(8,Math.min(innerWidth-$('tip').offsetWidth-8,e.clientX+12))+'px';
      $('tip').style.top = Math.max(8,e.clientY-$('tip').offsetHeight-10)+'px';
    });
    path.onpointerleave = () => $('tip').hidden = true;
    path.onclick = () => { if (index.places.has(code)) choose(code); };
    $('earth').append(path);
    return {code,path,title};
  });
  const breaks = config.mapBreaksCAD;
  ['No amount','Net negative','Under '+compact(breaks[0]*100),...breaks.map(n=>compact(n*100)+'+')].forEach((text,i)=>{
    const span = make('span',text);
    span.dataset.tint = i;
    $('legend').append(span);
  });

  function choose(c) {
    $('tip').hidden = true;
    $('place').value = $('place').value === c ? '' : c;
    render();
    $('report').focus({preventScroll:true});
    $('report').scrollIntoView({block:'start'});
  }

  function paint({year, place}) {
    const period = year ? year+(meta.edition.startsWith(year)?' to '+fmtDate(meta.edition):'') : 'All years';
    const action = metric === 'paid' ? 'paid out' : 'committed';
    const selected = place && place !== 'shared' ? ' · '+placeName(place)+' projects' : place ? ' · Multiple places' : '';
    const amount = place && place !== 'shared' ? result.single+result.regional : result[metric];
    const hasTx = place && place !== 'shared' ? result.amounts.has(place) :
      result.rows.some(t => metric === 'paid' ? t.payments : t.commitments);
    $('kicker').textContent = 'Global Affairs Canada  /  '+period+'  /  CAD'+selected;
    $('summary').textContent = hasTx ? compact(amount)+' '+action+(place && place !== 'shared' ? ' · single place only' : '') :
      'No '+(metric === 'paid'?'payments':'commitments')+' recorded'+(place && place !== 'shared'?' for this place alone':'');
    $('summary').title = hasTx ? exact(amount) : '';
    $('split').textContent = place || !hasTx ? '' : 'Single country '+compact(result.single)+
      '   ·   Region or unspecified '+compact(result.regional)+'   ·   Multiple places '+compact(result.shared);
    for (const key of ['paid','committed']) $(key).setAttribute('aria-pressed',metric===key);
    for (const {code,path,title} of paths) {
      const value = result.amounts.get(code);
      const tint = value === undefined || value===0 ? 0 : value<0 ? 1 : 2+breaks.filter(b=>value>=b*100).length;
      path.dataset.tint = tint;
      path.classList.toggle('pickable',index.places.has(code));
      path.classList.toggle('selected',place===code);
      title.textContent = !ref.Country[code] ? '' : placeName(code)+' · '+(value===undefined?'No records for this measure':exact(value)+' '+action);
    }
    $('ranktitle').textContent = regional ? 'Top regions' : 'Top countries';
    $('regions').textContent = regional ? 'Show countries' : 'Show regions';
    const ranks = [...result.amounts].filter(([c])=>geography(c,ref)===(regional?'region':'country')).sort((a,b)=>b[1]-a[1]);
    $('expand').hidden = ranks.length<=config.rankLimit;
    $('expand').textContent = expanded ? 'Show top '+config.rankLimit : 'View all '+ranks.length;
    $('expand').setAttribute('aria-expanded',String(expanded));
    $('ranks').classList.toggle('expanded',expanded);
    if (!expanded) ranks.splice(config.rankLimit);
    $('ranks').replaceChildren();
    if (!ranks.length) $('ranks').append(make('p','No single '+(regional?'region':'country')+' entries for these filters.'));
    for (const [code,n] of ranks) {
      const b = make('button'), bar = make('i');
      bar.style.width = (Math.max(0,n)/Math.max(1,ranks[0][1])*100)+'%';
      b.append(make('span',placeName(code)),make('strong',compact(n)),bar);
      b.title = placeName(code)+' · '+exact(n);
      b.setAttribute('aria-pressed',place===code);
      b.onclick = () => choose(code);
      $('ranks').append(b);
    }
    $('mapcaption').textContent = 'Choose a country for projects. Map and rankings compare single-place projects across all locations. Source edition '+fmtDate(meta.edition)+'.';
  }

  function openProject(p) {
    const detail = $('detail');
    $('identity').textContent = 'CA-3-'+p.id+' · '+(ref.ActivityStatus[p.status] || 'Status '+p.status);
    $('projectname').textContent = p.title;
    const body = $('story'), t = totals(p,'');
    body.replaceChildren(make('p',namedPartner(p.partner) || 'No implementing partner named','byline'),
      make('p','All years · '+(t.commitments?exact(t.committed):'—')+' committed · '+(t.payments?exact(t.paid):'—')+' paid out, net','net'),
      make('h3','Transactions in Canadian dollars'));
    const table = make('table');
    const head = table.createTHead().insertRow();
    for (const label of ['Date','Type','CAD']) head.append(make('th',label));
    const tbody = table.createTBody();
    for (const [day,kind,cents] of p.tx) {
      const tr = tbody.insertRow();
      if (cents<0) tr.className = 'negative';
      tr.append(make('td',day===undated?'Unknown':fmtDate(day)),
        make('td',kind===2?'Commitment':cents<0?'Adjustment':'Payment'), make('td',exact(cents)));
    }
    const wrap = make('div',undefined,'scroll');
    wrap.append(table);
    body.append(wrap,make('h3','Project shares'),make('p','Shares describe the project as a whole. Payment destinations can differ.'));
    for (const [pairs, label] of [[p.areas,placeName],[p.sectors,c=>purpose(c,ref)+' ('+c+')']]) {
      const group = make('ul');
      for (const [c,n] of pairs) group.append(make('li',label(c)+' · '+n/100+'%'));
      body.append(group);
    }
    body.append(make('p','Source edition '+fmtDate(meta.edition)+' · Global Affairs Canada'),
      link('Open official project profile','https://w05.international.gc.ca/projectbrowser-banqueprojets/project-projet/details/'+encodeURIComponent(p.id)+'?Lang=eng'));
    const partner = namedPartner(p.partner);
    if (partner) {
      const related = index.items.filter(item => item.partner===p.partner).length;
      if (related>1) {
        const button = make('button','See all '+commas(related)+' projects with this partner');
        button.onclick = () => {
          detail.close();
          set({query:'partner:'+partner});
          metric='paid'; regional=false;
          render();
          $('query').focus();
        };
        body.append(make('br'),button);
      }
      body.append(make('h3','Other funding records'));
      for (const [label,url] of grantLinks(partner,config.grantTrail || []))
        body.append(link(label,url),make('br'));
      body.append(make('small','These searches use the partner name. Similar names can refer to a different organization or award.'));
    }
    const share = make('button','Copy project link'), msg = make('p');
    msg.setAttribute('role','status');
    share.onclick = () => copy(msg,p.id);
    body.append(share,msg);
    detail.showModal();
    detail.scrollTop = 0;
  }
  $('close').onclick = () => $('detail').close();

  function list(filters) {
    const n = result.rows.length, size = config.pageSize;
    const place = filters.place;
    const subset = place && place !== 'shared';
    $('jump').textContent = n ? 'See '+commas(n)+(n===1?' project':' projects')+' ↓' : 'No projects';
    $('results').textContent = (n?commas(n):'No')+(n===1?' project':' projects')+(subset?' listing '+placeName(place):'')+' · '+(filters.year||'All years');
    const extra = subset && n>result.singleCount ? commas(n-result.singleCount)+' also list other places. These projects appear below but are excluded from the headline. To match it in the CSV, filter “Counts toward selected total” to Yes. ' : '';
    $('scope').textContent = unavailable(place) ? 'This place is unavailable in the current edition. Choose another place or clear your filters.' :
      n ? extra+'Whole projects in CAD, including adjustments. Choose a project to see every payment.' : 'Try all years or clear your filters.';
    $('projects').replaceChildren();
    for (const r of result.rows.slice((page-1)*size,page*size)) {
      const {p} = r;
      const b = make('button',undefined,'project'), main = make('span');
      const geo = place && place!=='shared' ? placeName(place) : placeName(p.codes[0]);
      const tag = geo+(p.codes.length>1?' + '+(p.codes.length-1)+' more':'');
      main.append(make('strong',p.title),make('small',[tag,namedPartner(p.partner),p.id].filter(Boolean).join(' · ')));
      b.append(main);
      for (const [value,count,label] of [[r.paid,r.payments,'Paid out'],[r.committed,r.commitments,'Committed']]) {
        const cell = make('span', display(value,count));
        cell.title = count ? exact(value) : 'No entry';
        cell.prepend(make('small',label));
        b.append(cell);
      }
      b.append(make('span','›'));
      b.onclick = () => openProject(p);
      $('projects').append(b);
    }
    $('paging').hidden = n<=size;
    $('page').textContent = page+' of '+Math.ceil(n/size);
    $('prev').disabled = page<=1;
    $('next').disabled = page*size>=n;
    $('download').disabled = !n;
  }
  function history() {
    if (!$('history').open) return;
    const filters = read();
    const list = byYear(index.items,filters);
    $('years').replaceChildren();
    const where = !filters.place ? 'All places' : filters.place==='shared' ? 'Multiple places' : placeName(filters.place)+' only';
    $('historyScope').textContent = !list.length ? 'No transactions in this scope.' :
      where+' · Whole projects in CAD. Early coverage is limited. Select a year to see its records.';
    for (const {year,paid,committed,payments,commitments} of list) {
      const row = make('tr');
      const cell = make('td');
      if (year) {
        const button = make('button',year+(meta.edition.startsWith(year)?' to date':''));
        button.setAttribute('aria-pressed', filters.year===year);
        button.onclick = () => {
          $('year').value = year;
          $('history').open = false;
          render();
          $('report').focus({preventScroll:true});
          $('report').scrollIntoView({block:'start'});
        };
        cell.append(button);
      } else cell.textContent = 'Undated';
      row.append(cell,make('td',payments ? exact(paid) : '—'),make('td',commitments ? exact(committed) : '—'));
      $('years').append(row);
    }
  }
  $('history').ontoggle = history;

  function render() {
    page = 1;
    $('shareStatus').replaceChildren();
    const filters = read();
    result = select(index.items,{...filters,metric});
    paint(filters);
    history();
    list(filters);
  }
  for (const id of fields) $(id).oninput = render;
  for (const key of ['paid','committed']) $(key).onclick = () => { metric = key; render(); };
  $('expand').onclick = () => { expanded=!expanded; paint(read()); $('ranks').scrollTop=0; };
  $('regions').onclick = () => { regional=!regional; expanded=false; paint(read()); };
  for (const [id,d] of [['prev',-1],['next',1]]) $(id).onclick = () => {
    page+=d; list(read()); $('report').focus({preventScroll:true}); $('report').scrollIntoView();
  };
  $('clear').onclick = () => { set({}); metric='paid'; regional=false; render(); };
  $('share').onclick = () => copy($('shareStatus'));
  $('download').onclick = () => {
    const csv = rowsCSV(result.rows,$('year').value,ref,meta.edition,$('place').value);
    const href = URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));
    const a = link('CSV',href);
    a.download = 'aid-atlas-'+($('year').value || 'all')+'.csv';
    a.click(); setTimeout(()=>URL.revokeObjectURL(href),20000);
  };
  for (const preset of config.examples) {
    const b = make('button',preset.label);
    const match = index.items.find(p=>p.id===preset.project);
    if (preset.project && !match) continue;
    b.onclick = () => { set(preset); metric='paid'; render(); if (match) openProject(match); };
    $('examples').append(b);
  }
  function restore(event) {
    const params = new URLSearchParams(location.hash.slice(1));
    if (location.hash==='#coverage') {
      $('coverage').open = true;
      requestAnimationFrame(()=>$('coverage').scrollIntoView());
      if (event) return;
    }
    if (event && ['#main','#report'].includes(location.hash)) return;
    if ($('detail').open) $('detail').close();
    metric = params.get('metric') === 'committed' ? 'committed' : 'paid';
    regional = params.get('rank') === 'regions';
    expanded = false;
    set([...fields,'project'].some(k=>params.has(k)) ? Object.fromEntries(params) : defaults);
    render();
    $('workspace').hidden = false;
    $('loading').hidden = true;
    if (Date.now()-Date.parse(meta.edition)>15*86400000) {
      $('loading').textContent = 'These records are more than two weeks old. Latest source edition here is '+fmtDate(meta.edition)+'.';
      $('loading').hidden = false;
    }
    const linked = index.items.find(p=>p.id===params.get('project'));
    if (linked) openProject(linked);
    else if (params.has('project')) {
      $('loading').textContent = 'This project ID is missing from the current edition.';
      $('loading').hidden = false;
    }
  }
  $('query').onkeydown = ev => {
    if (ev.key === 'Enter') {
      $('report').focus({preventScroll:true});
      $('report').scrollIntoView();
    }
  };
  async function coverage() {
    if (!$('coverage').open) return;
    $('coverage').removeEventListener('toggle',coverage);
    const state = $('checkState');
    try {
      const report = await get('data/coverage.json');
      const {rows,warning} = compareCoverage(report,index.items,ref);
      state.textContent = warning;
      state.hidden = !warning;
      if (!rows.length) return;
      const country = $('coverage-place');
      const countries = rows.filter(r=>r.code);
      const gaps = countries.filter(r=>r.files!==r.datastore);
      $('coverage-scope').textContent = commas(gaps.length)+' of '+commas(countries.length)+
        ' countries and territories have different counts. Choosing “See projects” clears the map filters and opens the matching Aid Atlas activities.';
      $('file-day').textContent = 'Edition '+fmtDate(meta.edition);
      $('index-day').textContent = 'Checked '+fmtDate(report.sample.checkedAt)+' UTC';
      const show = () => {
        const row = !country.disabled && rows.find(r=>r.code===country.value);
        $('coverage-totals').hidden = !row;
        $('inspect-country').hidden = !row?.files;
        if (!row) {
          $('coverage-gap').textContent = 'All reported counts agree.';
          return;
        }
        $('file-count').textContent = commas(row.files);
        $('index-count').textContent = commas(row.datastore);
        const delta = row.datastore-row.files;
        $('coverage-gap').textContent = !delta ? 'Same activity count in both sources.' :
          'The Datastore lists '+commas(Math.abs(delta))+(delta>0?' more':' fewer')+
          (Math.abs(delta)===1?' activity.':' activities.');
        $('inspect-country').onclick = () => {
          set({place:row.code});
          metric='paid'; regional=false; render();
          $('report').focus({preventScroll:true});
          $('report').scrollIntoView();
        };
      };
      const choose = selected => {
        const visible = $('coverage-mode').value==='gaps' ? rows.filter(r=>r.files!==r.datastore) : rows;
        country.replaceChildren(...visible.map(r=>new Option(r.label,r.code)));
        country.disabled = !visible.length;
        if (visible.some(r=>r.code===selected)) country.value = selected;
        show();
      };
      country.onchange = show;
      $('coverage-mode').onchange = ()=>choose(country.value);
      choose($('place').value);
      $('country-board').hidden = false;
    } catch {
      state.hidden = false;
      state.textContent = 'The Datastore comparison is unavailable. The project index and transaction totals use the saved Canadian files.';
    }
  }
  $('coverage').addEventListener('toggle', coverage);
  restore();
  window.addEventListener('hashchange',restore);
}

load().catch(() => {
  $('loading').hidden = false;
  $('loading').textContent = 'Could not verify the Canadian aid data. Reload to try again, or report this issue using the link below.';
});
