"""End-to-end checks with all external requests blocked."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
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
                assert len(page.locator('#place').input_value()) == 3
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
