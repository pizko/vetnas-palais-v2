#!/usr/bin/env python3
"""Import public HTML into a static, text-first preview. Requires beautifulsoup4.

Pass live sitemap XML, optional URL/path seeds, and an optional raw HTTP cache.
Only GET requests to the public origin are allowed; no embedded assets are fetched.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup, Comment

ORIGIN = 'https://vetnasvyaz.ru'
HOSTS = {'vetnasvyaz.ru', 'www.vetnasvyaz.ru'}
OUT = Path(__file__).resolve().parent.parent / 'content'
BASE = '{{BASE}}'
PAGINATION = ('/novosti/', '/1/', '/2/', '/3/')
INFO = {'/contacts/': 'contacts', '/o-kompanii/': 'about', '/vakansii/': 'careers',
        '/politika-konfidencialnosti/': 'legal', '/uslugi-i-tseny/': 'catalog'}
ALLOWED = set('a abbr article b blockquote br caption cite dd details div dl dt em figcaption figure h2 h3 h4 h5 h6 hr i li mark nav ol p q s section small span strong sub summary sup table tbody td th thead tfoot time tr u ul'.split())
DROP = set('script style template noscript iframe object embed img picture source video audio svg math canvas input button textarea select link meta base'.split())
CLASS_MAP = {'concept-service-grid': 'service-grid', 'concept-service-card': 'service-card',
             'concept-contact-grid': 'contact-grid', 'concept-contact-card': 'contact-card',
             'concept-news-grid': 'news-grid', 'concept-news-card': 'news-card',
             'concept-news-card__date': 'news-date', 'concept-news-card__excerpt': 'news-excerpt',
             'g-article-list': 'news-grid', 'g-article': 'news-card', 'g-article__name': 'news-title',
             'concept-article__actions': 'article-actions'}
PATH = re.compile(r'/(?:[a-z0-9-]+/)*(?:[a-z0-9-]+(?:\.html)?/?)?\Z')
MEDIA = re.compile(r'\.(?:avif|png|jpe?g|webp|gif|svg|ico|bmp|tiff?|mp[34]|mov|webm)(?:\.\d+)?$', re.I)


def text(tag):
    return ' '.join(tag.get_text(' ', strip=True).split()) if tag else ''


def normalized(path):
    if path == '/index.html':
        return '/'
    return path.removesuffix('/index.html').rstrip('/') + '/'


def local_url(url):
    p = urlsplit(url)
    return p.scheme in {'http', 'https'} and p.netloc.lower() in HOSTS


class Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not local_url(newurl):
            raise HTTPError(req.full_url, code, 'External redirect', headers, fp)
        req.redirects.append({'status': code, 'to': newurl})
        result = super().redirect_request(req, fp, code, msg, headers, newurl)
        result.redirects = req.redirects
        return result


def fetch(path, cache):
    key = hashlib.sha256(path.encode()).hexdigest()
    raw = cache / key
    info = raw.with_suffix('.json')
    if info.exists():
        d = json.loads(info.read_text())
        if d['status'] not in {0, 429, 500, 502, 503, 504}:
            return d
    url = ORIGIN + path
    opener = build_opener(Redirects)
    for i in range(3):
        req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (public content audit)'})
        req.redirects = []
        try:
            with opener.open(req, timeout=12) as response:
                body = response.read(2_000_001)
                d = dict(path=path, final=response.url, status=response.status, type=response.headers.get_content_type(), file=key)
            if d['type'] == 'text/html' and len(body) <= 2_000_000:
                raw.write_bytes(body)
            break
        except HTTPError as e:
            d = dict(path=path, final=e.url, status=e.code)
            if e.code not in {429, 500, 502, 503, 504}:
                break
            delay = e.headers.get('Retry-After', '')
            time.sleep(min(int(delay), 60) if delay.isdigit() else 3 * (i + 1))
        except (URLError, TimeoutError) as e:
            d = dict(path=path, status=0, error=str(e))
            time.sleep(i + 1)
    if req.redirects:
        d['redirects'] = req.redirects
    info.write_text(json.dumps(d))
    time.sleep(.15)
    return d


def doc(record, cache):
    if record['status'] == 200 and record.get('type') == 'text/html':
        f = cache / record['file']
        if f.exists():
            return BeautifulSoup(f.read_bytes(), 'html.parser')
    return None


def canonical(soup, final):
    c = soup.select_one('link[rel=canonical][href]')
    result = urljoin(final, c['href']) if c else final
    return result if local_url(result) else final


def candidates(soup, source):
    for a in soup.select('a[href]'):
        url = urljoin(source, a['href'])
        if local_url(url) and PATH.fullmatch(urlsplit(url).path):
            yield urlsplit(url).path


def rewrite(href, source, lookup, current, broken):
    href = href.strip()
    if not href or href == '#':
        return None
    try:
        u = urlsplit(urljoin(source, href))
    except ValueError:
        return None
    if u.scheme in {'tel', 'mailto'} and u.path and not u.netloc:
        return href
    if u.scheme not in {'http', 'https'} or not u.netloc or u.username or u.password:
        return None
    if MEDIA.search(u.path):
        return None  # Do not even link directly to unapproved clinical/staff images.
    if u.netloc.lower() in HOSTS:
        route = lookup.get(u.path)
        if route:
            if href.startswith('#') and route == current:
                return href
            return BASE + route + ('?' + u.query if u.query else '') + ('#' + u.fragment if u.fragment else '')
        if PATH.fullmatch(u.path):
            broken.add((current, u.path))
            return None
    return u.geturl()


def sanitize(fragment, source, lookup, route, broken):
    for node in fragment.find_all(string=lambda s: isinstance(s, Comment)):
        node.extract()
    for el in list(fragment.find_all(True)):
        if not el.name:
            continue
        if el.name in DROP or el.has_attr('hidden') or el.get('aria-hidden') == 'true':
            el.decompose()
            continue
        if el.name == 'h1':
            el.name = 'h2'
        if el.name not in ALLOWED:
            el.unwrap()
            continue
        attrs = {}
        classes = [CLASS_MAP[c] for c in el.get('class', []) if c in CLASS_MAP]
        if classes:
            attrs['class'] = classes
        for key in ('id', 'datetime', 'aria-label', 'aria-current', 'scope', 'colspan', 'rowspan', 'start'):
            value = el.get(key, '')
            if value and (key != 'id' or re.fullmatch(r'[A-Za-z][\w:-]*', value)):
                attrs[key] = value
        if el.name == 'a':
            href = rewrite(el.get('href', ''), source, lookup, route, broken)
            if not href:
                el.unwrap()
                continue
            attrs['href'] = href
        el.attrs = attrs
    for el in reversed(fragment.find_all(['div', 'span', 'p', 'article', 'a', 'figure', 'section'])):
        if not text(el) and not el.has_attr('id') and not el.select_one('table,hr'):
            el.decompose()
        elif el.name in {'div', 'span'} and not el.attrs:
            el.unwrap()
    return fragment


def kind_for(route, core, source, listed_articles):
    if route in INFO:
        return INFO[route]
    if route in PAGINATION:
        return 'news-index'
    if route in listed_articles or route.startswith(('/novosti/', '/news/')) or core.select_one('.g-article__body, .concept-article'):
        return 'article'
    crumbs = [urlsplit(urljoin(source, a['href'])).path.rstrip('/') for a in core.select('.concept-breadcrumbs a[href]')]
    if '/novosti' in crumbs:
        return 'article'
    return 'service'


def extract(s, source, route, lookup, broken, listed_articles):
    m = s.main
    if not m or not m.h1:
        return None
    title = text(s.title) or text(m.h1)
    h1 = text(m.h1)
    desc = s.select_one('meta[name=description]')
    desc = ' '.join(desc.get('content', '').split()) if desc else ''
    kind = kind_for(route, m, source, listed_articles)
    meta = text(m.select_one('.concept-article__meta'))
    hero = m.select_one('.concept-page-hero')
    lead = next((text(p) for p in reversed(hero.select('p')) if 'concept-kicker' not in p.get('class', [])), '') if hero else ''
    if hero:
        hero.decompose()
    for tag in m.select('.concept-breadcrumbs, .concept-section--royal, .g-pagination'):
        tag.decompose()
    for section in m.select('.concept-map-section'):
        if route == '/contacts/':
            map_frame = section.iframe
            if map_frame and (map_frame.get('src') or '').startswith('https://yandex.ru/map-widget/'):
                a = s.new_tag('a', href=map_frame['src']); a.string = 'Открыть карту проезда'
                map_frame.replace_with(a)
        else:
            section.decompose()
    body = sanitize(m, source, lookup, route, broken)
    for section in list(body.find_all('section', recursive=False)):
        if not section.attrs:
            section.unwrap()
    if meta:
        p = s.new_tag('p', attrs={'class': 'article-meta'}); p.string = meta; body.insert(0, p)
    if lead and lead.casefold() != h1.casefold() and not text(body).startswith(lead) and not any(text(p) == lead for p in body.select('p')) and lead != 'Новости':
        p = s.new_tag('p', attrs={'class': 'page-lead'}); p.string = lead; body.insert(int(bool(meta)), p)
    if route in PAGINATION:
        nav = s.new_tag('nav', attrs={'class': 'pagination', 'aria-label': 'Страницы новостей'})
        for i, target in enumerate(PAGINATION, 1):
            el = s.new_tag('span', attrs={'aria-current': 'page'}) if route == target else s.new_tag('a', href=BASE+target)
            el.string = str(i); nav.append(el); nav.append(' ')
        body.append(nav)
    if not desc:
        desc = lead or next((text(p) for p in body.select('p') if text(p)), h1)
        if len(desc) > 180:
            desc = desc[:177].rsplit(' ', 1)[0] + '…'
    if not text(body):
        return None
    fragment = re.sub(r'\n{3,}', '\n\n', body.decode_contents()).strip()
    return dict(route=route, source=source, title=title, description=desc, h1=h1, kind=kind, html=fragment)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sitemap', type=Path, required=True)
    p.add_argument('--seeds', type=Path, help='optional route-inventory.json or newline-separated public URLs or paths')
    p.add_argument('--cache', type=Path, required=True, help='raw HTML cache (outside repository)')
    p.add_argument('--offline', action='store_true', help='do not make any requests; use cached observations')
    args = p.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    urls = {x.text.strip() for x in ET.parse(args.sitemap).findall('.//{*}loc')}
    sitemap = {urlsplit(u).path for u in urls if local_url(u)}
    paths = set(sitemap) | set(PAGINATION) | {'/index.html', '/novosti', '/novosti.html'}
    if args.seeds:
        raw_seeds = args.seeds.read_text()
        seeds = [row['path'] for row in json.loads(raw_seeds)] if args.seeds.suffix == '.json' else raw_seeds.splitlines()
        paths.update(urlsplit(urljoin(ORIGIN, x.strip())).path for x in seeds if x.strip() and local_url(urljoin(ORIGIN, x.strip())))
    paths = {path for path in paths if PATH.fullmatch(path)}
    records, found = {}, {}
    for _ in range(8):
        batch = sorted(paths - records.keys())
        if not batch:
            break
        if args.offline:
            def cached(path):
                f = args.cache / (hashlib.sha256(path.encode()).hexdigest() + '.json')
                return json.loads(f.read_text()) if f.exists() else dict(path=path, status=0)
            results = map(cached, batch)
        else:
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(lambda path: fetch(path, args.cache), batch))
        for r in results:
            path = r['path']
            records[path] = r
            s = doc(r, args.cache)
            if not s or not s.main or not s.main.h1 or not local_url(r['final']):
                continue
            c = canonical(s, r['final'])
            found[path] = c
            paths.add(urlsplit(c).path)
            paths.update(candidates(s, r['final']))
    groups = {}
    for path, c in found.items():
        groups.setdefault(c, []).append(path)
    pages, lookup, broken = [], {}, set()
    for c, variants in groups.items():
        route = normalized(urlsplit(c).path)
        for path in variants + [urlsplit(c).path, route]:
            lookup[path] = route
    listed_articles = set()
    for route in PAGINATION:
        listing_path = urlsplit(ORIGIN + route.rstrip('/')).path
        record = records.get(listing_path if listing_path in found else route)
        s = doc(record, args.cache) if record else None
        if s:
            for a in s.select('main a.g-article__name[href], main a.concept-news-card[href]'):
                url = urljoin(record['final'], a['href'])
                if local_url(url) and urlsplit(url).path in lookup:
                    listed_articles.add(lookup[urlsplit(url).path])
    for c, variants in sorted(groups.items()):
        cpath = urlsplit(c).path
        route = normalized(cpath)
        if route == '/':
            continue
        choice = min(variants, key=lambda k: (k != cpath, records[k]['final'] != c, k not in sitemap, len(k), k))
        s = doc(records[choice], args.cache)
        page = extract(s, records[choice]['final'], route, lookup, broken, listed_articles)
        if page:
            page['source'] = c
            pages.append(page)
    routes = {'/'} | {p['route'] for p in pages}
    if len(routes) != len(pages) + 1:
        raise SystemExit('Canonical-to-preview collision: inspect canonical groups before importing')
    inventory = []
    for path, r in sorted(records.items()):
        row = {'path': path, 'sitemap': path in sitemap, 'status': r['status']}
        c = found.get(path)
        if c:
            target = lookup[path]
            row.update(final=r['final'], canonical=c, route=target)
            if r['final'] != ORIGIN + path:
                row['type'] = 'http-redirect'
                if r.get('redirects'):
                    row['redirects'] = r['redirects']
            elif c != r['final']:
                row['type'] = 'canonical-alias'
            else:
                row['type'] = 'canonical'
            if target not in routes:
                row['type'] = 'extract-failed'
        else:
            row['type'] = 'unverified' if not r['status'] else 'not-a-content-page'
        inventory.append(row)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/'pages.json').write_text(json.dumps(sorted(pages, key=lambda x: x['route']), ensure_ascii=False, indent=2)+'\n')
    (OUT/'route-inventory.json').write_text(json.dumps(inventory, ensure_ascii=False, indent=2)+'\n')
    print('Pages:', len(pages), dict(Counter(p['kind'] for p in pages)))
    print('Routes:', len(inventory), dict(Counter(r['type'] for r in inventory)))
    print('Sitemap misses:', [r['path'] for r in inventory if r['sitemap'] and r.get('route') not in routes])
    print('Removed missing same-origin links:', sorted(broken))


if __name__ == '__main__':
    main()
