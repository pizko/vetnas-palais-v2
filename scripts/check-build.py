#!/usr/bin/env python3
"""Validate every generated HTML file and all local link/resource targets."""
import argparse
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit, urljoin

class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.refs, self.ids, self.robots, self.h1 = [], [], '', 0
        self.feed(source)
    def handle_starttag(self, tag, attributes):
        a=dict(attributes)
        if 'id' in a: self.ids.append(a['id'])
        if tag=='h1': self.h1+=1
        if tag=='meta' and a.get('name')=='robots': self.robots=a.get('content','')
        if tag in ('a','link','img','script','source') and a.get('rel')!='canonical':
            self.refs += [a[k] for k in ('href','src') if k in a]
            if a.get('srcset'): self.refs += [x.split()[0] for x in a['srcset'].split(',')]

def main():
    p=argparse.ArgumentParser();p.add_argument('--base',default='/vetnas-palais-v2');p.add_argument('--dir',type=Path,default=Path('dist'));a=p.parse_args()
    pages={f:Page(f.read_text()) for f in a.dir.rglob('*.html')}; assert pages
    errors=[]; refs=0
    for path,page in pages.items():
        rel=path.relative_to(a.dir).as_posix(); url=a.base+'/'+(rel.removesuffix('index.html') if rel.endswith('index.html') else rel)
        if page.h1!=1 or 'noindex' not in page.robots: errors.append((rel,'Expected one H1 and noindex'))
        if len(page.ids)!=len(set(page.ids)): errors.append((rel,'Duplicate IDs: '+str([i for i,n in Counter(page.ids).items() if n>1])))
        for ref in page.refs:
            u=urlsplit(urljoin(url,ref))
            if u.netloc or u.scheme: continue
            refs+=1
            if not u.path.startswith(a.base+'/'):
                errors.append((rel,'Out-of-prefix: '+ref)); continue
            target=a.dir/unquote(u.path[len(a.base)+1:]); target=target/'index.html' if target.is_dir() else target
            if not target.is_file(): errors.append((rel,'Missing: '+ref))
            elif u.fragment and target in pages and unquote(u.fragment) not in pages[target].ids: errors.append((rel,'Missing anchor: '+ref))
    for e in errors[:35]: print(*e,sep=': ')
    print(f'{len(pages)} HTML files, {refs} local references, {len(errors)} errors')
    if errors: raise SystemExit(1)

if __name__=='__main__': main()
