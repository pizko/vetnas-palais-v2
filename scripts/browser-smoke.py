import os
from playwright.sync_api import sync_playwright, expect
import sys
from urllib.parse import urlsplit
base=sys.argv[1].rstrip('/')
paths=['/','/uslugi-i-tseny/','/hirurgiya/','/o-kompanii/','/contacts/','/vakansii/','/novosti/','/1/','/novosti/eroziya-rogovicy/','/politika-konfidencialnosti/','/404.html']
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox','--disable-gpu'])
 q=b.new_page(viewport={'width':390,'height':844},reduced_motion='reduce');errors=[];posts=[];failed=[]
 q.on('pageerror',lambda e: errors.append(str(e)))
 q.on('request',lambda r: posts.append(r.url) if r.method!='GET' else None)
 q.on('requestfailed',lambda r: failed.append(r.url) if r.url.startswith(base) else None)
 for path in paths:
  res=q.goto(base+path,wait_until='load'); assert res.ok, (path,res.status);expect(q.locator('h1')).to_have_count(1)
  assert q.locator('meta[name=robots]').get_attribute('content').startswith('noindex')
 q.goto(base+paths[8]);expect(q.locator('h1')).to_have_count(1);assert q.reload().ok
 q.route('https://yandex.ru/map-widget/**',lambda r:r.fulfill(body='Map test frame',content_type='text/plain'))
 q.route('https://yandex.ru/sprav/widget/**',lambda r:r.fulfill(body='Rating test frame',content_type='text/plain'))
 q.goto(base+'/');q.evaluate('document.fonts.ready')
 for width in [320,390,768,1024,1440]:
  q.set_viewport_size({'width':width,'height':900}); assert q.evaluate('document.documentElement.scrollWidth')==width,width
 q.set_viewport_size({'width':390,'height':844})
 menu=q.locator('[data-menu]'); menu.click();expect(q.locator('#navigation')).to_be_visible();expect(q.locator('#navigation [data-close]')).to_be_focused();q.keyboard.press('Escape');expect(menu).to_be_focused()
 book=q.locator('.hero [data-book]');book.click(); modal=q.locator('#appointment');expect(modal).to_be_visible();expect(modal.locator('[data-close]')).to_be_focused();q.keyboard.press('Escape');expect(book).to_be_focused()
 form=q.locator('#feedback form');submit=form.locator('button[type=submit]');submit.click();expect(form.locator('[data-field="name"]')).to_be_focused();expect(form.locator('[data-field="phone"]')).to_have_attribute('aria-invalid','true');expect(form.locator('[data-field="consent"]')).to_have_attribute('aria-invalid','true');form.locator('[data-field="name"]').fill('Тест');form.locator('[data-field="phone"]').fill('+7 000 000 00 00');form.locator('[data-field="consent"]').check();form.locator('[data-field="fail"]').check();submit.click();expect(form.locator('[data-status]')).to_have_attribute('data-state','error');form.locator('[data-field="fail"]').uncheck();submit.click();expect(form.locator('[data-status]')).to_have_attribute('data-state','success');expect(form.locator('[data-field="name"]')).to_have_value('')
 photo=q.locator('[data-photo]').first;photo.click();expect(q.locator('#lightbox')).to_be_visible();expect(q.locator('#lightbox [data-close]')).to_be_focused();q.keyboard.press('Escape');expect(photo).to_be_focused()
 q.locator('[data-review="1"]').click();expect(q.locator('[data-count]')).to_have_text('2 / 5');q.locator('[data-review="-1"]').click();expect(q.locator('[data-count]')).to_have_text('1 / 5')
 assert q.locator('.hero a[href^="tel:"]').get_attribute('href')=='tel:+74951444803';assert '96498726743' in q.locator('[data-route]').get_attribute('href')
 expect(q.locator('.home-map iframe')).to_be_visible()
 expect(q.frame_locator('.home-map iframe').locator('body')).to_contain_text('Map test frame')
 expect(q.locator('[data-map]')).to_have_count(0)
 expect(q.locator('[data-photo]')).to_have_count(5)
 q.goto(base+'/contacts/');q.locator('[data-map]').click();expect(q.locator('.map iframe')).to_be_visible();expect(q.locator('.map a')).to_be_focused()
 assert not (posts or errors or failed),(posts,errors,failed)
 print(f'{len(paths)} page templates; deep reload; 5 widths; demo required/error/success; menu/form/gallery Escape + focus; review arrows; tel and map controls; zero outbound submissions or local JS/resource failures')
