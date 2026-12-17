"""Finish ordinary CoolCode HTML pages without adding a visit counter."""
from html.parser import HTMLParser
from urllib.parse import urlsplit

INCLUDE = '<script defer src="/assets/tool-finder.js" referrerpolicy="no-referrer"></script>'
BUNDLES = {f'/assets/tool-{name}.js' for name in ('metrics', 'layout', 'finder')}


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = False
        self.head_end = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'script':
            src = urlsplit(a.get('src') or '')
            if src.netloc in ('', 'coolcode.ca') and src.path in BUNDLES:
                self.skip = True
        if tag == 'body' and 'data-no-coolcode-layout' in a:
            self.skip = True
        if tag == 'meta' and (a.get('http-equiv') or '').lower() == 'refresh':
            self.skip = True

    def handle_endtag(self, tag):
        if tag == 'head' and self.head_end is None:
            self.head_end = self.getpos()


def finish_navigation(stage):
    for path in stage.rglob('*.html'):
        text = path.read_text(encoding='utf-8')
        page = Page()
        page.feed(text)
        page.close()
        if page.skip or page.head_end is None:
            continue
        line, column = page.head_end
        offset = sum(len(part) + 1 for part in text.split('\n', line - 1)[:-1]) + column
        path.write_text(text[:offset] + INCLUDE + '\n' + text[offset:], encoding='utf-8')
