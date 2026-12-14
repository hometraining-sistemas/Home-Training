export default function({parentElement, data, setStateValue}) {
 const root=parentElement.querySelector('#calendar');
 const months=['Enero','Febrero','Marzo','Abril','Mayo','Junio','Julio','Agosto','Septiembre','Octubre','Noviembre','Diciembre'];
 const weekdays=['Lu','Ma','Mi','Ju','Vi','Sá','Do'];
 const longDays=['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'];
 const enabled=new Map(data.days.map(d=>[d.iso,d.hours]));
 const pad=n=>String(n).padStart(2,'0');
 const iso=(y,m,d)=>`${y}-${pad(m+1)}-${pad(d)}`;
 const parse=s=>{const [y,m,d]=s.split('-').map(Number);return {y,m:m-1,d};};
 const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;};
 let selected=root._selected&&enabled.has(root._selected)&&root._source===data.selected?root._selected:data.selected;
 root._source=data.selected;
 // Se puede navegar desde el mes actual hasta el final del rango, tenga o no clases cada mes.
 const first=parse(data.today), last=parse(data.last_day);
 const sel=parse(selected);
 let view=root._view&&root._key===data.key?root._view:{y:sel.y,m:sel.m};
 let open=root._key===data.key?!!root._open:false;
 root._key=data.key;
 const monthIndex=v=>v.y*12+v.m;
 function describe(value){
  const p=parse(value);const wd=(new Date(p.y,p.m,p.d).getDay()+6)%7;
  const hours=enabled.get(value)||[];
  const text=hours.length>3?`${hours.length} bloques · desde ${hours[0]}`:hours.join(', ');
  return `${longDays[wd]} ${pad(p.d)}/${pad(p.m+1)}/${p.y}`+(text?' · '+text:'');
 }
 function render(){
  root._view=view;root._selected=selected;root._open=open;
  root.replaceChildren();
  root.append(el('div','label',data.label));
  const field=el('button','field'+(open?' open':''));field.type='button';
  field.setAttribute('aria-expanded',open?'true':'false');field.setAttribute('aria-label',data.label+': '+describe(selected)+'. Pulsa para '+(open?'cerrar':'abrir')+' el calendario');
  field.append(el('span','icon','📅'),el('span','value',describe(selected)),el('span','caret',open?'▴':'▾'));
  field.onclick=()=>{open=!open;if(open){const p=parse(selected);view={y:p.y,m:p.m};}render();if(open)root.querySelector('.day.selected, button.day')?.focus();else root.querySelector('.field')?.focus();};
  root.append(field);
  if(!open)return;
  const card=el('div','card');
  card.onkeydown=e=>{if(e.key==='Escape'){open=false;render();root.querySelector('.field')?.focus();}};
  const head=el('div','head');
  const prev=el('button','nav','‹');prev.type='button';prev.setAttribute('aria-label','Mes anterior');
  const next=el('button','nav','›');next.type='button';next.setAttribute('aria-label','Mes siguiente');
  prev.disabled=monthIndex(view)<=monthIndex(first);next.disabled=monthIndex(view)>=monthIndex(last);
  prev.onclick=()=>{view=view.m===0?{y:view.y-1,m:11}:{y:view.y,m:view.m-1};render();};
  next.onclick=()=>{view=view.m===11?{y:view.y+1,m:0}:{y:view.y,m:view.m+1};render();};
  head.append(prev,el('div','month',`${months[view.m]} ${view.y}`),next);card.append(head);
  const grid=el('div','grid');grid.setAttribute('role','grid');
  weekdays.forEach(w=>grid.append(el('div','weekday',w)));
  const offset=(new Date(view.y,view.m,1).getDay()+6)%7;
  for(let i=0;i<offset;i++)grid.append(el('div','blank'));
  const total=new Date(view.y,view.m+1,0).getDate();
  for(let d=1;d<=total;d++){
   const value=iso(view.y,view.m,d);
   if(enabled.has(value)){
    const b=el('button','day'+(value===selected?' selected':'')+(value===data.today?' today':''),String(d));
    b.type='button';b.title=describe(value);b.setAttribute('aria-label',describe(value));
    b.setAttribute('aria-pressed',value===selected?'true':'false');
    b.onclick=()=>{selected=value;open=false;render();root.querySelector('.field')?.focus();setStateValue('date',value);};
    grid.append(b);
   }else{
    const s=el('div','day off'+(value===data.today?' today':''),String(d));s.setAttribute('aria-disabled','true');
    s.title='Sin clases este día';grid.append(s);
   }
  }
  card.append(grid);
  card.append(el('div','hint','Elige un día en verde. Los días en gris no tienen clases.'));
  root.append(card);
  place();
 }
 // El calendario flota sobre la página (posición fija) para que un diálogo o un contenedor con scroll
 // no lo corte. Se abre bajo el campo y, si no cabe, sobre él.
 function place(){
  const card=root.querySelector('.card'),field=root.querySelector('.field');
  if(!card||!field)return;
  const r=field.getBoundingClientRect(),h=card.offsetHeight,w=card.offsetWidth,m=8;
  let top=r.bottom+6;
  if(top+h>innerHeight-m&&r.top-6-h>=m)top=r.top-6-h;
  top=Math.max(m,Math.min(top,innerHeight-h-m));
  const left=Math.max(m,Math.min(r.right-w,innerWidth-w-m));
  card.style.top=top+'px';card.style.left=left+'px';
 }
 // Clic fuera del calendario: se cierra sin cambiar la fecha.
 if(root._outside)document.removeEventListener('pointerdown',root._outside,true);
 root._outside=e=>{if(open&&!e.composedPath().includes(root)){open=false;render();}};
 document.addEventListener('pointerdown',root._outside,true);
 if(root._place){removeEventListener('scroll',root._place,true);removeEventListener('resize',root._place);}
 root._place=()=>{if(open)place();};
 addEventListener('scroll',root._place,true);addEventListener('resize',root._place);
 render();
 return ()=>{document.removeEventListener('pointerdown',root._outside,true);
  removeEventListener('scroll',root._place,true);removeEventListener('resize',root._place);};
}
