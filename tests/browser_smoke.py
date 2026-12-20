"""End-to-end checks with all external requests blocked."""
import csv
from decimal import Decimal
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def check_regions(page):
    # Reproduce geography coverage and sums without the browser's indexing functions.
    projects = json.loads((ROOT/'dist/data/projects.json').read_text())
    labels = json.loads((ROOT/'dist/reference.json').read_text())['Region']
    listed = {code for p in projects for code, _ in p['areas'] if code in labels}
    options = page.locator('#place optgroup[label="Regions and unspecified"] option')
    assert set(options.evaluate_all('els => els.map(el => el.value)')) == listed
    assert {'89','1031'} <= listed  # Europe and Caribbean
    page.locator('#clear').click()
    page.locator('#regions').click()
    if page.locator('#expand').is_visible():
        page.locator('#expand').click()
    ranked = {labels[p['areas'][0][0]] for p in projects if len(p['areas']) == 1
              and p['areas'][0][0] in labels and any(kind == 3 for _,kind,_ in p['tx'])}
    assert set(page.locator('#ranks button span').all_text_contents()) == ranked
    page.locator('#ranks button').filter(has_text=labels['1031']).click()
    expect(page.locator('#place')).to_have_value('1031')
    page.locator('#year').select_option('2025')
    exclusive = {p['id'] for p in projects if p['areas'] == [['1031',10000]]}
    cents = sum(n for p in projects if p['id'] in exclusive for dt,kind,n in p['tx']
                if dt.startswith('2025-') and kind == 3)
    expect(page.locator('#summary')).to_have_attribute('title',f'${cents/100:,.2f}')
    with page.expect_download() as download:
        page.locator('#download').click()
    with download.value.path().open(encoding='utf-8-sig', newline='') as data:
        rows = list(csv.DictReader(data))
    assert {row['Place filter'] for row in rows} == {labels['1031']}
    assert {row['Counts toward selected total'] for row in rows} == {'Yes','No'}
    assert len({row['IATI ID'] for row in rows}) == len(rows)
    counted = [row for row in rows if row['Counts toward selected total'] == 'Yes']
    assert all(row['IATI ID'][5:] in exclusive for row in counted)
    assert sum(Decimal(row['Net project disbursements CAD'] or '0')*100 for row in counted) == cents
    page.goto(page.url.split('#')[0]+'#place=missing&year=2025')
    expect(page.locator('#summary')).to_contain_text('No payments recorded')
    expect(page.locator('#scope')).to_contain_text('unavailable in the current edition')
    expect(page.locator('#download')).to_be_disabled()
    page.locator('#clear').click()
    expect(page.locator('#place')).to_have_value('')
    expect(page.locator('#download')).to_be_enabled()


def check_coverage(page,url):
    from datetime import datetime, timezone, timedelta
    from collections import Counter
    projects = json.loads((ROOT/'dist/data/projects.json').read_bytes())
    counts = Counter(code for p in projects for code in set(k for k,_ in p['areas'] if k.isalpha()))
    now=datetime.now(timezone.utc).replace(microsecond=0)
    at=(now-timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    doc={'status':'ok','checkedAt':at,'sample':{'total':len(projects),'countries':counts,'checkedAt':at}}
    page.route('**/data/coverage.json',lambda r:r.fulfill(json=doc))
    page.goto(url+'#coverage')
    expect(page.locator('#country-board')).to_be_visible()
    expect(page.locator('#file-count')).to_have_text(f'{len(projects):,}')
    expect(page.locator('#checkState')).to_be_hidden()
    page.select_option('#coverage-mode','gaps')
    expect(page.locator('#coverage-gap')).to_have_text('All reported counts agree.')
    expect(page.locator('#inspect-country')).to_be_hidden()
    counts['EG']+=1
    doc.update(status='rejected',checkedAt=now.strftime('%Y-%m-%dT%H:%M:%SZ'))
    page.reload()
    expect(page.locator('#checkState')).to_contain_text('Showing the previous')
    page.select_option('#coverage-mode','gaps')
    expect(page.locator('#coverage-place')).to_have_value('EG')
    expect(page.locator('#coverage-gap')).to_contain_text('1 more activity.')
    expect(page.locator('#file-count')).to_have_text(f"{counts['EG']-1:,}")
    expect(page.locator('#index-count')).to_have_text(f"{counts['EG']:,}")
    for width in [320,1280]:
        page.set_viewport_size({'width':width,'height':820})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.click('#inspect-country')
    expect(page.locator('#year')).to_have_value('')
    expect(page.locator('#place')).to_have_value('EG')
    expect(page.locator('#results')).to_contain_text(f"{counts['EG']-1:,} project")
    doc['sample']=None
    page.reload()
    expect(page.locator('#checkState')).to_contain_text('No previous comparison')
    expect(page.locator('#workspace')).to_be_visible()
    doc.clear()
    page.reload()
    expect(page.locator('#checkState')).to_contain_text('unavailable')
    expect(page.locator('#workspace')).to_be_visible()
    page.unroute('**/data/coverage.json')


def main():
    screenshots = ROOT / 'browser-checks'
    screenshots.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(ROOT / 'dist', Path(tmp) / 'aidatlas')
        server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=tmp))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as driver:
                browser = driver.chromium.launch(executable_path=os.getenv('CHROME_BIN') or None,
                                                 args=['--no-sandbox'] if os.getenv('CHROME_BIN') else [])
                page = browser.new_page(viewport={'width':1340, 'height':990})
                errors, outbound = [], []
                page.on('pageerror', lambda error: errors.append(str(error)))
                url = f'http://127.0.0.1:{server.server_port}/aidatlas/'

                def local(route):
                    if route.request.url.endswith('/assets/tool-metrics.js'):
                        return route.fulfill(content_type='application/javascript', body='')
                    if route.request.url.startswith(url):
                        return route.continue_()
                    outbound.append(route.request.url)
                    route.abort()

                page.route('**/*',local)
                page.goto(url)
                expect(page.locator('#workspace')).to_be_visible(timeout=10000)
                assert page.locator('#earth path.pickable').count() > 100
                assert page.locator('#ranks button').count() > 0
                page.screenshot(path=screenshots/'desktop.png')
                page.locator('#history summary').click()
                page.locator('#years button').first.click()
                assert page.locator('#year').input_value()
                page.locator('#clear').click()
                page.locator('#expand').click()
                expect(page.locator('#expand')).to_have_attribute('aria-expanded','true')
                page.locator('#regions').click()
                expect(page.locator('#ranktitle')).to_have_text('Top regions')
                page.locator('#ranks button').first.click()
                assert page.locator('#place').input_value().isdigit()
                check_regions(page)
                page.locator('#clear').click()
                page.locator('#committed').click()
                expect(page.locator('#summary')).to_contain_text('committed')
                page.locator('#earth [data-code="UA"]').dispatch_event('click')
                expect(page.locator('#place')).to_have_value('UA')
                expect(page.locator('#results')).to_contain_text('Ukraine')
                page.locator('#next').click()
                expect(page.locator('#page')).to_contain_text('2 of')
                page.locator('#clear').click()
                page.locator('#query').fill('<img src=x onerror=alert(1)>')
                expect(page.locator('#results')).to_contain_text('No projects')
                expect(page.locator('img')).to_have_count(0)
                page.locator('#query').fill('P002365004')
                with page.expect_download() as download:
                    page.locator('#download').click()
                csv = download.value.path().read_text(encoding='utf-8-sig')
                assert 'CA-3-P002365004' in csv
                page.set_viewport_size({'width':390, 'height':844})
                page.goto(url)
                expect(page.locator('#workspace')).to_be_visible()
                page.screenshot(path=screenshots/'mobile.png')
                assert page.locator('#summary').bounding_box()['y'] < 760
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.locator('#year').select_option('2025')
                page.locator('#query').fill('P010384001')
                page.locator('#place').select_option('JM')
                expect(page.locator('#summary')).to_contain_text('No payments recorded for this place alone')
                expect(page.locator('#results')).to_contain_text('1 project listing Jamaica')
                page.locator('#place').select_option('shared')
                expect(page.locator('#summary')).to_have_attribute('title','$2,000,000.00')
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.locator('#examples button').filter(has_text='Egypt').first.click()
                expect(page.locator('#detail')).to_be_visible()
                expect(page.locator('#story')).to_contain_text('UN Women')
                assert 'search_text=%22UN%20Women%22' in page.locator('#story a').last.get_attribute('href')
                assert not page.locator('#story a[href*="granttrail"]').count()
                page.screenshot(path=screenshots/'project.png')
                page.keyboard.press('Escape')
                expect(page.locator('#detail')).not_to_be_visible()
                page.goto(url+'#project=A030950001')
                expect(page.locator('#story')).to_contain_text('No implementing partner named')
                assert not page.locator('#story a[href*="grant"]').count()
                page.goto(url+'#project=A030584001')
                expect(page.locator('#story a[href*="granttrail"]')).to_have_count(1)
                page.locator('#story button').filter(has_text='projects with this partner').click()
                expect(page.locator('#query')).to_have_value('partner:McGill University')
                expect(page.locator('#report')).to_contain_text('McGill University')
                page.goto(url+'#project=P002365004')
                expect(page.locator('#detail')).to_be_visible()
                page.locator('#close').click()
                page.locator('#sector').select_option('140')
                expect(page.locator('#results')).not_to_contain_text('No projects')
                for width in [320, 740, 980]:
                    page.set_viewport_size({'width':width,'height':800})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),width
                check_coverage(page,url)
                assert not errors and not outbound,(errors,outbound)
                page.route('**/data/projects.json',lambda route: route.fulfill(json=[]))
                page.reload()
                expect(page.locator('#loading')).to_contain_text('Could not verify')
                expect(page.locator('#workspace')).to_be_hidden()
                browser.close()
            print('Passed desktop and mobile, map, regional, dialog, CSV, link, malformed data and privacy tests.')
        finally:
            server.shutdown()


if __name__ == '__main__':
    main()
