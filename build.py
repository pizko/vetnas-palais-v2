#!/usr/bin/env python3
"""Build a static, non-indexed preview from an audited content snapshot."""
import argparse
from html import escape
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
NAV = [('Главная','/'),('О компании','/o-kompanii/'),('Услуги и цены','/uslugi-i-tseny/'),('Вакансии','/vakansii/'),('Новости','/novosti/'),('Контакты','/contacts/')]
LABELS = {'service':'Услуги','article':'Новости и статьи','services':'Услуги и цены','catalog':'Услуги и цены','news-index':'Новости и статьи','about':'О компании','jobs':'Клиника','careers':'Клиника','vacancies':'Клиника','contacts':'Клиника','legal':'Документы'}

def read(path):
    return (ROOT/path).read_text(encoding='utf-8')

def fill(template, **slots):
    return re.sub(r'\{\{([A-Z]+)\}\}', lambda m: str(slots.get(m[1], m[0])), template)

def form(ident):
    return fill(read('templates/form.html'), FORMID=ident)

def route_path(route):
    if not re.fullmatch(r'/(?:[a-zA-Z0-9_%.-]+/)*',route) or any(p in ('.','..') for p in route.split('/')):
        raise ValueError(f'Invalid output route: {route}')
    return Path(route.lstrip('/'))/'index.html'

def home_html(data):
    def photo(record, attrs='loading="lazy"'):
        name, w, h, alt = record
        return f'<img src="{{{{BASE}}}}/assets/{escape(name)}" width="{w}" height="{h}" alt="{escape(alt)}" {attrs}>'

    hero_title, hero_lead, hero_photo = data['hero']
    about_photo, about_paragraphs, about_points = data['about']
    about_copy = ''.join(f'<p>{escape(text)}</p>' for text in about_paragraphs)
    about_copy += '<ul>' + ''.join(f'<li>{escape(text)}</li>' for text in about_points) + '</ul>'
    icon_attrs = 'loading="lazy" aria-hidden="true"'
    return fill(read('templates/home.html'),
      HEROTITLE=escape(hero_title), HEROLEAD=escape(hero_lead), HEROPHOTO=photo(hero_photo, 'class="hero-image" fetchpriority="high"'),
      ABOUTPHOTO=photo(about_photo), ABOUTCOPY=about_copy, SERVICEINTRO=escape(data['serviceintro']),
      CARE=''.join(f'<article class="care-card"><h3>{escape(name)}</h3><p>{escape(text)}</p></article>' for name,text in data['care']),
      SERVICES=''.join(f'<a class="service" href="{{{{BASE}}}}{escape(path.rstrip("/"))}/"><span>{photo(icon, icon_attrs)}<b aria-hidden="true">↗</b></span><h3>{escape(name)}</h3><p>{escape(text)}</p></a>' for name,path,text,icon in data['services']),
      DIRECTIONS=''.join(f'<a href="{{{{BASE}}}}{path.rstrip("/")}/">{escape(name)} ↗</a>' for name,path in data['directions']),
      GALLERY=''.join(f'<a href="{{{{BASE}}}}/assets/{escape(record[0])}" data-photo>{photo(record)}<span aria-hidden="true">+</span></a>' for record in data['gallery']),
      REVIEWS=''.join(f'<article class="review"><p>{escape(text)}</p><strong>{escape(name)}</strong></article>' for text,name in data['reviews']),
      MAP=escape(data['map']), BADGE=escape(data['badge']), FINAL=escape(data['final']), FORM=form('inline'))

def inner_html(p):
    route,kind=p['route'],p['kind']
    banner=f'<div class="section-tag"><a href="{{{{BASE}}}}/">Главная</a><span></span>{escape(LABELS.get(kind,"Клиника"))}</div>'
    book='<a class="button" data-book href="{{BASE}}/#feedback">Оставить заявку ↗</a> <a class="button outline" href="tel:+74951444803">Позвонить</a>'
    action=book if kind in ('service','contacts','catalog','services') or route=='/contacts/' else ''
    body=re.sub(r'<table\b.*?</table>',lambda m: '<div class="table-scroll" role="region" tabindex="0" aria-label="Таблица">'+m[0]+'</div>',p['html'],flags=re.S)
    if route=='/contacts/':
        contact=read('templates/contact-details.html').replace('id="contacts"', 'id="contact-details"', 1)
        body=fill(contact,FORM=form('contacts'))+'<div class="wrap content">'+body+'</div>'
    else:
        body=f'<div class="wrap content {escape(kind)}">{body}</div>'
    return f'<header class="inner-head"><div class="wrap">{banner}<h1>{escape(p["h1"])}</h1>{action}</div></header>{body}'

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--base', default='/vetnas-palais-v2')
    parser.add_argument('--revision', default=None)
    parser.add_argument('--out', type=Path, default=ROOT/'dist')
    args=parser.parse_args()
    base=args.base.rstrip('/')
    if base and not re.fullmatch(r'/[\w-]+(?:/[\w-]+)*',base):
        parser.error('base must be empty or an absolute URL path')
    try:
        revision=args.revision or subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,stderr=subprocess.DEVNULL).strip()
    except subprocess.CalledProcessError:
        revision='working-tree'
    out=args.out.resolve()
    if out.exists():
        if not (out/'.preview-build').is_file():
            parser.error('refusing to replace an unowned output directory')
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out/'.preview-build').touch()
    shutil.copytree(ROOT/'assets',out/'assets')
    (out/'.nojekyll').touch()
    (out/'robots.txt').write_text('User-agent: *\nDisallow:\n',encoding='utf-8')
    layout=read('templates/layout.html')
    def render(body,title,desc='',canonical='',route='/',gallery=False):
        nav='<nav class="nav" aria-label="Навигация по сайту">'+''.join(f'<a href="{{{{BASE}}}}{href}"'+(' aria-current="page"' if href==route else '')+f'>{label}</a>' for label,href in NAV)+'</nav>'
        box='<dialog class="dialog gallery-dialog" id="lightbox" aria-labelledby="photo-title"><div class="dialog-top"><h2 id="photo-title">Фото клиники</h2><button type="button" class="dialog-close" data-close aria-label="Закрыть фото">×</button></div><img alt=""></dialog>' if gallery else ''
        rendered=fill(layout,TITLE=escape(title),DESCRIPTION=escape(desc),REVISION=escape(revision),CANONICAL=f'<link rel="canonical" href="{escape(canonical)}">' if canonical else '',NAV=nav,BODY=body,MODALFORM=form('modal'),LIGHTBOX=box,
            HOMEASSETS='<link rel="stylesheet" href="{{BASE}}/assets/home.css"><script defer src="{{BASE}}/assets/home.js"></script>' if route=='/' else '',
            HOMECLASS=' class="pastel-home"' if route=='/' else '')
        return fill(rendered,BASE=base)
    def emit(path,html):
        dest=out/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(html+'\n',encoding='utf-8')
    data=json.loads(read('content/home.json'))
    emit(Path('index.html'),render(home_html(data),data['title'],data['description'],data['canonical'],gallery=True))
    routes={'/'}
    for page in json.loads(read('content/pages.json')):
        route=page['route']
        if route in routes:
            raise ValueError(f'Duplicate route {route}')
        routes.add(route)
        emit(route_path(route),render(inner_html(page),page['title'],page['description'],page.get('canonical') or page['source'],route))
    notfound='<header class="inner-head"><div class="wrap"><div class="section-tag">404</div><h1>Страница не найдена</h1><div class="actions"><a class="button" href="{{BASE}}/">На главную</a> <a class="button outline" href="{{BASE}}/uslugi-i-tseny/">Услуги и цены</a> <a class="button outline" href="{{BASE}}/contacts/">Контакты</a></div></div></header>'
    emit(Path('404.html'),render(notfound,'Страница не найдена — Ветеринар на связи',route='/404.html'))
    print(f'{len(routes)} content routes + 404; base={base!r}; revision={revision}')

if __name__=='__main__':
    main()
