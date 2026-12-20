const $=id=>document.getElementById(id);
const token=location.hash.slice(1);
let busy=false, last='', editing='', denied=false;
function message(text,error=false){
  $('message').textContent=text;
  $('message').className=error?'error':'';
}
function render(items){
  const signature=JSON.stringify(items);
  if(signature===last)return;
  last=signature;
  $('done').replaceChildren(); $('todo').replaceChildren();
  for(const item of items){
    const row=document.createElement('div'), label=document.createElement('label');
    const box=document.createElement('input'),button=document.createElement('button');
    row.className='row';box.type='checkbox';box.checked=item.done;
    box.onchange=()=>request('PATCH','items/'+item.id,{done:box.checked});
    label.append(box,document.createTextNode(item.name));
    button.textContent=item.done?'Clear':'Edit';
    button.setAttribute('aria-label',button.textContent+' '+item.name);
    button.onclick=()=>{
      if(item.done)return request('DELETE','checked/'+item.id);
      editing=item.id;$('newName').value=item.name;document.querySelector('dialog').showModal();
    };
    row.append(label,button);$(item.done?'done':'todo').append(row);
  }
  const done=items.filter(i=>i.done).length;
  $('completed').hidden=!done;$('empty').hidden=items.length!==done;
  $('count').textContent=items.length-done;$('doneCount').textContent=done;
}
async function request(method='GET',path='items',payload){
  if(denied)return false;
  if(busy){
    if(method==='GET')return false;
    while(busy)await new Promise(resolve=>setTimeout(resolve,50));
    if(denied)return false;
  }
  busy=true;
  const writing=method!=='GET';
  if(writing){
    $('content').inert=true;
    document.querySelector('#rename .primary').disabled=true;
  }
  try{
    const response=await fetch('/api/'+path,{method,cache:'no-store',
      headers:{...(token?{Authorization:'Bearer '+token}:{}),'X-Guest-List':'1','Content-Type':'application/json'},
      body:payload?JSON.stringify(payload):undefined,signal:AbortSignal.timeout(12000)});
    if(response.status===403){
      denied=true;$('content').hidden=true;document.querySelector('dialog').close();
      message('This link is inactive. Scan the current shopping QR code in the guest suite.',true);
      return false;
    }
    if(!response.ok)throw Error(response.status===409?(await response.json()).detail:'Could not update the list.');
    const items=await response.json();
    if(writing)last='';
    render(items);$('content').hidden=false;
    $('install').hidden=!window.isSecureContext || navigator.standalone===true;
    message('Shared list · Up to date');
    return true;
  }catch(e){
    last='';message(e.message+' Check your connection and try again.',true);
    return false;
  }finally{busy=false;if(writing){
      $('content').inert=false;
      document.querySelector('#rename .primary').disabled=false;
    }}
}
$('add').onsubmit=async e=>{
  e.preventDefault();const name=$('item').value.trim();
  if(name&&await request('POST','items',{name})){$('item').value='';$('item').focus();}
};
$('rename').onsubmit=async e=>{
  e.preventDefault();const name=$('newName').value.trim();
  if(name&&await request('PATCH','items/'+editing,{name}))document.querySelector('dialog').close();
};
$('cancel').onclick=()=>document.querySelector('dialog').close();
$('clear').onclick=()=>{if(confirm('Clear all checked items for everyone?'))request('DELETE','checked');};
window.onhashchange=()=>location.reload();
document.onvisibilitychange=()=>{if(!document.hidden)request();};
setInterval(()=>{if(!document.hidden)request();},6000);
request();
