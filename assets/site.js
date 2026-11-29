'use strict';
function dialogOn(trigger, dialog, prepare=()=>{}) {
  if (!dialog?.showModal) return;
  let opener;
  trigger.forEach(node=> node.addEventListener('click', e=>{
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault(); opener=node; prepare(node); dialog.showModal(); dialog.querySelector('[data-close]').focus();
  }));
  dialog.querySelector('[data-close]').addEventListener('click',()=>dialog.close());
  dialog.addEventListener('close',()=>opener?.focus());
}
const menu=document.querySelector('[data-menu]');
if (menu && document.querySelector('#navigation')?.showModal) {menu.hidden=false;dialogOn([menu],document.querySelector('#navigation'));}
dialogOn(document.querySelectorAll('[data-book]'),document.querySelector('#appointment'));
const imageDialog=document.querySelector('#lightbox');
dialogOn(document.querySelectorAll('[data-photo]'),imageDialog, node=>{
  const img=imageDialog.querySelector('img'); img.src=node.href; img.alt=node.querySelector('img').alt;
  imageDialog.querySelector('h2').textContent=img.alt;
});
for(const form of document.querySelectorAll('[data-demo-form]')) {
  const field=Object.fromEntries(Array.from(form.querySelectorAll('[data-field]'),el=>[el.dataset.field,el]));
  const status=form.querySelector('[data-status]');
  const say=(text,state)=>{status.dataset.state=state;status.textContent=text;};
  form.addEventListener('submit',e=>{
    e.preventDefault();
    const errors={name:field.name.value.trim().length>=2?'':'Введите имя.',phone:/^[+\d ()-]+$/.test(field.phone.value.trim()) && field.phone.value.replace(/\D/g,'').length>=10 && field.phone.value.replace(/\D/g,'').length<=15?'':'Введите телефон: от 10 до 15 цифр.',consent:field.consent.checked?'':'Для тестовой отправки отметьте согласие.'};
    let first;
    for(const [name,error] of Object.entries(errors)) {
      const el=field[name]; document.getElementById(el.getAttribute('aria-describedby')).textContent=error;
      if(error) {el.setAttribute('aria-invalid','true');first??=el;} else el.removeAttribute('aria-invalid');
    }
    if(first){say('Проверьте отмеченные поля.','error');first.focus();return;}
    if(field.fail.checked){say('Тестовая ошибка: заявка не отправлена. Снимите отметку имитации и повторите.','error');return;}
    form.reset();say('Тест пройден. Реальная заявка не создана, данные никуда не отправлены.','success');
  });
  form.querySelector('button[type=submit]').disabled=false;
}
const track=document.querySelector('.review-track');
if(track){
  const controls=document.querySelector('.review-controls'), count=controls.querySelector('[data-count]'), size=track.children.length;
  function index(){return Math.min(size-1,Math.round(track.scrollLeft/track.clientWidth)||0);}
  function sync(){count.textContent=`${index()+1} / ${size}`;}
  track.addEventListener('scroll',sync,{passive:true});
  controls.querySelectorAll('button').forEach(el=>el.addEventListener('click',()=>{
    track.scrollTo({left:((index()+Number(el.dataset.review)+size)%size)*track.clientWidth,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
  }));
  sync();controls.hidden=false;
}
for(const button of document.querySelectorAll('[data-map]')) button.addEventListener('click',()=>{
  const map=document.createElement('iframe');map.title='Ветеринар на связи на Яндекс Картах';map.referrerPolicy='no-referrer';map.src=button.dataset.map;
  const panel=button.closest('.map');panel.prepend(map);const fallback=document.createElement('a');fallback.href='https://yandex.ru/maps/org/veterinar_na_svyazi/96498726743/';fallback.textContent='Открыть на Яндекс Картах ↗';panel.append(fallback);button.parentElement.remove();fallback.focus();
});
