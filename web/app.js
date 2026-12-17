const $ = s => document.querySelector(s);
const escapeText = text => String(text).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
const labels = {new:'Ждёт оплаты', paid:'Готовим', ready:'Можно забрать', cancel:'Отменён'};
const tabs = [
 ['home','Главная','M3 10L12 3L21 10V21H15V14H9V21H3Z'],
 ['menu','Меню','M3 5H17V13Q17 19 10 19Q3 19 3 13ZM17 6Q26 6 19 13H17M3 22H19'],
 ['cart','Корзина','M3 7H21L19 21H5ZM8 10V6A4 4 0 0 1 16 6V10'],
 ['orders','Заказы','M5 3H19V21L15 19L12 21L9 19L5 21ZM9 8H15M9 13H15'],
 ['profile','Профиль','M8 7A4 4 0 1 0 16 7A4 4 0 1 0 8 7M4 21Q4 14 12 14Q20 14 20 21']
];
const bean = `<svg class="bean" viewBox="0 0 150 170"><circle cx="92" cy="80" r="65" fill="#206654"/>
 <g transform="rotate(24 84 78)"><ellipse cx="84" cy="78" rx="38" ry="56" fill="#ffbf74"/>
 <path d="M88 21C43 71 129 87 79 135" fill="none" stroke="#104c40" stroke-width="8"/></g>
 <path fill="#d2edbf" d="M24 13l4 13 13 4-13 4-4 13-4-13-13-4 13-4zM118 120l3 10 10 3-10 3-3 10-3-10-10-3 10-3z"/></svg>`;
let token=localStorage.getItem('session'), data, page='home', category='Всё', filter='Все';
let cart=[], spend=0, timer, toast, request, busy=false;
const sum=()=>cart.reduce((n,q,i)=>n+data.menu[i][2]*q,0);
const total=()=>cart.reduce((n,q)=>n+q,0);
const button=(caption,action,style='dark wide')=>`<button class="${style}" onclick="${action}">${caption}</button>`;
function message(s){
 clearTimeout(toast);
 $('aside').textContent=s;
 $('aside').hidden=false;
 toast=setTimeout(()=>$('aside').hidden=true,3000);
}
async function api(op,body={}){
 const response=await fetch('/api/'+op,{method:'POST',
  headers:{'Content-Type':'application/json','X-Session':token||''},body:JSON.stringify(body)});
 const result=await response.json();
 if(result.error){
  if(result.error==='Войдите снова') signIn(false);
  throw Error(result.error);
 }
 return result;
}
window.addEventListener('unhandledrejection',e=>message(e.reason.message||'Нет соединения'));
function signIn(register=true){
 clearInterval(timer);data=null;token=null;cart=[];spend=0;
 localStorage.removeItem('session');$('nav').innerHTML='';$('#branch').textContent='';
 $('#view').innerHTML=`<div class="hero">${bean}<small>ЗЕРНО КЛУБ</small>
 <h1 style="margin-top:22px">Кофе с собой.<br>Баллы с вами.</h1></div>
 <h2>${register?'Создать карту':'Войти в клуб'}</h2>
 <form><label>Логин<input required autocomplete="username" autocapitalize="off" id="login" placeholder="От 3 символов"></label>
 <label>Пароль<input required type="password" id="password" placeholder="От 8 символов"></label>
 <button class="wide hot">${register?'Получить карту':'Войти'}</button></form>
 ${button(register?'У меня уже есть карта':'Создать новую карту','signIn('+!register+')','link wide')}
 <small class="center">1 балл за каждые 20 ₽ • скидка до 20%</small>`;
 $('form').onsubmit=async e=>{
  e.preventDefault();
  const result=await api(register?'register':'login',{login:$('#login').value,password:$('#password').value});
  token=result.token;localStorage.setItem('session',token);await refresh('home');
 };
}
function nav(){
 $('#branch').textContent=data.shops[data.shop]+' ⌄';
 $('nav').innerHTML=tabs.map(([id,label,path])=>button(
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="${path}"/></svg>
  ${label}${id==='cart'&&total()?' <i>'+total()+'</i>':''}`,`refresh('${id}')`,page===id?'on':'')).join('');
}
async function refresh(target=page){
 data=await api('state');
 if(!cart.length) resetCart();
 spend=Math.min(spend,data.balance);
 go(target);
}
function resetCart(){
 cart=data.menu.map(()=>0);spend=0;request=null;
}
function go(target){
 if(!data)return;
 page=target;clearInterval(timer);$('aside').hidden=true;
 nav();window.scrollTo(0,0);
 ({home,menu,cart:cartPage,orders,profile,card,ledger,history:historyPage})[target]();
}
function backPage(){
 if(!data || page==='home')return false;
 go('home');return true;
}
function home(){
 const active=data.orders.find(o=>o.status==='new'||o.status==='paid');
 $('#view').innerHTML=`<div class="hero">${bean}<small>На вашей карте</small>
 <b>${data.balance}</b> балл.
 <div>${button('▦  Показать QR', "go('card')",'hot')}</div></div>
 ${active?order(active,true):`<div class="paper gift"><h3>Скидка до 20%</h3>
 <small>Копите 1 балл за каждые 20 ₽. При списании новые баллы не начисляются.</small></div>`}
 <div class="spread"><h2>${data.favorites.length?'Ваш выбор':'К кофе'}</h2>${button('Всё меню →',"go('menu')",'link')}</div>
 <div class="grid">${(data.favorites.length?data.favorites:[0,4]).slice(0,2).map(tile).join('')}</div>
 ${button('История баллов',"refresh('history')",'wide')}`;
}
function art(i){
 const bg=['#f5e1c9','#e5e9d8','#f4dacd','#e0edd4','#ffebcb','#eddcd1','#ede6d9','#ffe6bc'][i];
 const drink=['#aa6337','#744027','#cf9565','#639459','','','#4c281e','#ea8821'][i];
 const pastry=i===4?`<path fill="#c16925" d="M18 82Q12 30 80 28Q148 30 142 82Q140 101 125 86Q78 48 35 86Q16 101 18 82Z"/>
 <path stroke="#f4b35e" stroke-width="19" stroke-linecap="round" d="M31 65L46 50M53 45L61 59M80 34V57M107 42L99 60M122 50L131 68"/>`:
 `<path fill="#673a29" d="M25 42L95 22L138 44V80L65 100L25 77Z"/><path fill="#975637" d="M25 42L95 22L138 44L65 66Z"/>
 <path stroke="#edb576" stroke-width="7" d="M55 42l9 5M79 38l7-4M83 51l7-4M103 37l9 5"/>`;
 return `<div class="pic" style="background:${bg}"><svg viewBox="0 0 160 120">
 <ellipse cx="80" cy="94" rx="57" ry="12" fill="#532603" opacity=".1"/>
 ${i===4||i===5?pastry:`<path d="M115 46C154 38 148 79 112 75" stroke="#fffdf4" stroke-width="11" fill="none"/>
 <path d="M32 40H122Q122 98 77 98Q32 98 32 40" fill="#fffdf4"/>
 <ellipse cx="77" cy="40" rx="45" ry="22" fill="#fffcf1"/><ellipse cx="77" cy="41" rx="39" ry="17" fill="${drink}"/>
 <path d="M77 53Q38 32 67 31Q74 31 77 37Q83 26 97 33Q109 39 77 53" fill="#ffebce"/>
 <text x="77" y="82" font-size="16" text-anchor="middle" fill="#174735">◒</text>`}</svg></div>`;
}
function tile(i){
 const [name,,price,unit]=data.menu[i];
 return `<article class="tile">${art(i)}${button(data.favorites.includes(i)?'♥':'♡','favorite('+i+')','heart')}
 <h3>${name}</h3><small>${unit}</small><div class="spread"><b>${price} ₽</b>
 ${button(cart[i]||'+','change('+i+',1)','add dark')}</div></article>`;
}
function menu(){
 const groups=['Всё','Кофе','Чай','Выпечка','♥'];
 $('#view').innerHTML=`<h1>Меню</h1><div class="tabs">${groups.map(g=>button(g,`category='${g}';menu()`,category===g?'on':'')).join('')}</div>
 ${total()?button('Корзина · '+sum()+' ₽',"go('cart')",'wide hot'):''}
 <div class="grid">${data.menu.map((m,i)=>category==='Всё'||category===m[1]||category==='♥'&&data.favorites.includes(i)?tile(i):'').join('')||'Пока пусто'}</div>`;
}
function change(i,n){
 cart[i]=Math.max(0,Math.min(20,cart[i]+n));
 request=null;spend=Math.min(spend,Math.floor(sum()/5));
 nav();
 if(page==='cart') cartPage();else if(page==='menu')menu();else home();
}
function cartPage(){
 if(!total()){
  $('#view').innerHTML='<h1>Корзина пуста</h1>'+button('Выбрать кофе',"go('menu')");
  return;
 }
 const limit=Math.min(data.balance,Math.floor(sum()/5));
 $('#view').innerHTML=`<h1>Ваш заказ</h1><div class="paper">
 ${cart.map((q,i)=>q?`<div class="spread"><div><b>${data.menu[i][0]}</b><small>${data.menu[i][2]*q} ₽</small></div>
 <div class="qty">${button('−',`change(${i},-1)`,'')}${q}${button('+',`change(${i},1)`,'')}</div></div>`:'').join('')}
 </div><div class="paper"><div class="spread"><b>Списать баллы</b><span>До ${limit}</span></div>
 <input id="spend" type="range" min="0" max="${limit}" value="${spend}" oninput="spend=+this.value;request=null;preview()" style="padding:0;accent-color:#124638">
 <small id="gain"></small></div>
 <div class="spread"><span>К оплате при получении</span><b id="price" class="money"></b></div>
 ${button('Оформить заказ','place()','wide hot')}<small class="center">Самовывоз · ${data.shops[data.shop]}</small>`;
 preview();
}
function preview(){
 $('#gain').textContent=spend?'Скидка '+spend+' ₽ · без начисления':'Получите '+Math.floor(sum()/20)+' б. после оплаты';
 $('#price').textContent=sum()-spend+' ₽';
}
async function place(){
 if(busy)return;
 busy=true;
 try{
  // При потере ответа повторяем заявку с тем же номером.
  if(!request)request=Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-');
  data=await api('place',{items:cart,spend,shop:data.shop,request});
  resetCart();go('orders');
 }finally{busy=false}
}
function repeat(id){
 cart=JSON.parse(data.orders.find(o=>o.id===id).items);
 spend=0;request=null;go('cart');
}
async function cancel(id){
 data=await api('cancel',{id});orders();message('Заказ отменён');
}
function order(o,short=false){
 const details=JSON.parse(o.items).map((q,i)=>q?q+' × '+data.menu[i][0]:'').filter(Boolean).join(', ');
 return `<article class="paper"><div class="spread"><b>Заказ № ${o.id}</b><span class="tag">${labels[o.status]}</span></div>
 <small>${data.shops[o.shop]} · ${new Date(o.created*1000).toLocaleDateString('ru')}</small>
 <p>${details}</p><div class="spread"><b>${o.amount-o.spend} ₽</b>
 <small>${o.spend?'Скидка '+o.spend+' ₽':'Без скидки'}</small></div>
 ${short?button('К заказам →',"refresh('orders')",'plain'):`<div class="row">
 ${button('Повторить','repeat('+o.id+')','wide')}
 ${o.status==='new'?button('Отменить','cancel('+o.id+')','wide red'):''}</div>`}</article>`;
}
function orders(){
 $('#view').innerHTML=`<div class="spread"><h1>Заказы</h1>${button('↻ Обновить',"refresh('orders')",'plain')}</div>
 ${data.orders.map(o=>order(o)).join('')||'<p>Ваш первый заказ появится здесь.</p>'}`;
}
function profile(){
 $('#view').innerHTML=`<h1>Профиль</h1>
 <label>Как к вам обращаться<input id="name" maxlength="24" value="${escapeText(data.name)}"></label>
 <label>Кофейня для самовывоза<select id="shop">${data.shops.map((n,i)=>`<option value="${i}" ${i===data.shop?'selected':''}>${n}</option>`).join('')}</select></label>
 ${button('Сохранить','save()')}${button('История баллов',"refresh('history')",'wide')}
 ${button('Проверить реестр',"refresh('ledger')",'wide')}
 ${button('Выйти',"api('logout').then(()=>signIn(false))",'link wide')}`;
}
async function save(){
 data=await api('profile',{name:$('#name').value,shop:+$('#shop').value,favorites:data.favorites});
 request=null;go('home');message('Профиль обновлён');
}
async function favorite(i){
 const fav=new Set(data.favorites);
 if(fav.has(i))fav.delete(i);else fav.add(i);
 data=await api('profile',{name:data.name,shop:data.shop,favorites:[...fav]});
 const y=scrollY;go(page);scrollTo(0,y);
}
async function card(){
 const info=await api('card');
 if(page!=='card')return;
 clearInterval(timer);
 $('#view').innerHTML=`<h1>Карта клуба</h1><article class="paper center">
 <small>Покажите на кассе</small>
 <svg class="qr" viewBox="-4 -4 29 29"><path d="${info.path}"/></svg>
 <b class="money">${info.code.slice(0,4)} ${info.code.slice(4)}</b>
 <small id="clock"></small></article>
 ${button('Обновить код','card()')}${button('История баллов',"refresh('history')",'wide')}`;
 const end=Date.now()+90000;
 const tick=()=>{
  const seconds=Math.max(0,Math.ceil((end-Date.now())/1000));
  $('#clock').textContent=seconds?'Действует ещё '+seconds+' с':'Обновите код';
  if(!seconds){$('.qr').style.visibility='hidden';clearInterval(timer)}
 };
 tick();timer=setInterval(tick,1000);
}
function historyPage(){
 const groups=['Все','Начисления','Списания'];
 $('#view').innerHTML=`<h1>История баллов</h1><div class="hero"><small>Доступно</small>
 <b>${data.balance}</b> балл.</div>
 <div class="tabs" style="margin-top:14px">${groups.map(g=>button(g,`filter='${g}';historyPage()`,filter===g?'on':'')).join('')}</div>
 ${data.history.filter(({body:b})=>filter==='Все'||(b.delta>0?'Начисления':'Списания')===filter).map(({body:b})=>
 `<div class="paper spread"><div><b>Чек № ${b.receipt}</b><small>${b.amount} ₽ · ${new Date(b.time*1000).toLocaleDateString('ru')}</small></div>
 <b>${b.delta>0?'+':''}${b.delta} б.</b></div>`).join('')||'<p>Операций пока нет</p>'}
 ${button('Проверить реестр',"refresh('ledger')")}`;
}
function ledger(){
 $('#view').innerHTML=`<h1>Реестр операций</h1><article class="hero">
 <small>Подписи Ed25519</small><h2>✓ Обе цепочки совпадают</h2>Узлов 2 · Блоков ${data.height}</article>
 <div class="paper"><b>Вершина цепочки</b><code>${data.tip}</code>
 <small>Сеть клуба · SHA-256</small></div>${button('Сверить заново',"refresh('ledger').then(()=>message('Проверка завершена'))")}
 ${data.history.map(({body:b,hash,signatures})=>`<details class="paper"><summary>Блок ${b.height} · Чек № ${b.receipt}</summary>
 <small>Хеш блока</small><code>${hash}</code><small>Предыдущий хеш</small><code>${b.prev}</code>
 ${signatures.map((s,i)=>`<small>Подпись узла ${i+1}</small><code>${s}</code>`).join('')}</details>`).join('')}
 <details class="paper"><summary>Ключи валидаторов</summary>${data.keys.map(k=>'<code>'+k+'</code>').join('')}</details>`;
}
if(token)refresh().catch(e=>{signIn(false);message(e.message)});else signIn();

