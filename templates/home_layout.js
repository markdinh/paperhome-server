 // Measure text only after the selected variable fonts are available.
 await Promise.all([{% for font in typeface.fonts %}document.fonts.load('32px "{{font}}"'),{% endfor %}]);
 await document.fonts.ready;
 const fitWidth=(el)=>{
   while(el.scrollWidth>el.clientWidth+1 && parseFloat(getComputedStyle(el).fontSize)>32)
     el.style.setProperty('font-size',(parseFloat(getComputedStyle(el).fontSize)-2)+'px','important');
 };
 fitWidth(document.querySelector('h1'));
 document.querySelectorAll('.heading').forEach(row=>{
   const title=row.querySelector('h2');
   while(title && row.scrollWidth>row.clientWidth+1 && parseFloat(getComputedStyle(title).fontSize)>34)
     title.style.setProperty('font-size',(parseFloat(getComputedStyle(title).fontSize)-2)+'px','important');
 });


 // Rebalance before dropping a row so an overflowing first column
 // cannot cause the entire second column to disappear.
 function fitAgenda(){
   const agenda=document.querySelector('.agenda');
   const more=document.querySelector('#agenda-more');
   const columns=agenda.querySelectorAll('.agenda-column');
   const rows=[...agenda.querySelectorAll('.entry,.agenda-entry')];
   let hidden=Number(more.dataset.count)||0;
   while(rows.length){
     if(columns.length===2){
       const split=Math.ceil(rows.length/2);
       columns[0].replaceChildren(...rows.slice(0,split));
       columns[1].replaceChildren(...rows.slice(split));
     }
     if(agenda.scrollHeight<=agenda.clientHeight+1)break;
     rows.pop().remove();
     more.hidden=false;
     more.textContent=' +' + (++hidden) + ' more upcoming appointments';
   }
 }
