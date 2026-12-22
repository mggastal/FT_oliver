// Menu "Outras visões" (lançamentos anteriores), compartilhado por todas as páginas do dash.
// Lançamento novo: acrescentar UMA linha em ITENS (o mais recente em cima).
(function(){
  const ITENS=[ // [arquivo, português, espanhol]
    ['black26.html','Black Nov/26','Black Nov/26'],
    ['CTPSEPT2026.html','CTP Set/26','CTP Sep/26'],
    ['VIPCLUB01-AGO_2026.html','VIP Club Ago/26','VIP Club Ago/26'],
    ['BLACKJUL26-JUL_2026.html','Black Jul/26','Black Jul/26'],
    ['TRADINGKIDS-JUN_2026.html','Trading Kids Jun/26','Trading Kids Jun/26'],
    ['SWING02-JUN_2026.html','Swing Jun/26','Swing Jun/26'],
    ['CTPMAY26-MAI_2026.html','CTP Mai/26','CTP May/26'],
    ['SWING-MAR_2026.html','Swing Mar/26','Swing Mar/26'],
    ['07MAR26-MAR_2026.html','Brasil 07 Mar/26','Brasil 07 Mar/26'],
    ['21FEB26-FEV_2026.html','CTP 21FEB26','CTP 21FEB26'],
  ];
  const box=document.getElementById('sbLinks'); if(!box) return;
  const css=document.createElement('style');
  css.textContent='.sb-links{padding:8px 8px 10px;border-top:1px solid rgba(255,255,255,.06)}.sb-links-lbl{font-size:9px;color:rgba(255,255,255,.3);text-transform:uppercase;letter-spacing:1px;padding:2px 10px 6px}.sb-links a{text-decoration:none}.sb-links a.on{background:rgba(255,255,255,.1);color:#fff}';
  document.head.appendChild(css);
  const pag=decodeURIComponent(location.pathname.split('/').pop()||'').replace(/\.html$/,'');
  const atual=pag===''||pag==='index';
  function monta(){
    const es=(localStorage.getItem('lct-lang')||'PT')==='ES';
    const link=(h,ico,t,on)=>`<a class="sb-item${on?' on':''}" href="${h}"><span class="ico">${ico}</span>${t}</a>`;
    box.innerHTML=`<div class="sb-links-lbl">${es?'Otras vistas':'Outras visões'}</div>`+
      (atual?'':link('./','🏠',es?'Dash actual':'Dash atual',false))+
      ITENS.map(i=>link(i[0],'🗂️',es?i[2]:i[1],i[0].replace(/\.html$/,'')===pag)).join('');
  }
  monta();
  document.addEventListener('click',()=>setTimeout(monta,0));  // acompanha a troca PT/ES
})();
