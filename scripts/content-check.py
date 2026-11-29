#!/usr/bin/env python3
"""Validate frozen content independently of the site generator (stdlib only)."""
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent / 'content'
BASE = '{{BASE}}'
PAGINATION = {'/novosti/', '/1/', '/2/', '/3/'}
TAGS = set('a abbr article b blockquote br caption cite dd details div dl dt em figcaption figure h2 h3 h4 h5 h6 hr i li mark nav ol p q s section small span strong sub summary sup table tbody td th thead tfoot time tr u ul'.split())
ATTRS = set('class id datetime aria-label aria-current scope colspan rowspan start'.split())
FIELDS = set('route source title description h1 kind html'.split())
KINDS = {'news-index', 'service', 'contacts', 'about', 'article', 'legal', 'catalog', 'careers'}


class Fragment(HTMLParser):
    def __init__(self, html, routes):
        super().__init__()
        self.routes = routes
        self.tags = Counter()
        self.links = []
        self.in_pagination = False
        self.pagination = []
        self.text = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags[tag] += 1
        assert tag in TAGS, f'Unsupported tag: {tag}'
        assert all(k in ATTRS or (tag == 'a' and k == 'href') for k, _ in attrs), f'Unsupported attrs: {attrs}'
        attrs = dict(attrs)
        if tag == 'nav' and attrs.get('class') == 'pagination':
            self.in_pagination = True
        if tag == 'a':
            href = attrs.get('href', '')
            assert href, 'Empty link'
            if href.startswith(BASE):
                dest = urlsplit(href[len(BASE):]).path
                assert dest in self.routes, f'Unknown target {href}'
                self.links.append(dest)
                if self.in_pagination:
                    self.pagination.append(dest)
            elif not href.startswith('#'):
                url = urlsplit(href)
                assert url.scheme in {'http', 'https', 'tel', 'mailto'}, f'Unsafe or unscoped link: {href}'
                assert url.netloc not in {'vetnasvyaz.ru', 'www.vetnasvyaz.ru'} or not re.fullmatch(r'/[a-z0-9/-]*(?:\.html)?', url.path), f'Unrewritten content link: {href}'

    def handle_endtag(self, tag):
        if tag == 'nav':
            self.in_pagination = False

    def handle_data(self, data):
        self.text.append(data)


def main():
    pages = json.loads((ROOT / 'pages.json').read_text())
    inventory = json.loads((ROOT / 'route-inventory.json').read_text())
    routes = {p['route'] for p in pages}
    assert '/' not in routes and len(pages) == len(routes), 'Unexpected root or duplicate route'
    routes.add('/')
    allowed = {'canonical', 'canonical-alias', 'http-redirect'}
    sources = {r['canonical'] for r in inventory if r['type'] in allowed}
    for row in inventory:
        if row['sitemap'] or row['status'] == 200:
            assert row.get('route') in routes and row['type'] in allowed, f'Uncovered observation: {row}'
    totals = Counter()
    for p in pages:
        try:
            assert set(p) == FIELDS and all(isinstance(v, str) and v.strip() for v in p.values()), 'Invalid page record'
            assert re.fullmatch(r'/(?:[a-z0-9-]+/)+', p['route']), 'Invalid route'
            assert p['kind'] in KINDS and p['source'] in sources, 'Invalid template or unobserved source'
            f = Fragment(p['html'], routes)
            assert ''.join(f.text).strip(), 'Empty page body'
            if p['route'] in PAGINATION:
                assert set(f.pagination) == PAGINATION - {p['route']}, 'Incomplete pagination'
            totals.update(f.tags)
        except AssertionError as ex:
            raise SystemExit(f'{p["route"]}: {ex}') from ex
    assert '/politika-konfidencialnosti/' in routes and '/uslugi-i-tseny/' in routes and totals['tr'], 'Missing legal or price content'
    print(f'{len(pages)} inner pages; {len(inventory)} URL observations; {totals["tr"]} table rows; {totals["a"]} links; checks passed.')


if __name__ == '__main__':
    main()
