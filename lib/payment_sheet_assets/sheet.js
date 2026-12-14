export default function({parentElement, data, setTriggerValue}) {
 const root=parentElement.querySelector('#sheet');
 const currency=n=>new Intl.NumberFormat('es-CL',{style:'currency',currency:'CLP',maximumFractionDigits:0}).format(n);
 const months=['Ene','Feb','Mar','Abr','May','Jun','Jul','Ago','Sep','Oct','Nov','Dic'];
 // Columnas: por defecto los 12 meses del año; los servicios por clase envían sus propias sesiones.
 const cols=data.columns||months.map(m=>({label:m,title:m+' '+data.year}));
 const selected=root._selection || new Set(); root._selection=selected;
 let month=root._colsKey===data.columns_key?(root._month ?? data.month-1):data.month-1; root._colsKey=data.columns_key; month=Math.max(0,Math.min(cols.length-1,month)); let query=''; let page=0;
 const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;};
 const button=(text,fn,cls='')=>{const b=el('button',cls,text);b.type='button';b.onclick=fn;return b;};
 const allCells=new Map(data.rows.flatMap(r=>r.cells.map(c=>[c.key,c])));
 for(const key of selected)if(!allCells.get(key)?.selectable)selected.delete(key);
 root.replaceChildren();
 const tools=el('div','tools');const search=el('input');search.type='search';const searchText=data.search_label||'Buscar alumno o apodo';search.placeholder=searchText;search.setAttribute('aria-label',searchText);
 search.oninput=()=>{query=search.value;page=0;renderTable();}; tools.append(search);
 const nav=el('div','month-nav');
 const previous=button('‹',()=>{month=Math.max(0,month-1);renderTable();updateMonth();});previous.setAttribute('aria-label','Mes anterior');
 const label=el('span');const next=button('›',()=>{month=Math.min(cols.length-1,month+1);renderTable();updateMonth();});next.setAttribute('aria-label','Mes siguiente');
 nav.append(previous,label,next);tools.append(nav);root.append(tools);
 function updateMonth(){root._month=month;label.textContent=cols[month].title;previous.disabled=month===0;next.disabled=month===cols.length-1;}
 const legend=el('div','legend');for(const [cls,text] of (data.legend||[['paid','✓ Pagado'],['pending','Pendiente real'],['new','□ Sin cobro'],['covered','Incluido en plan']]))legend.append(el('span',cls,text));root.append(legend);
 const wrap=el('div','table-wrap');wrap.tabIndex=0;wrap.setAttribute('aria-label','Planilla de pagos por alumno y mes');root.append(wrap);
 const pagination=el('div','pagination');root.append(pagination);
 const bar=el('div','selection');const summary=el('strong');const clear=button('Limpiar',()=>{selected.clear();renderTable();updateBar();},'clear');const submit=button('Revisar pagos',()=>setTriggerValue('checkout',[...selected]),'primary');bar.append(summary,clear,submit);root.append(bar);
 function updateBar(){const total=[...selected].reduce((v,k)=>v+allCells.get(k).amount,0);summary.textContent=selected.size+' seleccionado(s) · '+currency(total);submit.textContent='Registrar '+selected.size+' pago(s)';submit.disabled=!selected.size;bar.hidden=!selected.size;}
 function renderTable(){
  const norm=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
  const filtered=data.rows.filter(r=>norm(r.name+' '+r.nickname).includes(norm(query)));const pages=Math.max(1,Math.ceil(filtered.length/25));page=Math.min(page,pages-1);
  const table=el('table');if(data.columns)table.style.setProperty('--sheet-min',Math.max(600,260+cols.length*92)+'px');const head=el('thead');const hr=el('tr');hr.append(el('th','person-head',data.person_label||'Alumno / valor del plan'));
  cols.forEach((c,i)=>{const th=el('th','month'+(i===month?' current':''),c.label);th.title=c.title;hr.append(th);});head.append(hr);table.append(head);
  const body=el('tbody');
  for(const row of filtered.slice(page*25,(page+1)*25)){
   const tr=el('tr');const name=el('td','person');let edit;if(row.editable===false){edit=el('div','student static',row.name);}else{edit=button(row.name,()=>setTriggerValue('edit',row.id),'student');edit.setAttribute('aria-label','Editar plan de '+row.name);}name.append(edit,el('div','plan',row.plan+(row.plan==='Configurar plan'?'':' · '+currency(row.amount))));tr.append(name);
   row.cells.forEach((cell,i)=>{
    const td=el('td','month '+cell.state+(i===month?' current':''));
    if(cell.selectable){
     const field=el('label','check');const box=el('input');box.type='checkbox';box.checked=selected.has(cell.key);box.setAttribute('aria-label','Seleccionar pago de '+row.name+' '+cols[i].title);
     box.onchange=()=>{if(box.checked&&selected.size>=100){box.checked=false;return;}if(box.checked)selected.add(cell.key);else selected.delete(cell.key);updateBar();};
     field.append(box,el('span','cell-value',currency(cell.amount)));td.append(field);if(cell.note)td.append(el('small','note',cell.note));
     if(cell.mixed)td.append(button('Ver movimientos',()=>setTriggerValue('details',cell.key),'receipt'));
    }else if(cell.detail_ids.length){const b=button((cell.state==='paid'?'✓ ':'')+currency(cell.amount),()=>setTriggerValue('details',cell.key),'receipt');b.setAttribute('aria-label','Ver pagos de '+row.name+' '+cols[i].title);td.append(b);if(cell.payment_ids.length>1)td.append(el('small','',cell.payment_ids.length+' pendientes'));}
    else td.append(el('span','empty',cell.state==='covered'?'Incluido':'—'));
    if(!cell.selectable&&cell.note)td.append(el('small','note',cell.note));
    tr.append(td);
   });body.append(tr);
  }
  if(!filtered.length){const tr=el('tr');const td=el('td','','No hay alumnos con esta búsqueda.');td.colSpan=cols.length+1;td.textContent=data.empty_label||td.textContent;tr.append(td);body.append(tr);}
  table.append(body);wrap.replaceChildren(table);pagination.replaceChildren();
  const prev=button('Anterior',()=>{page--;renderTable();});prev.disabled=page===0;const nxt=button('Siguiente',()=>{page++;renderTable();});nxt.disabled=page+1===pages;
  pagination.append(prev,el('span','',`${filtered.length} ${data.people_label||'alumnos'} · Página ${page+1} de ${pages}`),nxt);
 }
 updateMonth();renderTable();updateBar();
}
