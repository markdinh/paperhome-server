const seen=new Set(), search=document.querySelector('input'), statusLine=document.querySelector('#status');
function add(group,[name,address,phone,url]){
 const id=name.toLowerCase().replace(/[^a-z0-9]/g,'');
 if(!id||seen.has(id))return;
 seen.add(id);
 const card=document.createElement('article'),title=document.createElement('h3');
 title.textContent=name;
 card.append(title);
 const coords=/^-?\d+\.\d+,-?\d+\.\d+$/.test(address);
 if(!coords) card.append(document.createTextNode(address),document.createElement('br'));
 function link(text,href){const a=document.createElement('a');a.href=href;a.textContent=text;card.append(a)}
 if(phone.replace(/\D/g,'').length>=7)link(phone,'tel:'+phone.replace(/[^+0-9]/g,''));
 link('Directions','https://maps.apple.com/?daddr='+encodeURIComponent(coords?address:name+', '+address));
 if(/^https:\/\//i.test(url))link('Website ↗',url);
 document.querySelector('#'+group).append(card);
}
fetch('/api/dining').then(r=>r.json()).then(data=>{
 for(const group of ['picks','extra'])data[group].forEach(row=>add(group,row));
 statusLine.textContent='';
}).catch(()=>statusLine.textContent='The list is temporarily unavailable. Try Maps below.');
search.oninput=()=>document.querySelectorAll('article').forEach(a=>a.hidden=!a.textContent.toLowerCase().includes(search.value.toLowerCase()));
