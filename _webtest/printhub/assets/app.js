
(function(){var d=document;
var b=d.querySelector('.burger'),m=d.querySelector('.menu');if(b&&m){b.addEventListener('click',function(){var o=m.classList.toggle('open');b.setAttribute('aria-expanded',o)})}
var io=('IntersectionObserver' in window)?new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}})},{threshold:.12}):null;
d.querySelectorAll('.rv').forEach(function(el){io?io.observe(el):el.classList.add('in')});
function count(el){var t=parseFloat(el.dataset.n),s=el.dataset.s||'',p=el.dataset.p||'',st=null;if(isNaN(t)){return}
(function f(ts){st=st||ts;var k=Math.min(1,(ts-st)/1400);el.textContent=p+Math.round(t*k).toLocaleString()+s;if(k<1)requestAnimationFrame(f)})(performance.now())}
var so=('IntersectionObserver' in window)?new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){count(e.target);so.unobserve(e.target)}})}):null;
d.querySelectorAll('[data-n]').forEach(function(el){so&&so.observe(el)});
var t=d.querySelector('.tg');try{var sv=localStorage.getItem('t');if(sv)d.documentElement.dataset.t=sv}catch(e){}
if(t){t.addEventListener('click',function(){var cur=d.documentElement.dataset.t||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');var n=cur==='dark'?'light':'dark';d.documentElement.dataset.t=n;try{localStorage.setItem('t',n)}catch(e){}})}
d.querySelectorAll('form.contact').forEach(function(f){f.addEventListener('submit',function(e){e.preventDefault();var ep=f.dataset.endpoint;if(ep){var fd=new FormData(f);fetch(ep,{method:'POST',body:fd,headers:{'Accept':'application/json'}}).then(function(r){var m=d.createElement('div');m.className='thanks';m.textContent=r.ok?(f.dataset.thanks||'Thank you - we received your message.'):'Sorry, sending failed. Please email us directly.';f.replaceWith(m)}).catch(function(){location.href='mailto:'+(f.dataset.mail||'')});return}var a=f.dataset.mail;if(!a)return;var n=f.elements.name.value,msg=f.elements.message.value,em=f.elements.email.value;location.href='mailto:'+a+'?subject='+encodeURIComponent('Message from '+n)+'&body='+encodeURIComponent(msg+'\n\n'+n+' ('+em+')')})});

d.querySelectorAll('.slider').forEach(function(sl){var s=sl.querySelectorAll('.slide'),dots=sl.querySelectorAll('.sl-ctl button'),i=0,tm;
function go(n){s[i].classList.remove('active');dots[i]&&dots[i].classList.remove('on');i=(n+s.length)%s.length;s[i].classList.add('active');dots[i]&&dots[i].classList.add('on')}
dots.forEach(function(b,k){b.addEventListener('click',function(){go(k);rs()})});function rs(){clearInterval(tm);if(!matchMedia('(prefers-reduced-motion: reduce)').matches&&s.length>1)tm=setInterval(function(){go(i+1)},6500)}
sl.addEventListener('mouseenter',function(){clearInterval(tm)});sl.addEventListener('mouseleave',rs);rs()});
d.querySelectorAll('.dd>a').forEach(function(a){a.addEventListener('click',function(e){if(innerWidth>860&&a.getAttribute('href')==='#'){e.preventDefault()}})});
var y=d.getElementById('yr');if(y)y.textContent=new Date().getFullYear()})();

(function(){var d=document,w=window;
/* stagger: cards in a group appear one after another */
d.querySelectorAll('.stagger').forEach(function(g){[].forEach.call(g.children,function(c,i){c.style.transitionDelay=Math.min(i*70,560)+'ms'})});
/* lazy pictures fade in */
d.querySelectorAll('img[loading=lazy]').forEach(function(im){if(im.complete)im.classList.add('ld');else im.addEventListener('load',function(){im.classList.add('ld')})});
/* header shrink, progress bar, back to top */
var hd=d.querySelector('header.nav'),pg=d.querySelector('.px-prog'),tp=d.querySelector('.px-top');
function sc(){var y=w.scrollY,h=d.documentElement.scrollHeight-innerHeight;hd&&hd.classList.toggle('small',y>40);if(pg)pg.style.width=(h>0?y/h*100:0)+'%';tp&&tp.classList.toggle('show',y>600)}
w.addEventListener('scroll',sc,{passive:true});sc();tp&&tp.addEventListener('click',function(){w.scrollTo({top:0,behavior:'smooth'})});
/* picture slider: autoplay, arrows, dots, swipe, pause on hover / hidden tab */
d.querySelectorAll('.px-slider').forEach(function(sl){var s=sl.querySelectorAll('.px-slide'),dt=sl.querySelectorAll('.px-dots button'),i=0,tm;if(s.length<2)return;
function go(n){s[i].classList.remove('on');dt[i]&&dt[i].classList.remove('on');i=(n+s.length)%s.length;s[i].classList.add('on');dt[i]&&dt[i].classList.add('on')}
function play(){clearInterval(tm);if(!matchMedia('(prefers-reduced-motion: reduce)').matches)tm=setInterval(function(){if(!d.hidden)go(i+1)},5500)}
dt.forEach(function(b,k){b.onclick=function(){go(k);play()}});var p=sl.querySelector('.prev'),n=sl.querySelector('.next');p&&(p.onclick=function(){go(i-1);play()});n&&(n.onclick=function(){go(i+1);play()});
var x0=null;sl.addEventListener('touchstart',function(e){x0=e.touches[0].clientX},{passive:true});sl.addEventListener('touchend',function(e){if(x0===null)return;var dx=e.changedTouches[0].clientX-x0;if(Math.abs(dx)>45){go(i+(dx<0?1:-1));play()}x0=null});
sl.addEventListener('mouseenter',function(){clearInterval(tm)});sl.addEventListener('mouseleave',play);play()});
/* filter chips (catalogue / branches) */
d.querySelectorAll('.px-chips').forEach(function(ch){var box=ch.parentNode.querySelector('.px-cards,.px-branches');ch.addEventListener('click',function(e){var b=e.target.closest('button[data-f]');if(!b||!box)return;
[].forEach.call(ch.querySelectorAll('button'),function(x){x.classList.toggle('on',x===b)});var f=b.getAttribute('data-f');[].forEach.call(box.children,function(c){c.style.display=!f||c.getAttribute('data-cat')===f?'':'none'})})});
/* near me: sort branches by distance */
d.querySelectorAll('.px-near').forEach(function(b){b.onclick=function(){var box=b.closest('.wrap').querySelector('.px-branches');if(!navigator.geolocation||!box)return;b.textContent='Locating...';
navigator.geolocation.getCurrentPosition(function(p){var la=p.coords.latitude,lo=p.coords.longitude,R=6371,rad=Math.PI/180;var cards=[].slice.call(box.children).map(function(c){var a=parseFloat(c.dataset.lat),o=parseFloat(c.dataset.lng),dd=1e9;
if(!isNaN(a)){var x=Math.sin((a-la)*rad/2),y=Math.sin((o-lo)*rad/2);dd=2*R*Math.asin(Math.sqrt(x*x+Math.cos(la*rad)*Math.cos(a*rad)*y*y));var s=c.querySelector('small.dist')||c.insertBefore(d.createElement('small'),c.firstChild.nextSibling);s.className='dist';s.textContent=dd.toFixed(1)+' km away'}
return[dd,c]});cards.sort(function(a,b){return a[0]-b[0]}).forEach(function(x){x[1].style.display='';box.appendChild(x[1])});b.innerHTML='&#128205; Nearest first'},function(){b.textContent='Location not allowed'})}});
/* service gallery */
d.querySelectorAll('.px-gal').forEach(function(g){var m=g.querySelector('.px-main img');g.querySelectorAll('.px-th').forEach(function(t){t.onclick=function(){if(!m)return;m.style.opacity=0;setTimeout(function(){m.src=t.dataset.src;m.style.opacity=1},180);g.querySelectorAll('.px-th').forEach(function(x){x.classList.toggle('on',x===t)})}})});
/* mega menu on phones: tap to open */
d.querySelectorAll('.px-mega>a').forEach(function(a){a.addEventListener('click',function(e){if(innerWidth<=960){e.preventDefault();a.parentNode.classList.toggle('open')}})});
/* live search */
var sb=d.querySelector('.px-search');if(sb){var inp=sb.querySelector('input'),res=sb.querySelector('.px-sres'),idx=null,sel=-1;
function load(){if(idx)return Promise.resolve(idx);return fetch('search.json').then(function(r){return r.json()}).then(function(j){idx=j;return j}).catch(function(){idx=[];return idx})}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function show(){var q=inp.value.trim().toLowerCase();if(!q){res.hidden=true;return}load().then(function(ix){var ws=q.split(/\s+/);var hits=ix.map(function(x){var t=(x.t+' '+x.d).toLowerCase(),s=0;ws.forEach(function(wd){if(x.t.toLowerCase().indexOf(wd)>=0)s+=3;else if(t.indexOf(wd)>=0)s+=1;else s-=5});return[s,x]}).filter(function(h){return h[0]>0}).sort(function(a,b){return b[0]-a[0]}).slice(0,8);
sel=-1;res.innerHTML=hits.length?hits.map(function(h){return'<a href="'+esc(h[1].u)+'"><b>'+esc(h[1].t)+'</b><small>'+esc(h[1].c+' · '+h[1].d.slice(0,80))+'</small></a>'}).join(''):'<div style="padding:10px;color:var(--muted)">No results</div>';res.hidden=false})}
inp.addEventListener('focus',load);inp.addEventListener('input',show);inp.addEventListener('keydown',function(e){var a=res.querySelectorAll('a');if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();sel=Math.max(0,Math.min(a.length-1,sel+(e.key==='ArrowDown'?1:-1)));a.forEach(function(x,k){x.classList.toggle('on',k===sel)})}else if(e.key==='Enter'&&a.length){location.href=(a[sel]||a[0]).getAttribute('href')}else if(e.key==='Escape'){res.hidden=true}});
d.addEventListener('click',function(e){if(!sb.contains(e.target))res.hidden=true})}
})();
