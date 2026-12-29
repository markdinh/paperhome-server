// Read-only measurements in CSS pixels at device scale 1. Never return text or URLs.
({panel,edition}) => {
 const all=s=>Array.from(document.querySelectorAll(s)), one=s=>document.querySelector(s)
 const requireLayout=b=>{if(!b)throw Error("Unrecognized layout")}
 const guest=panel>=3, wide=panel===2||panel===3
 requireLayout(document.documentElement.dataset.layout==='ready' && devicePixelRatio===1)
 if(panel===3) requireLayout(one('main.suite .contacts') && one('.contacts figure img') && one('.names'))
 if(panel===4){
   requireLayout(document.body.matches('.am,.pm,.night') && one('.welcome'))
   if(!document.body.matches('.pm')) requireLayout(all('.contact').length>=2 && one('.row img.qr'))
 }
 if(!guest) requireLayout(document.body.matches('.morning,.afternoon,.evening,.am,.pm') || one('main.home'))
 const masks=[],flags=[]
 const rect=r=>[Math.floor(r.left),Math.floor(r.top),Math.ceil(r.right),Math.ceil(r.bottom)]
 const mask=(r,pad)=>{if(r.width>0 && r.height>0) masks.push([...rect(r),pad])}
 // Cover credentials, names, contact information, private codes and stay marks.
 if(guest){
   for(const el of all('.contacts,.contact,.names,.guest-names,.dates,.dates+.desc,.host,img:not(.scene):not(.photo>img)')){
     mask(el.getBoundingClientRect(),12)
     for(const child of el.querySelectorAll('*'))mask(child.getBoundingClientRect(),10)
   }
   for(const el of all('.welcome .fit:not(:first-child)')) mask(el.getBoundingClientRect(),20)
 }
 // Keep line lengths for measuring crowding, but remove personal text.
 const sensitive=guest?'.contacts,.contact,.names,.guest-names,.purchases,.list .items,.dates+.desc,.host':
 'article,.milestone,.countdown,.home:not(main),.items,.calendar,.agenda,.month,#gallery aside>div:last-child,.summary article'
 for(const node of all(sensitive)){
   if(node.matches('#gallery aside>div:only-child') && node.querySelector('b')?.textContent==='Tomorrow')continue
   const walker=document.createTreeWalker(node,NodeFilter.SHOW_TEXT)
   while(walker.nextNode()){
     if(!walker.currentNode.nodeValue.trim())continue
     const range=document.createRange()
     range.selectNodeContents(walker.currentNode)
     for(const r of range.getClientRects())mask(r,9)
   }
 }
 if(guest)requireLayout(masks.length>0)
 const groups={
  heading:'h1,h2,h3,.fit,.names,.mast span', agenda:'article,.rows,.events,.schedule,.countdown,.milestone',
  shopping:'.purchases,.items,.item,.list,.list-line', news:'.story,.briefing,.news',
  calendar:'.month,.dates,.calendar', weather:'.week,.forecast,.tides,.tidetext,.narrative',
  contact:'.contact,.contacts,.host', caption:'footer,.clip,.photo p,#gallery aside div',
  code:'figure img,.qr,.reserve', section:'.cols,.columns,.lower,.side,.bottom,.places,.photo'
 }
 const nodes=new Map()
 for(const [label,selector] of Object.entries(groups)){
  all(selector).forEach((el,i)=>{
    if(nodes.has(el))return
    let r=el.getBoundingClientRect()
    // Block headings have full-width boxes even when the visible text is short.
    if(label==='heading' && el.childElementCount===0){
      const range=document.createRange()
      range.selectNodeContents(el)
      const t=range.getBoundingClientRect()
      const x=Math.max(t.left,r.left),y=Math.max(t.top,r.top)
      r=new DOMRect(x,y,Math.min(r.right,t.right)-x,Math.min(r.bottom,t.bottom)-y)
    }
    if(r.width<1||r.height<1)return
    const id=label+'-'+(i+1)
    nodes.set(el,{r,id})
    const add=(kind,px)=>{if(px>3) flags.push({kind,id,px:Math.ceil(px),box:rect(r)})}
    add('outside',Math.max(-r.left,-r.top,r.right-innerWidth,r.bottom-innerHeight))
    if(el.clientWidth && el.clientHeight){
      add('width',el.scrollWidth-el.clientWidth)
      const style=getComputedStyle(el)
      // Fonts can extend beyond the line box even when no text is clipped.
      if(style.overflowY!=='visible' && el.scrollHeight-el.clientHeight>Math.max(6,parseFloat(style.fontSize)*.28))
        add('height',el.scrollHeight-el.clientHeight)
    }
  })
 }
 const blocks=[...nodes.entries()]
 for(let i=0;i<blocks.length;i++){
   const [el,{r,id}]=blocks[i]
   for(let j=0;j<i;j++){
     const [other,{r:s,id:key}]=blocks[j]
     if(el.contains(other)||other.contains(el))continue
     const x=Math.min(r.right,s.right)-Math.max(r.left,s.left)
     const y=Math.min(r.bottom,s.bottom)-Math.max(r.top,s.top)
     if(x>7 && y>7 && !(el.closest('.welcome') && el.closest('.welcome')===other.closest('.welcome') && y<20))flags.push({kind:'overlap',id,other:key,box:rect(r),px:Math.round(Math.min(x,y))})
   }
 }
 return {masks,flags:flags.slice(0,50),checked:nodes.size,chart:!!one('svg.outlook'),gallery:!!one('#gallery')}
}
