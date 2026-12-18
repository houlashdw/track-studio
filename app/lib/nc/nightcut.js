/* Трек Студия — модуль «Хоррор-клип». Движок «Ночной монтаж 9» (код автора, без внешних ассетов) + слой клипа и экспорта. Загружается лениво из app/lib/nc/. */
(function(){'use strict';
const out=document.createElement('canvas');out.width=360;out.height=640;const ctx=out.getContext('2d',{alpha:false}), low=document.createElement('canvas'), lg=low.getContext('2d',{alpha:false});
const P=Math.PI, clamp=(x,a,b)=>Math.max(a,Math.min(x,b)), lerp=(a,b,t)=>a+(b-a)*t, sm=t=>{t=clamp(t,0,1);return t*t*(3-2*t)}, fr=x=>x-Math.floor(x);
const bank=[
 {name:'Тупик метро',genre:'ИНДУСТРИАЛЬНЫЙ',wall:[114,117,127],floor:[68,75,78],ceil:[31,58,66],light:[94,222,215],haz:[241,87,56],material:0,props:7},
 {name:'Пустой отель',genre:'ЛИМИНАЛЬНЫЙ',wall:[166,125,81],floor:[108,52,43],ceil:[74,51,48],light:[247,195,124],haz:[245,101,95],material:1,props:8},
 {name:'Полярный двор',genre:'ИЗОЛЯЦИЯ',wall:[124,149,170],floor:[146,178,204],ceil:[35,53,85],light:[147,197,245],haz:[219,234,254],material:4,props:9,sky:[49,72,109]},
 {name:'Затопленный насосный зал',genre:'ПОДВОДНЫЙ',wall:[67,128,112],floor:[31,86,87],ceil:[16,53,56],light:[123,236,190],haz:[211,251,219],material:3,props:10,wet:true},
 {name:'Теплица',genre:'РАСПАД',wall:[93,121,96],floor:[90,87,59],ceil:[50,91,74],light:[211,234,157],haz:[248,172,80],material:6,props:13,sky:[86,112,96]},
 {name:'Прачечная',genre:'БЫТОВОЙ',wall:[156,135,174],floor:[72,65,112],ceil:[51,50,73],light:[230,191,236],haz:[117,245,219],material:5,props:14},
 {name:'Карьер',genre:'ОТКРЫТОЕ ПРОСТРАНСТВО',wall:[146,106,82],floor:[116,83,60],ceil:[44,43,78],light:[231,179,128],haz:[246,93,65],material:7,props:15,sky:[62,51,88]},
 {name:'Грузовые доки',genre:'НОЧНАЯ ГРОЗА',wall:[113,111,113],floor:[71,79,93],ceil:[37,45,63],light:[149,189,238],haz:[238,189,113],material:2,props:11,sky:[35,45,89],wet:true},
 {name:'Backrooms · жёлтый офис',genre:'ЛИМИНАЛЬНЫЙ',wall:[186,170,112],floor:[123,107,66],ceil:[135,132,103],light:[242,238,176],haz:[215,160,91],material:8,props:8},
 {name:'Poolrooms · бассейны',genre:'ВОДНЫЕ КАМЕРЫ',wall:[156,180,167],floor:[151,171,153],ceil:[100,138,130],light:[152,243,216],haz:[201,245,230],material:9,props:10,wet:true}

];
const events=[
 {id:'blackout',name:'Отключение по секциям'},{id:'surge',name:'Подъём воды'},
 {id:'veil',name:'Наползающий туман'},{id:'shutter',name:'Опускающаяся створка'},
 {id:'storm',name:'Дальний разряд'},{id:'echo',name:'Конденсат и дрожь пола'},
 {id:'thermal',name:'Тепловой фронт'},{id:'dust',name:'Порыв пыли'}
];
// Each entry is an independent plan. The path, floor plan, and story event
// are seeded separately. Plans are not recolours of the same corridor.
const plans=[
 {way:[[6,13],[10,13],[21,13],[25,13]],rooms:[[7,13,4,2],[16,11,9,4],[25,15,4,3]],width:1.55,
  piers:[[10,10],[14,10],[18,10],[22,10]], art:[[7,11,7],[20,15,7]],cam:'rail',roof:true},
 {way:[[9,8],[9,16],[15,16],[15,23],[21,23]],rooms:[[9,8,2,2],[7,14,2,2],[16,19,3,2],[22,23,3,3]],width:1.30,
  piers:[],art:[[8,10,8],[17,20,8],[22,22,8]],cam:'corner',roof:true},
 {way:[[7,13],[11,13],[15,10],[22,9],[24,14]],rooms:[[7,13,3,2],[14,12,5,4],[21,10,5,4],[25,14,3,4]],width:1.55,
  piers:[[15,14],[18,12],[23,11]],art:[[12,10,9],[20,7,9],[26,13,9]],cam:'drift',roof:false},
 {way:[[7,21],[14,21],[18,18],[18,11],[24,11]],rooms:[[7,21,3,3],[16,16,6,6],[24,10,4,3]],width:1.62,
  piers:[[13,16],[16,13],[21,16],[11,14]],art:[[11,19,10],[20,16,10],[22,9,10]],cam:'duck',roof:true},
 {way:[[9,25],[9,19],[15,19],[15,12],[21,8]],rooms:[[11,22,4,5],[16,15,5,6],[20,9,6,4]],width:1.43,
  piers:[[12,21],[13,16],[17,16],[18,12],[21,11],[22,8]],art:[[12,23,13],[12,17,13],[18,16,13],[20,10,13],[23,8,13]],cam:'look-up',roof:false},
 {way:[[11,19],[15,19],[15,12],[20,12],[20,17],[24,17]],rooms:[[16,15,9,5],[23,20,4,4]],width:1.38,
  piers:[[12,15],[13,15],[17,14],[18,14],[22,14],[22,15],[18,18]],art:[[11,17,14],[11,18,14],[13,17,14],[18,15,14],[21,14,14],[23,18,14]],cam:'aisles',roof:true},
 {way:[[6,21],[12,20],[17,16],[23,14],[23,8]],rooms:[[8,21,4,4],[16,17,6,5],[23,12,4,7]],width:1.75,
  piers:[[12,16],[16,21],[21,17],[21,10]],art:[[9,23,15],[13,17,15],[23,17,15],[25,10,15]],cam:'slope',roof:false},
 {way:[[7,9],[11,9],[11,17],[18,17],[18,22],[24,22]],rooms:[[10,11,5,4],[12,17,8,2],[18,20,4,5],[24,22,4,4]],width:1.53,
  piers:[[9,13],[13,14],[17,20],[21,23]],art:[[7,11,11],[13,15,11],[21,20,11],[24,24,11]],cam:'dock',roof:false},
 {way:[[9,8],[9,14],[14,14],[14,19],[20,19]],rooms:[[9,10,3.8,4],[12,17,5.6,4.4],[19,19,4.1,4.4],[22,15,3.8,3.4]],width:1.55,
  piers:[[6,11],[11,11],[11,17],[16,16],[17,22],[22,18]],art:[],cam:'office',roof:true},
 {way:[[7,10],[13,10],[13,15],[19,15],[19,19],[22,19]],rooms:[[11,10,5.4,4],[15,15,4.8,5.4],[20,18,4,4.4],[23,21,3.7,3.8]],width:1.67,
  piers:[[10,8],[15,12],[16,18],[21,16],[24,18]],art:[],cam:'pool',roof:true}

];
const looks=[
 {tone:[1.035,1.04,1.06],aura:.66,air:.031,wet:.74,grit:.74,name:'Влажный неон'},
 {tone:[1.12,1.06,.87],aura:.92,air:.027,wet:.42,grit:.63,name:'Тусклые лампы'},
 {tone:[.86,1.04,1.13],aura:.54,air:.049,wet:.73,grit:.53,name:'Холодный туман'},
 {tone:[1.13,.91,.89],aura:.74,air:.028,wet:.51,grit:.82,name:'Аварийный свет'},
 {tone:[1.01,1.01,.92],aura:.66,air:.015,wet:.41,grit:.64,name:'Пыльный воздух'},
 {tone:[.80,1.06,1.04],aura:.93,air:.050,wet:.92,grit:.59,name:'Водяная взвесь'}
];
function hash(s){let h=2166136261;for(const c of String(s)){h^=c.codePointAt(0);h=Math.imul(h,16777619)}return h>>>0}
function rng(h){return ()=>{h=(h+0x6d2b79f5)|0;let t=Math.imul(h^h>>>15,1|h);t^=t+Math.imul(t^t>>>7,61|t);return ((t^t>>>14)>>>0)/4294967296}}
const token=()=>Array.from(crypto.getRandomValues(new Uint16Array(3)),x=>x.toString(36).padStart(4,'0')).join('-').toUpperCase();
const noise=(x,y,n=0)=>((Math.imul(x^n,1597334677)^Math.imul(y+712,3812015801))>>>24)/255;

function build(seed,loc=-1,format=0,pixel=0,photo=null,ending='auto',prefs={}){
 if(loc===-2){const m=rng(hash(seed+'@world8'))();loc=m<.43?13:m<.57?10:m<.71?11:m<.85?12:m<.925?0:1;}
 if(loc===13||loc===-1)return buildMix(seed,format,pixel,photo,ending,prefs);
 if(loc>=10)return buildFrontier(seed,loc,format,pixel,photo,ending);
 const h=hash(seed),r=rng(h), story=rng(hash(seed+'@film')),
 endingType=ending==='auto'?(story()<.5?'exit':'loop'):ending,
 lookIndex=Math.floor(story()*looks.length),texture=looks[lookIndex], breakAt=12.92+story()*.45, jitter=story(),materialSeed=hash(seed+'@finish'),pick=(lo,hi)=>lo+Math.floor(r()*(hi-lo+1));
 const i=loc<0?pick(0,bank.length-1):loc, g=bank[i], plan=plans[i],j=pick(0,events.length-1);
 const a=new Uint8Array(38*38).fill(1), n=38, orient=pick(0,3), mirror=pick(0,1)?-1:1, shiftX=pick(-2,2),shiftY=pick(-2,2);
 const trans=([x,y])=>{x=(x-16)*mirror;y-=16;for(let q=0;q<orient;q++)[x,y]=[-y,x];return [x+18.5+shiftX,y+18.5+shiftY]};
 const sway=plan.way.map((_,k)=>k===0?[0,0]:[(r()-.5)*1.48,(r()-.5)*1.48]);
 const way=plan.way.map(([x,y],k)=>trans([x+sway[k][0],y+sway[k][1]]));
 const w=plan.width+r()*.33,rooms=plan.rooms.map(([x,y,wx,wy])=>[...trans([x,y]),(orient%2?wy:wx)+r()*.55,(orient%2?wx:wy)+r()*.55]);
 const pillar=plan.piers.map(trans), lampRatio=.80+(.34*r()), gleam=.77+r()*.37;
 function gap(x,y){let k=100;
  for(let n=1;n<way.length;n++){
   const [ax,ay]=way[n-1],[bx,by]=way[n],dx=bx-ax,dy=by-ay;
   const f=clamp(((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy),0,1);
   k=Math.min(k,Math.hypot(x-ax-f*dx,y-ay-f*dy));
  }return k;
 }
 for(let y=1;y<n-1;y++)for(let x=1;x<n-1;x++){
   const px=x+.5,py=y+.5,d=gap(px,py);
   if(d<w||rooms.some(([cx,cy,hw,hh])=>Math.abs(cx-px)<hw&&Math.abs(cy-py)<hh))a[y*n+x]=0;
   else a[y*n+x]=1+(noise(x,y,h)>.84?1:0);
   if(d>1.43&&pillar.some(([xx,yy])=>Math.hypot(px-xx,py-yy)<.74))a[y*n+x]=3;
 }
 // The structure defines the shot: columns, greenhouse ribs, doors, pipes and cargo.
 // Recesses and interior rails are map-space, not stickers on the film.
 const [ex,ey]=way.at(-1),[ex0,ey0]=way.at(-2),dd=Math.hypot(ex-ex0,ey-ey0),vx=(ex-ex0)/dd,vy=(ey-ey0)/dd;
 const fx=ex+vx*2.7,fy=ey+vy*2.7;
 const props=plan.art.map(([x,y,k])=>({p:trans([x+(r()-.5)*.8,y+(r()-.5)*.8]),k})).filter(({p})=>a[Math.floor(p[1])*n+Math.floor(p[0])]===0&&gap(...p)>.83);
 const beam=[];
 const bars=(p,q,z,col,width=1)=>beam.push({p,q,z,col,width});
 if(i===4||i===0||i===7||i===3){
  for(let k=1;k<way.length;k++){
   const p=way[k-1],q=way[k],dx=q[0]-p[0],dy=q[1]-p[1],lg=Math.hypot(dx,dy),nx=-dy/lg,ny=dx/lg;
   for(let j=1.5;j<lg-1.1;j+=i===4?1.64:3.74){
    const x=p[0]+dx/lg*j,y=p[1]+dy/lg*j, s=i===4?2.45:1.55, col=i===4?'#263c37':i===0?'#344750':i===7?'#473f3c':'#2c6154';
    const a=[x+nx*s,y+ny*s],b=[x-nx*s,y-ny*s],m=[x,y];
    if(i===4){bars(a,m,[1.15,1.88],col,3);bars(m,b,[1.88,1.15],col,3);bars(a,a,[0,1.15],col,4);bars(b,b,[0,1.15],col,4);}
    else if(i===7){if(j>2){bars(a,m,[.06,2.4],col,3);bars(m,b,[2.4,2.4],col,3);}}
    else{bars(a,b,[.92,.92],col,3);}
   }
   if(i===4){
    for(const nn of [-.90,0,.9])bars([p[0]+nx*nn,p[1]+ny*nn],[q[0]+nx*nn,q[1]+ny*nn],[1.87-Math.abs(nn)*.28,1.87-Math.abs(nn)*.28],'#2d473c',2);
   }
   if(i===3)for(const edge of [1,-1]){
    bars([p[0]+nx*edge*1.1,p[1]+ny*edge*1.1],[q[0]+nx*edge*1.1,q[1]+ny*edge*1.1],[.84,.84],'#6f8777',4);
   }
  }
 }
 if(i===1){
  for(let y=1;y<n-1;y++)for(let x=1;x<n-1;x++){
   const k=y*n+x;
   if(a[k]===1&&gap(x+.5,y+.5)>1.30&&gap(x+.5,y+.5)<2.57&&noise(x,y,h+4)>.70&&[-1,1,-n,n].some(p=>!a[k+p]))a[k]=4;
  }
 }
 const lamps=[];for(let k=1;k<way.length;k++){
  const p=way[k-1],q=way[k],dist=Math.hypot(p[0]-q[0],p[1]-q[1]),m=Math.max(1,Math.floor(dist/(3.4*lampRatio)));
  for(let t=0;t<m;t++)lamps.push([lerp(p[0],q[0],(t+.28)/m),lerp(p[1],q[1],(t+.28)/m)]);
 }
 let photoCells=0;
 if(photo)for(let y=2;y<n-2;y++)for(let x=2;x<n-2;x++){
  if(photoCells>=5||!a[y*n+x]||a[y*n+x]===3)continue;
  const near=way.some(p=>Math.hypot(p[0]-x-.5,p[1]-y-.5)<3.15);
  if(near&&noise(x,y,h+37)>.81&&[-1,1,-n,n].some(d=>a[y*n+x+d]===0)){a[y*n+x]=5;photoCells++;}
 }
 const shade=z=>z.map((b,k)=>Math.round(lerp(b*gleam,photo?.tone?.[k]??b,photo?.tone?.length ? .22 : 0)));
 const times=[], lengths=way.slice(1).map((w,k)=>Math.hypot(w[0]-way[k][0],w[1]-way[k][1]));
 const duration=15.5, pause=.59+r()*.68;
 const runUntil=13.7+r()*.30,total=lengths.reduce((a,b)=>a+b,0);let t=pause;times.push(t);for(const l of lengths){t+=l/total*((endingType==='loop'?breakAt-.16:runUntil)-pause);times.push(t);}
 const evTime=7.5+r()*2.7, tone=pick(0,6);
 const block=a[Math.floor(fy)*n+Math.floor(fx)]===0?[fx,fy]:[ex+vx*1.04,ey+vy*1.04];
 let finger=1481357543;for(const byte of a)finger=Math.imul(finger^Number(!!byte),16777619)>>>0;
 const result={seed,loc:i,beam,finger,ending:endingType,texture,lookIndex,breakAt,jitter,materialSeed,g:{...g,wall:shade(g.wall),floor:shade(g.floor)},plot:j,evt:events[j].id,evTime,format,pixel,a,n,photo,items:props,lamps,way,times,orient,mirror,block,tone,title:g.name,dur:duration,pics:[],haz:g.haz,unique:[i,j,orient,mirror,tone,shiftX,shiftY,lookIndex,endingType].join('/')};
 Object.assign(result,dressScene(result,gap,r));
 if(endingType==='exit'){
  const ang=Math.atan2(vy,vx)-Math.PI/2, bx=ex+vx*(1.12+.08*jitter),by=ey+vy*(1.12+.08*jitter);
  result.exitPoint=[bx,by];
  for(const u of [-.40,.40])result.solids.push({p:[bx+Math.cos(ang)*u,by+Math.sin(ang)*u],z:0,w:.076,d:.14,h:.97,ang,col:[108,116,100],kind:1,emit:.05});
  result.solids.push({p:result.exitPoint,z:.90,w:.876,d:.138,h:.078,ang,col:[128,129,111],kind:1,emit:.05});
  result.solids.push({p:result.exitPoint,z:.018,w:.742,d:.10,h:.879,ang,col:[54,65,57],kind:7,emit:0,door:true});
 }
 return result;
}
function dressScene(s,gap,r){
 const {a,n,way,loc,block}=s, solids=[], clusters=[], basins=[];
 const themes=[
 ['bench','locker','cables','bench','duct','crate'],['bench','cart','chair','locker','desk','crate'],
 ['crate','locker','duct','cables','bench','crate'],['gantry','cables','duct','crate','pipe','locker'],
 ['planter','bench','cart','planter','duct','crate'],['washer','cables','cart','bench','washer','crate'],
 ['crate','duct','cables','crate','gantry','crate'],['crate','gantry','duct','crate','pipe','locker'],
 ['desk','partition','locker','cart','chair','desk'],['rail','poolbench','ladder','duct','poolbench','rail']
 ];
 const pal={
  steel:[89,99,91],abs:[55,58,51],plastic:[139,132,107],cream:[174,164,119],wood:[130,108,67],
  blue:[62,105,109],lit:[202,220,200],paper:[207,200,163],dark:[25,30,26],green:[63,85,54],
  rock:[113,101,83],tile:[143,168,158],gold:[149,123,80],red:[111,66,55]
 };
 const open=(x,y)=>x>1&&y>1&&x<n-2&&y<n-2&&a[Math.floor(y)*n+Math.floor(x)]===0;
 function tileRoom(x,y){return open(x,y)&&clusters.every(b=>Math.hypot(x-b[0],y-b[1])>.83);}
 function furnish(x,y,ang,kind,gain=1){
  const co=Math.cos(ang),si=Math.sin(ang);
  const local=(u,v)=>[x+gain*(co*u-si*v),y+gain*(si*u+co*v)];
  function box(u,v,z,w,d,h,c,s=0,emit=0){
   const [px,py]=local(u,v),p=[px,py];
   solids.push({p,z:z*gain,w:w*gain,d:d*gain,h:h*gain,ang,col:Array.isArray(c)?c:pal[c],kind:s,emit});
  }
  function feet(u,v,w,d,h,c){for(const x of [-1,1])for(const y of [-1,1])box(u+x*w*.43,v+y*d*.41,0,.045,.045,h,c);}
  function paper(u,v,z,w,d,c){box(u,v,z,w,d,.012,c,2);}
  switch(kind){
   case 'partition':
    box(0,0,.04,1.66,.08,.91,'blue',2);box(0,0,.95,1.68,.112,.031,'steel');
    box(-.75,0,0,.10,.38,.12,'abs');box(.75,0,0,.10,.38,.12,'abs');break;
   case 'desk':
    feet(0,0,1.07,.59,.56,'abs');box(0,0,.54,1.22,.65,.062,'wood',1);
    box(.38,0,.04,.32,.55,.49,'plastic',3);box(-.12,-.025,.61,.43,.18,.07,'cream');
    for(let i=0;i<6;i++)box(-.30+i*.061,-.028,.682,.047,.094,.005,'abs');
    box(.22,-.064,.608,.067,.093,.027,'cream');
    box(-.14,-.05,.70,.41,.19,.28,'cream',4);box(-.14,-.16,.735,.29,.014,.15,'blue',4,.13);
    paper(-.42,.19,.604,.22,.16,'paper');paper(-.21,.19,.608,.13,.21,'cream');break;
   case 'chair':
    feet(0,0,.45,.43,.34,'steel');box(0,0,.32,.51,.49,.079,'blue',2);
    box(0,.204,.38,.43,.043,.37,'abs');box(0,.22,.52,.52,.07,.27,'blue',2);break;
   case 'locker':
    for(let i=0;i<2;i++)box((i-.5)*.49,0,.026,.478,.43,1.09,'steel',5);break;
   case 'washer':
    for(let i=0;i<2;i++)box((i-.5)*.62,0,.03,.607,.58,.64,'cream',6);break;
   case 'cart':
    feet(0,0,.68,.48,.68,'steel');box(0,0,.15,.75,.51,.04,'steel');box(0,0,.495,.75,.51,.048,'steel');
    box(-.13,0,.542,.33,.31,.23,'cream');box(.22,.03,.542,.21,.23,.17,'red');
    box(-.21,-.19,0,.14,.12,.12,'abs');box(.21,-.19,0,.14,.12,.12,'abs');break;
   case 'bench':
   case 'poolbench':
    feet(0,0,1.32,.42,.33,'steel');
    for(let j=0;j<4;j++)box(0,(j-1.5)*.11,.32,1.43,.094,.044,kind==='bench'?'wood':'cream',1);
    if(kind==='bench')box(0,.195,.46,1.38,.05,.22,'wood',1);
    break;
   case 'rail':
    for(let j of [-.54,.54])box(j,0,.004,.046,.045,.51,'steel');
    box(0,0,.48,1.2,.049,.045,'cream',1);box(0,0,.23,1.19,.042,.037,'steel');break;
   case 'ladder':
    for(let j of [-.21,.21])box(j,0,.006,.052,.066,.84,'steel');
    for(let j=1;j<=6;j++)box(0,0,j*.103,.42,.061,.037,'cream',1);break;
   case 'duct':
    box(0,0,0,.73,.60,.48,'steel',3);box(0,0,.42,.75,.65,.064,'abs',5);
    for(let i=0;i<4;i++)box((i-1.5)*.14,-.31,.064,.071,.016,.25,'abs');break;
   case 'gantry':
    for(let j of [-.76,.76])box(j,0,0,.095,.34,1.47,'steel',1);
    box(0,0,1.38,1.66,.28,.14,'steel',1);box(.35,0,1.21,.17,.24,.14,'plastic',3);break;
   case 'pipe':
    box(-.29,0,0,.19,.24,.67,'steel',3);box(0,0,.62,.75,.22,.19,'steel',3);
    box(.18,0,.37,.22,.29,.26,'blue',3);box(.18,0,.82,.078,.09,.13,'red');
    box(.18,0,.93,.32,.10,.047,'red');break;
   case 'planter':
    box(0,0,0,.91,.58,.27,'wood',1);
    box(0,0,.264,.85,.53,.026,'dark');
    for(let j=0;j<9;j++)box((j%3-1)*.233,(Math.floor(j/3)-1)*.146,.27,.11+r()*.08,.12,.13+r()*.23,[54+r()*37,75+r()*40,53+r()*27],2);
    break;
   case 'cables':
    for(let j=0;j<5;j++)box(.125*j,Math.sin(j*.83)*.11,.002,.147,.045,.017,j===1?'red':'dark');
    box(.57,-.08,.01,.095,.12,.05,'abs');break;
   default:
    box(0,0,.015,.68,.60,.51,'wood',3);box(.14,.08,.545,.41,.36,.33,'cream',3);box(.14,.08,.877,.069,.365,.012,'paper');
    box(-.21,-.38,.011,.41,.35,.23,'gold',3);break;
  }
  clusters.push([x,y,kind]);
 }
 const theta=k=>Math.atan2(way[k+1][1]-way[k][1],way[k+1][0]-way[k][0]);
 // Anchored near/medium/far layers. Objects have breathing room in the walking lane.
 for(let k=0;k<way.length-1;k++){
  const p=way[k],q=way[k+1],ang=theta(k),sx=Math.cos(ang),sy=Math.sin(ang);
  const options=themes[loc], n=(loc>=8?4:3)+(k===0?2:0);
  for(let j=0;j<n;j++){
   const kf=(j+.75)/(n+.42),wx=lerp(p[0],q[0],kf),wy=lerp(p[1],q[1],kf),sign=(j+k+s.mirror)%2===0?1:-1;
   let off=j%3===0?1.78:1.04+r()*.5;
   let x=wx-sy*off*sign,y=wy+sx*off*sign;
   if(!tileRoom(x,y)){off=.97;x=wx-sy*off*sign;y=wy+sx*off*sign;}
   if(tileRoom(x,y)&&gap(x,y)>.80){
    const type=options[(Math.floor(r()*options.length)+k+j)%options.length];
    const face=Math.atan2(wy-y,wx-x)+Math.PI*.5 + (j%2===1?.44:-.46)+(r()-.5)*.24;
    furnish(x,y,face,type,(off<1.10?.65:.91)+r()*.23);
   }
  }
 }
 const e=way.at(-1),q=way.at(-2),look=Math.atan2(e[1]-q[1],e[0]-q[0]),vx=Math.cos(look),vy=Math.sin(look);
 // The eye is led toward a readable closing detail, not a featureless wall.
 const finals=loc===8?['desk','chair','locker']:loc===9?['ladder','rail','poolbench']:themes[loc].slice(0,3);
 for(let k=0;k<3;k++){
  const off=(k===0?(s.ending==='exit'?1.25:0):k===1?-1.21:-2.03), front=(k===0?2.16:k===1?1.68:2.35);
  const p=[e[0]+front*vx-off*vy,e[1]+front*vy+off*vx];
  if(tileRoom(...p))furnish(...p,look-Math.PI*.5+(k===1?.57:k===2?-.31:.15),finals[k],.96+r()*.14);
 }
 if(loc===8){
  for(const [k,part] of [[0,'partition'],[1,'chair'],[2,'locker']]){
   const a0=way[k],b0=way[k+1],ang=theta(k),sx=Math.cos(ang),sy=Math.sin(ang),x=lerp(a0[0],b0[0],.37)+sy*1.98*s.mirror,y=lerp(a0[1],b0[1],.37)-sx*1.98*s.mirror;
   if(tileRoom(x,y)&&gap(x,y)>1.5)furnish(x,y,ang-.27,part,.82);
  }
 }
 if(loc===9||loc===3){
  for(let k=0;k<way.length-1;k++){
   const p=way[k],q=way[k+1],angle=theta(k),vx=Math.cos(angle),vy=Math.sin(angle);
   const cx=(p[0]+q[0])*.5-vy*2.15*s.mirror,cy=(p[1]+q[1])*.5+vx*2.15*s.mirror;
   basins.push({cx,cy,vx,vy,w:Math.min(2.7,Math.hypot(p[0]-q[0],p[1]-q[1])*.39),d:.97+r()*.52});
  }
 }
 return {solids,clusters,basins};
}
function rasterProps(s,buf,params){
 const {x,y,dx,dy,fy,cx,cy,mist,phase,glint,lamp,eye,exit}=params, {W,H,img,zbuf}=buf;
 const rgb=img.data;
 const emit=(A,B,C,col,lum,kind)=>{
  if(Math.max(A.d,B.d,C.d)<.105)return;
  // clip against camera near plane before projection to keep close furniture stable
  if(Math.min(A.d,B.d,C.d)<.105){
   let poly=[A,B,C], dst=[];
   for(let j=0;j<poly.length;j++){let p=poly[j],q=poly[(j+1)%poly.length];
    if(p.d>=.105)dst.push(p);
    if((p.d>=.105)!==(q.d>=.105)){const t=(.105-p.d)/(q.d-p.d);dst.push({d:.105,u:lerp(p.u,q.u,t),z:lerp(p.z,q.z,t)});}}
   for(let j=2;j<dst.length;j++)emit(dst[0],dst[j-1],dst[j],col,lum,kind);return;
  }
  const ax=cx+fy*A.u/A.d, ay=cy+fy*(eye-A.z)/A.d, bx=cx+fy*B.u/B.d,by=cy+fy*(eye-B.z)/B.d, cx2=cx+fy*C.u/C.d,cy2=cy+fy*(eye-C.z)/C.d;
  const den=(by-cy2)*(ax-cx2)+(cx2-bx)*(ay-cy2);
  if(Math.abs(den)<.002||!Number.isFinite(den))return;
  const l=Math.max(0,Math.floor(Math.min(ax,bx,cx2))),r=Math.min(W-1,Math.ceil(Math.max(ax,bx,cx2))),
        top=Math.max(0,Math.floor(Math.min(ay,by,cy2))),bot=Math.min(H-1,Math.ceil(Math.max(ay,by,cy2)));
  if(l>r||top>bot)return;
  const izA=1/A.d,izB=1/B.d,izC=1/C.d;
  const zstepA=(by-cy2)/den,zstepB=(cy2-ay)/den,ystepA=(cx2-bx)/den,ystepB=(ax-cx2)/den;
  for(let j=top;j<=bot;j++){let p=zstepA*(l+.5-cx2)+ystepA*(j+.5-cy2),q=zstepB*(l+.5-cx2)+ystepB*(j+.5-cy2),idx=j*W+l;
   for(let i=l;i<=r;i++,idx++,p+=zstepA,q+=zstepB){
    const k=1-p-q;if(Math.min(p,q,k)<-.000001)continue;
    const dist=1/(p*izA+q*izB+k*izC);
    if(dist>=zbuf[idx]-.002)continue;zbuf[idx]=dist;
    const v=noise(i,j,37),shade=lum/(1+mist*dist*.46), variation=kind===1?.051:kind===2?.071:.038;
    const fade=(s.evt==='veil'&&kind!==7)?phase*sm(dist/10)*.67:0;
    const lens=kind===7?(.81+.19*Math.sin(Math.PI*clamp((j-top)/(Math.max(1,bot-top)),0,1))+Math.sin(j*.06+i*.05)*.022):1;
    for(let c=0;c<3;c++){let a=col[c]*(shade*lens+(v-.5)*variation)+(s.g.light[c]*.026)+glint*col[c]*.22;
     if(fade)a=lerp(a,s.g.light[c]*.31,fade);
     rgb[idx*4+c]=s.pixel?Math.round(a/7)*7:a;}
   }
  }
 };
 const rot=(u,v,z)=>({d:dx*(u-x)+dy*(v-y),u:dy*(x-u)+dx*(v-y),z});
 function plate(q,ns,tf,lum,style){const c=[q[ns[0]],q[ns[1]],q[ns[2]],q[ns[3]]];emit(...c.slice(0,3),tf,lum,style);emit(c[0],c[2],c[3],tf,lum,style);}
 for(const src of s.solids){
  const b=src.door?{...src,col:src.col.map((v,k)=>lerp(v,[158,185,173][k],exit)),emit:.74*exit}:src;
  const [px,py]=b.p,d0=(px-x)*dx+(py-y)*dy,u0=-(px-x)*dy+(py-y)*dx;
  if(d0<-.9||d0>22||Math.abs(u0)>1.3+Math.max(0,d0)*.91)continue;
  const light=lamp.reduce((v,L)=>Math.max(v,L[2]/(1+.65*((L[0]-px)**2+(L[1]-py)**2))),0);
  const dim=(s.g.sky?.63:.53)+.43*light+b.emit;
  const si=Math.sin(b.ang),co=Math.cos(b.ang);
  const nodes=[[-1,-1],[1,-1],[1,1],[-1,1]];
  const bounds=(z,wx,wy)=>nodes.map(([i,j])=>rot(px+i*wx*co-j*wy*si,py+i*wx*si+j*wy*co,z));
  const q=[...bounds(b.z,b.w*.5,b.d*.5),...bounds(b.z+b.h,b.w*.5,b.d*.5)];
  if(b.z>eye)plate(q,[0,3,2,1],b.col,dim*.49,b.kind);
  else plate(q,[4,5,6,7],b.col,dim*1.14,b.kind);
  const sides=[[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]];
  for(let i=0;i<4;i++)plate(q,sides[i],b.col,dim*[.88,.70,.80,.62][i],b.kind);
  if(b.kind>=3&&b.kind<7&&b.h>.13&&b.w>.13){
   const fx=px+si*(b.d*.506),fy2=py-co*(b.d*.506), f=(u,z)=>rot(fx+u*co,fy2+u*si,b.z+z);
   const tile=(u,v,z,h,c)=>plate([f(u,z),f(v,z),f(v,z+h),f(u,z+h)],[0,1,2,3],c,dim*.86,1);
   if(b.kind===6){
    const cz=b.h*.43,rr=b.w*.29, center=f(0,cz);
    for(let j=0;j<12;j++){
     let a=j*Math.PI/6,b1=(j+1)*Math.PI/6;
     emit(center,f(Math.cos(a)*rr,cz+Math.sin(a)*rr),f(Math.cos(b1)*rr,cz+Math.sin(b1)*rr),[70,91,97],dim*.83,0);
    }
    tile(-b.w*.38,b.w*.36,b.h*.79,b.h*.058,[68,79,79]);
   } else if(b.kind===5){
    for(let k=0;k<5;k++)tile(-b.w*.31,b.w*.31,b.h*(.70+.034*k),b.h*.01,[46,58,54]);
    tile(b.w*.31,b.w*.38,b.h*.36,b.h*.11,[40,43,35]);
   } else if(b.kind===4){
    tile(-b.w*.36,b.w*.36,b.h*.18,b.h*.62,b.emit?[84,108,89]:[48,59,48]);
    tile(-b.w*.304,b.w*.30,b.h*.20,b.h*.012,[154,163,120]);
   } else{
    tile(-b.w*.42,b.w*.42,b.h*.82,b.h*.027,[66,65,56]);
    tile(-b.w*.36,b.w*.36,b.h*.34,b.h*.029,[77,73,53]);
   }
  }
 }
}

function texGen(s){
 const make=(base,k)=>{
 let q=document.createElement('canvas');q.width=q.height=64;const c=q.getContext('2d'), d=c.createImageData(64,64), m=s.g.material;
 for(let y=0;y<64;y++)for(let x=0;x<64;x++){
  const rand=noise(x,y,k+m*28+s.materialSeed), mott=Math.sin(x*.29+s.jitter*.95)*Math.cos(y*.18), coarse=noise(x>>2,y>>2,k*9+(s.materialSeed>>>8));
  let z=.82+(rand-.5)*.24+(coarse-.5)*.25+mott*.04,v=k<2?0:m; 
  if(m===8&&k>=2){
   z+=Math.sin(x*.72)*.045+Math.sin(y*.16+x*.048)*.039;
   if(x%16===0)z-=.12;if(y>60)z*=.58;
  }
  if(m===9&&k>=2){
   const seam=x%8<1||y%8<1;z*=seam?.63:1.12;z+=.04*Math.sin(x*.16+y*.38);
  }
  if(m===6&&k>=2){z*=x%15<3||y%23<3?.54:1;z+=.28*Math.sin(x*.31+y*.15)*Math.cos(y*.14);}
  if(m===7){z+=.24*Math.sin(y*.14+Math.sin(x*.16)*.8)+.20*Math.sin(y*.34+x*.06);z*=.91;}
  if(k===0){
   if(m===8)z+=.081*Math.sin(x*1.14)*Math.cos(y*1.74)+.075*(noise(x>>1,y>>1,74)-.5);
   else if(m===9)z+=x%8<1||y%8<1?-.22:.07;
   else if(m===1)z+=((x+y*5)%12<3?.04:-.024)-coarse*.06;
   else if(m===7||m===4||m===6)z+=mott*.15;
   else z-=((x%16<1||y%16<1)?.31:0);
   if(m===3)z+=Math.sin(y*.75+x*.055)*.14;
  }
  else if(k===1){z-=x%16<1||y%16<1?.29:0; if(y>25&&y<39&&x>17&&x<46)z+=.13;}
  else if(k===4){z=.75+(rand-.5)*.16;if(x<4||x>59||y>57)z-=.34;if(x===10||x===54||y===5)z+=.25;}
  else {
   const seam=(m===0||m===5)?(x%16<2||y%13===0):(m===4)?(x===4||x===60||y%16<1):(m===3)?(x%26<2):m===2?(y%19<2):x%8===0;
   z-=seam?.32:0;
   if(y>38&&y<42)z+=.16;if(y>42&&y<46)z-=.24;
   if(y>48)z*=m===1?.60:.77;
   if(k===3 && x>10&&x<54&&y<34&&y>16)z*=.70;
   if((y===7||y===54)&&(x===4||x===60))z+=.38;
  }
  for(let b=0;b<3;b++)d.data[(y*64+x)*4+b]=base[b]*z*s.texture.tone[b];d.data[(y*64+x)*4+3]=255;
 }
 c.putImageData(d,0,0);
 if(k===4){
  c.fillStyle=s.loc===1?'#402922':'#24282e';c.fillRect(7,5,50,59);
  c.fillStyle=s.loc===1?'#856147':'#647177';c.fillRect(7,5,50,2);c.fillRect(8,7,2,57);
  if(s.loc===1){c.fillRect(15,13,35,19);c.fillRect(15,41,35,17);c.fillStyle='#4b3127';c.fillRect(17,15,31,15);c.fillRect(17,43,31,13);c.fillStyle='#a18b60';c.fillRect(46,37,4,2);}
  else for(let y=10;y<60;y+=5)c.fillRect(10,y,47,1);
 }
 if(k===5&&s.photo){c.fillStyle='#221d27';c.fillRect(2,2,60,60);c.imageSmoothingEnabled=false;c.drawImage(s.photo.canvas,3,7,58,50);}
 return c.getImageData(0,0,64,64).data;
 };
 s.pics=[make(s.g.floor,0),make(s.g.wall,2),make(s.g.wall.map(x=>x*.76),2),make(s.g.wall.map(x=>x*.60),4),make(s.g.wall,4),make(s.g.wall,5),make(s.g.ceil,1)];
}
function path(s,t){
 if(s.ending==='loop'&&t>=s.breakAt)return rail(s,Math.min(1.29,(t-s.breakAt)*.90));
 return rail(s,t);
}
function rail(s,t){
 const a=s.way, times=s.times;let q=0;
 while(q<a.length-2&&t>times[q+1])q++;
 const p=a[q],v=a[q+1],vx=v[0]-p[0],vy=v[1]-p[1], dd=Math.hypot(vx,vy), tx=clamp((t-times[q])/(times[q+1]-times[q]),0,1);
 const move=tx*.52+.48*sm(tx), base=Math.atan2(vy,vx);
 const turn=(from,to,n)=>from+Math.atan2(Math.sin(to-from),Math.cos(to-from))*n;
 let an=base;
 if(q>0&&tx<.23){
  const pp=a[q-1];an=turn(Math.atan2(p[1]-pp[1],p[0]-pp[0]),base,.5+.5*sm(tx/.23));
 }else if(q<a.length-2&&tx>.77){
  const nn=a[q+2];an=turn(base,Math.atan2(nn[1]-v[1],nn[0]-v[0]),.5*sm((tx-.77)/.23));
 }
 const m=sm((t-.53)/.7)*(1-sm((t-13.6)/.7));
 const boom=s.evt==='echo'?sm((t-s.evTime)/.4)*(1-sm((t-s.evTime-.4)/1.8))*.022:0;
 const sway=(.038+(s.g.wet?.018:0)+boom)*Math.sin(t*7.7)*m;
 if(s.loc===8||s.loc===9){
  an+=s.mirror*.22*Math.sin(Math.PI*sm((t-1.6)/2.9));
  if(t>13.45)an+=s.mirror*(s.loc===9?.12:.07)*sm((t-13.45)/1.6);
 } else if(t>13.45)an+=s.mirror*.18*sm((t-13.45)/1.6);
 return [p[0]+vx*move-vy/dd*sway,p[1]+vy*move+vx/dd*sway,an+.022*Math.sin(t*1.4)];
}
function rgb(c){return 'rgb('+c.join(',')+')'}
let cache=null;
function buffer(s){
 const sz=s.format?[180,320]:[320,180],W=sz[0],H=sz[1];
 if(!cache||cache.W!==W){low.width=W;low.height=H;cache={W,H,img:lg.createImageData(W,H),depth:new Float32Array(W),zbuf:new Float32Array(W*H),p:new Float32Array(W),q:new Float32Array(W)};}
 return cache;
}
function layerSprite(s,t,cam,camera,cx,cy,fy,W,H,dep){
 const [x,y,an]=cam,dirX=Math.cos(an),dirY=Math.sin(an);
 const a=[];
 if(s.evt==='shutter'&&t>s.evTime)a.push({p:s.block,k:5,progress:sm((t-s.evTime)/3.2)});
 a.sort((q,r)=>(r.p[0]-x)**2+(r.p[1]-y)**2-((q.p[0]-x)**2+(q.p[1]-y)**2));
 for(const item of a){
  const dx=item.p[0]-x,dy=item.p[1]-y,z=dx*dirX+dy*dirY,lat=-dirY*dx+dirX*dy;if(z<.16)continue;
  const screenX=cx+lat*fy/z,h=fy/z;
  let lo=clamp(Math.floor(screenX-h*.55),0,W),hi=clamp(Math.ceil(screenX+h*.55),0,W);
  if(hi<=lo)continue;
  const c=camera;c.save();const bottom=cy+.56*h;c.beginPath();for(let x=lo;x<hi;x++)if(dep[x]>=z-.01)c.rect(x,0,1,H);c.clip();c.translate(screenX,bottom);c.scale(h,h);c.globalAlpha=item.alpha??1;
  c.fillStyle='#0005';c.beginPath();c.ellipse(0,0,.37,.075,0,0,2*P);c.fill();
  const col=rgb(s.g.light);
  switch(item.k){
   case 5:{
    const y=-.97+item.progress*.85;
    c.fillStyle='#142326';c.fillRect(-.51,-1.11,1.02,.16);
    c.fillStyle='#596367';c.fillRect(-.52,-1.12,.037,1.11);c.fillRect(.485,-1.12,.037,1.11);
    if(y>-.95){c.fillStyle='#293538';c.fillRect(-.485,-.95,.97,y+.95);
     for(let q=-.93;q<y-.03;q+=.076){c.fillStyle='#6b7779';c.fillRect(-.48,q,.96,.019);}
     c.fillStyle='#b18651';c.fillRect(-.48,y-.02,.96,.032);}
    break;
   }
   case 7:
    c.fillStyle='#283138';c.fillRect(-.32,-.37,.64,.29);c.fillStyle='#7d7a63';c.fillRect(-.3,-.36,.60,.05);
    c.fillStyle='#5e6868';c.fillRect(-.30,-.24,.60,.06);c.fillRect(-.25,-.17,.064,.17);c.fillRect(.18,-.17,.064,.17);break;
   case 8:
    c.fillStyle='#503024';c.fillRect(-.28,-.43,.56,.45);c.fillStyle='#a0784e';c.fillRect(-.26,-.41,.52,.034);c.fillRect(-.22,-.27,.44,.02);c.fillRect(-.20,-.13,.40,.02);
    c.fillStyle='#ecdaba';c.fillRect(.07,-.32,.11,.015);c.fillRect(.07,-.19,.11,.015);break;
   case 9:
    c.fillStyle='#353b4c';c.fillRect(-.26,-.63,.52,.57);c.fillStyle='#778b9c';c.fillRect(-.24,-.62,.48,.06);
    c.fillStyle='#001d29';c.fillRect(-.21,-.54,.42,.27);c.fillStyle=col;c.fillRect(-.18,-.43,.33,.017);c.fillRect(-.12,-.45,.026,.067);break;
   case 10:
    c.fillStyle='#414750';c.fillRect(-.30,-.34,.60,.31);c.fillStyle='#657f69';c.fillRect(-.19,-.52,.38,.38);
    c.fillStyle='#2e4938';c.fillRect(-.06,-.66,.12,.17);c.fillStyle='#101e19';c.fillRect(-.12,-.44,.24,.17);c.fillStyle=col;c.fillRect(-.08,-.403,.16,.031);break;
   case 11:
    c.fillStyle='#593e3b';c.fillRect(-.29,-.61,.58,.59);c.fillStyle='#7b6552';c.fillRect(-.266,-.60,.53,.045);c.fillRect(-.235,-.53,.042,.48);c.fillRect(.177,-.53,.042,.48);
    c.fillStyle='#d5b279';c.fillRect(-.12,-.45,.24,.04);c.fillRect(-.12,-.37,.24,.02);break;
   case 12:
    c.fillStyle='#414150';c.fillRect(-.34,-.67,.68,.65);c.fillStyle='#171822';c.fillRect(-.30,-.625,.60,.58);
    for(let i=0;i<5;i++){c.fillStyle='#836877';c.fillRect(-.31,-.125-i*.114,.62,.025);for(let j=0;j<5;j++){c.fillStyle=['#a36d86','#656f85','#83948b','#78809d'][(i+j*3)%4];if((i*5+j*3)%8>1)c.fillRect(-.26+j*.108,-.188-i*.114,.075,.061);}}
    break;
   case 13:
    c.fillStyle='#544938';c.fillRect(-.35,-.32,.70,.28);c.fillStyle='#847653';c.fillRect(-.37,-.34,.74,.072);
    for(let i=0;i<8;i++){const u=(i-4)*.078;const y=-.42-.26*noise(i,5,21);c.fillStyle=['#294c30','#51683f','#79925b'][i%3];
     c.beginPath();c.moveTo(u,-.33);c.quadraticCurveTo(u-.12,y-.04,u-.20,y+.02);c.quadraticCurveTo(u+.07,y-.06,u+.018,-.33);c.fill();}
    break;
   case 14:
    c.fillStyle='#aaa9ab';c.fillRect(-.37,-.64,.74,.62);c.fillStyle='#ddd0cf';c.fillRect(-.35,-.63,.69,.07);
    c.fillStyle='#54525f';c.beginPath();c.arc(0,-.335,.232,0,2*P);c.fill();
    c.fillStyle='#242f40';c.beginPath();c.arc(0,-.335,.183,0,2*P);c.fill();
    c.strokeStyle='#888fa0';c.lineWidth=.029;c.beginPath();c.arc(0,-.335,.16,3.8,5.2);c.stroke();
    if(s.evt==='echo'&&t>s.evTime){c.fillStyle='#8c96a0';c.fillRect(-.116,-.298+Math.sin(t*5)*.021,.239,.027);}break;
   case 15:
    c.fillStyle='#49392e';c.beginPath();c.moveTo(-.47,-.05);c.lineTo(-.35,-.35);c.lineTo(-.11,-.50);c.lineTo(.22,-.43);c.lineTo(.46,-.15);c.lineTo(.31,.01);c.fill();
    c.fillStyle='#774f38';c.beginPath();c.moveTo(-.32,-.34);c.lineTo(-.11,-.49);c.lineTo(.16,-.42);c.lineTo(.27,-.28);c.lineTo(-.14,-.27);c.fill();break;

  }c.restore();
 }
}
function frameBeams(s,cam,c,cx,cy,fy,W,H,dep,eye){
 const [x,y,a]=cam,ax=Math.cos(a),ay=Math.sin(a);
 function project(p,z){
  const u=p[0]-x,v=p[1]-y,d=ax*u+ay*v;
  return {d,x:u*(-ay)+v*ax,z};
 }
 for(const b of s.beam){
  let A=project(b.p,b.z[0]),B=project(b.q,b.z[1]);if(A.d<.19&&B.d<.19)continue;
  if(A.d>B.d)[A,B]=[B,A];
  if(A.d<.19){const f=(.19-A.d)/(B.d-A.d);A={d:.19,z:lerp(A.z,B.z,f),x:lerp(A.x,B.x,f)};}
  const at=(p)=>[cx+p.x*fy/p.d,cy+(eye-p.z)*fy/p.d];
  const [x1,y1]=at(A),[x2,y2]=at(B),lo=Math.floor(Math.min(x1,x2))-3,hi=Math.ceil(Math.max(x1,x2))+3,len=Math.hypot(x1-x2,y1-y2);
  if(lo>=W||hi<0||len<1||Math.max(y1,y2)<0||Math.min(y1,y2)>H)continue;
  c.save();c.beginPath();
  const top=s.g.sky?clamp(cy-6,0,H):0;
  if(top>0)c.rect(0,0,W,top);
  for(let xx=Math.max(0,lo);xx<Math.min(W,hi);xx++){
   const fo=Math.abs(x2-x1)<.01?.5:clamp((xx-x1)/(x2-x1),0,1),inv=(1-fo)/A.d+fo/B.d;
   if(1/inv<dep[xx]+.04)c.rect(xx,top,1,H-top);
  }
  c.clip();c.lineWidth=clamp(b.width*1.3/(.25+Math.min(A.d,B.d)),.7,7);
  c.globalAlpha=clamp(1-.024*Math.min(A.d,B.d),.27,1);c.strokeStyle=b.col;c.beginPath();c.moveTo(x1,y1);c.lineTo(x2,y2);c.stroke();c.restore();
 }
}
function haloPass(s,b,p){
 const {x,y,dx,dy,fy,cx,cy,lamp,eye,exit,t}=p,{W,H,img,zbuf}=b,G=img.data;
 for(let k=0;k<lamp.length;k++){
  const q=lamp[k],vx=q[0]-x,vy=q[1]-y,d=dx*vx+dy*vy;
  if(d<.40||d>13||q[2]<.13)continue;
  const u=cx+fy*(-dy*vx+dx*vy)/d, last=k===lamp.length-1&&exit>0;
  const sourceZ=last?.58:s.g.sky?.94:.995;
  const v=cy+fy*(eye-sourceZ)/d, rad=clamp(fy*(last?.83:.68)/d,5,W*.44);
  const reach=clamp(fy*(s.g.sky?.52:.83)/d,rad*.86,H*.85);
  if(u < -rad||u > W+rad||v < -reach||v > H+reach)continue;
  const ui=clamp(Math.round(u),0,W-1),vi=clamp(Math.round(v),0,H-1);
  // Don't draw a halo from a lamp behind a nearer wall.
  const forward=zbuf[vi*W+ui];
  if(v>2&&v<H-2&&u>2&&u<W-2&&forward<d-.45)continue;
  const y0=Math.max(0,Math.floor(v-rad*.33)),y1=Math.min(H-1,Math.ceil(v+reach));
  const hue=last?[196,231,211]:s.g.light.map((b,k)=>b*s.texture.tone[k]);
  const beamTilt=((((k*31+s.loc)%9)-4)*.036+(s.jitter-.5)*.11);
  const power=q[2]*(last?exit:.67)*s.texture.aura;
  for(let j=y0;j<=y1;j++){
   const ry=(j-v)/reach,rx=rad*(ry<0?.72:.69+.26*ry),xc=u+ry*rad*beamTilt;
   const xmin=Math.max(0,Math.ceil(xc-rx)),xmax=Math.min(W-1,Math.floor(xc+rx));
   const fall=clamp(1-Math.abs(ry)*1.12,0,1);
   for(let i=xmin;i<=xmax;i++){
    const nd=(i-xc)/rx,radial=1-nd*nd;
    const bubble=(radial*fall)**2;
    const depth=zbuf[j*W+i];
    const visible=clamp((depth-d+.15)/1.44,.0,1);
    const haze=power*visible*(.19*bubble+.075*bubble/(.35+Math.abs(ry))*Math.max(0,1-Math.abs(nd)*1.5));
    const at=(j*W+i)*4;
    for(let k0=0;k0<3;k0++)G[at+k0]+=hue[k0]*haze;
   }
  }
  if(s.g.sky||s.texture.air>.021){
   for(let j=0;j<12;j++){
    const f=fr(noise(j,k+49,88)+t*(.13+.063*noise(j,6)));
    const fy2=Math.floor(v+f*reach*.95),fx2=Math.floor(u+(noise(j,k,164)-.5)*rad*1.04+Math.sin(t*.72+j)*rad*.15);
    if(fx2<1||fx2>=W-1||fy2<1||fy2>=H-1)continue;
    const at=fy2*W+fx2;if(zbuf[at]<d+.12)continue;
    const l=power*4.85*Math.sin(f*Math.PI);
    for(let k0=0;k0<3;k0++)G[at*4+k0]+=l*hue[k0]*.059;
   }
  }
 }
}

const frontiers=[
 {name:'Чаща у водосброса', genre:'ЛЕСНОЙ ХОРРОР', desc:'Мокрая тропа, хвойный лес и одинокая лампа у тоннеля.'},
 {name:'Затонувший корпус', genre:'ПОДВОДНЫЙ ХОРРОР', desc:'Спуск над илом к обломкам и потеря света у пробоины.'},
 {name:'Крыши над разломом', genre:'ГОРОДСКОЙ ХОРРОР', desc:'Мокрая крыша, пролёт над улицей и тёмная лестничная клетка.'}
];
const fV=(x,y,z)=>[x,y,z], fSub=(a,b)=>a.map((v,i)=>v-b[i]), fDot=(a,b)=>a.reduce((q,v,i)=>q+v*b[i],0), fLen=a=>Math.hypot(...a);
const fCross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],fUnit=a=>{const h=fLen(a)||1;return a.map(v=>v/h)};
const hm=(x,y,z)=>Math.sin(x*.057+y*.113+z*.092);
const kitMats=[
 {name:'Ржавчина',c:[.39,.242,.146]}, {name:'Мох',c:[.196,.309,.218]},
 {name:'Соль',c:[.578,.582,.477]}, {name:'Кирпич',c:[.401,.254,.221]},
 {name:'Сталь',c:[.294,.405,.430]}, {name:'Базальт',c:[.217,.228,.273]}
];
const gradeBook=[
 {n:'Старая плёнка',c:[1.14,1.055,.84],lift:.012,contrast:1.04,sat:.70},
 {n:'Холодная',c:[.77,1.04,1.23],lift:-.016,contrast:1.13,sat:.86},
 {n:'Тёплая лампа',c:[1.26,1.05,.72],lift:-.004,contrast:1.10,sat:1.10},
 {n:'Чёрно-белая',c:[1,1,1],lift:.007,contrast:1.19,sat:0.},
 {n:'Ржавый свет',c:[1.21,.88,.79],lift:-.023,contrast:1.18,sat:.87}
];
const actions=['Подъём решётки','Качающийся свет','Сдвиг ящика','Подъём воды','Отказ светильника'];
const kitForms=['арки','шлюзы','эстакады','пещерные своды','опоры','перекрытия','рёбра','фермы','террасы','обломки','пилоны','ливнёвки'];
const mixF=(a,b,t)=>a.map((v,i)=>lerp(v,b[i],t));
function mixAt(s,z){
 const p=s.knots;let i=0;
 while(i<p.length-2&&z>p[i+1].z)i++;
 const a=p[i],b=p[i+1],f=sm((z-a.z)/(b.z-a.z));
 return {x:lerp(a.x,b.x,f),y:lerp(a.y,b.y,f),w:lerp(a.w,b.w,f),i};
}
// Fixed-step simulation keyed to the film clock. Export and preview sample
// the same timeline; physics never depends on screen refresh speed.
const PH_DT=1/120;
function physicsSample(rows,t){
 const a=clamp(t/PH_DT,0,rows.length-1),i=Math.floor(a),f=a-i;
 return rows[i].map((v,k)=>lerp(v,rows[Math.min(i+1,rows.length-1)][k],f));
}
function makeObjectPhysics(s,when,level,edge){
 const r=rng(hash(s.seed+'@object-mass-9')),scale=s.physicsForce??1, sign=r()<.5?-1:1;
 const w1=.51+.10*r(),h1=.50+.12*r(),w2=.55+.08*r(),h2=.50+.16*r();
 const deck={x:sign*edge*.79,z:0};
 const floor=level, mass=[1.55,3.8];
 const A={x:sign*edge*.41,y:floor+h1*.5+.66,a:sign*.09,w:w1,h:h1,v:0,vy:0,spin:0,on:false};
 const B={x:sign*edge*.035,y:floor+h2*.5,a:0,w:w2,h:h2,v:0,vy:0,spin:0,on:true};
 const base=[{x:A.x,y:A.y,w:A.w,h:A.h,a:A.a},{x:B.x,y:B.y,w:B.w,h:B.h,a:B.a}];
 const state=[A,B],out=[],hits=[];let dropped=false, theta=.045*sign, omega=0, gate=0, vg=0;
 const span=1.34+.20*r(), N=Math.ceil(s.dur/PH_DT);
 function hhalf(o){return (Math.abs(Math.cos(o.a))*o.h+Math.abs(Math.sin(o.a))*o.w)*.5}
 function whalf(o){return (Math.abs(Math.cos(o.a))*o.w+Math.abs(Math.sin(o.a))*o.h)*.5}
 function hit(t,v,k){if(v>.44&&!hits.some(e=>e.kind===k&&Math.abs(e.t-t)<.12))hits.push({t,impulse:v,kind:k});}
 function floorTouch(o,t,id){
   const h=hhalf(o);
   if(o.y-h<=floor){
    o.y=floor+h;
    if(o.vy<0){const speed=-o.vy;hit(t,speed,'floor'+id);o.vy=speed>.71?speed*.23:0;}
    o.on=o.vy===0;
   }else o.on=false;
 }
 for(let i=0;i<=N;i++){
  const t=i*PH_DT,on=scale>0&&t>=when;
  if(on&&!dropped){dropped=true;A.v=(-sign)*(1.36+scale*.79);A.vy=.30;A.spin=sign*(.87+.53*scale);}
  if(on){
   // Damped, gravity-restored pendulum; gate is a spring-driven lift
   // constrained to its rails and upper/lower stops.
   const swing= t<when+.095 ? sign*(14+10*scale) : 0;
   omega+=(-9.81/span*Math.sin(theta)-.83*omega+swing)*PH_DT;theta+=omega*PH_DT;
   const target=3.10;
   vg+=(17*(target-gate)-6.3*vg)*PH_DT;gate+=vg*PH_DT;if(gate>=3.28){gate=3.28;vg=-Math.abs(vg)*.12;}
   state.forEach((o,j)=>{
    if(!o.on)o.vy-=9.81*PH_DT;
    else{o.v*=Math.exp(-2.12*PH_DT);o.spin*=Math.exp(-3.2*PH_DT);}
    o.x+=o.v*PH_DT;o.y+=o.vy*PH_DT;
    o.a+=o.spin*PH_DT;
    if(o.on&&Math.abs(o.spin)<.72){
      const flat=Math.round(o.a/(Math.PI*.5))*Math.PI*.5;
      o.a=lerp(o.a,flat,2.1*PH_DT);if(Math.abs(o.a-flat)<.001)o.a=flat;
    }
    floorTouch(o,t,j);
    const side=edge-whalf(o)-.025;
    if(Math.abs(o.x)>side){const v=Math.abs(o.v);o.x=clamp(o.x,-side,side);o.v=-Math.sign(o.x)*v*.22;hit(t,v,'wall'+j);}
   });
   // Two-body impulse across the aisle, with mass and restitution.
   const delta=B.x-A.x,n=delta>=0?1:-1,depth=whalf(A)+whalf(B)-Math.abs(delta);
   if(depth>0&&Math.abs(B.y-A.y)<hhalf(A)+hhalf(B)-.032){
     const u=1/mass[0],v=1/mass[1],dv=(B.v-A.v)*n;
     A.x-=n*depth*u/(u+v);B.x+=n*depth*v/(u+v);
     if(dv<0){
       const J=-(1+.24)*dv/(u+v);A.v-=J*u*n;B.v+=J*v*n;
       A.spin-=J*u*n*.66;B.spin+=J*v*n*.65;
       hit(t,J,'crate');
     }
   }
   for(const o of state){o.x=clamp(o.x,-edge+whalf(o)+.02,edge-whalf(o)-.02);floorTouch(o,t,0);}
  }
  out.push([A.x,A.y,A.a,B.x,B.y,B.a,theta,gate]);
 }
 return {rows:out,base,hits,span,deck,floor,trigger:when,edge};
}
function sceneMotion(s,t){
 if(!s.physics)return null;
 const q=s.ending==='loop'&&t>=s.breakAt?(t-s.breakAt)*.74:t;
 return physicsSample(s.physics.rows,q);
}
function buildMix(seed,format,pixel,photo,ending,prefs={}){
 const hashSeed=hash(seed+'@untemplated'),r=rng(hashSeed),pigment=rng(hash(seed+'@pigment'));
 const rawA=Number(prefs.a),rawB=Number(prefs.b);
 const pinnedA=Number.isInteger(rawA)&&rawA>=0&&rawA<kitMats.length,pinnedB=Number.isInteger(rawB)&&rawB>=0&&rawB<kitMats.length;
 let ia=pinnedA?rawA:Math.floor(pigment()*kitMats.length),ib=pinnedB?rawB:Math.floor(pigment()*kitMats.length);
 if(ia===ib){if(!pinnedB)ib=(ia+1+Math.floor(pigment()*(kitMats.length-1)))%kitMats.length;else if(!pinnedA)ia=(ib+1+Math.floor(pigment()*(kitMats.length-1)))%kitMats.length;}
 const ratio=clamp(Number.isFinite(Number(prefs.ratio))?Number(prefs.ratio)/100:.50,0,1);
 const finish=ending==='auto'?(r()<.50?'exit':'loop'):ending;
 const env=Math.floor(r()*3),lookIndex=Math.floor(r()*looks.length),drop=r()*.75-.34;
 const n=5+Math.floor(r()*4),knots=[],placements=[],solids=[];
 let x=(r()-.5)*3.1,y=(r()-.5)*1.6,z=-3;
 for(let k=0;k<n;k++){
  const w=2.2+r()*2.2;
  knots.push({x,y,z,w});
  if(k===n-1)break;
  const length=6+r()*7.8;
  const u=(r()-.50)*.70,sign=r()>.5?1:-1;
  x=clamp(x+u*length,-9.6,9.6);
  y=clamp(y+(r()-.5)*length*(.36+Math.abs(drop))+drop*.82,-4.5,6.8);
  z+=length;
 }
 const list=Array.from({length:kitForms.length},(_,i)=>i);
 // An empty graph becomes a route. Each node connection receives independent
 // structural, material and prop choices, with no imported level layouts.
 for(let k=0;k<knots.length-1;k++){
  const a=knots[k],b=knots[k+1],z0=lerp(a.z,b.z,.24+r()*.30),span=b.z-a.z,side=r()<.5?-1:1;
  const type=list.splice(Math.floor(r()*list.length),1)[0],secondary=Math.floor(r()*10);
  const localA=ratio===0?0:ratio===1?1:clamp(r()*.55+ratio-.275,0,1);
  placements.push({z:z0,span,type,secondary,side,ratio:localA,salt:Math.floor(r()*1e8),patch:r(),ruin:r(),water:r()<.38,angle:(r()-.5)*.24});
 }
 const finishInk = r();
 const film=rng(hash(seed+'@cinematography-7')),gPick=(v,limit)=>Number.isInteger(Number(v))&&Number(v)>=0&&Number(v)<limit?Number(v):Math.floor(film()*limit);
 const density=gPick(prefs.density,3),grade=gPick(prefs.grade,5);
 const strength=Number.isFinite(Number(prefs.gradeStrength))?clamp(Number(prefs.gradeStrength)/100,0,1):.65;
 const cinematography=Array.from({length:3},()=>({
  pitch:(film()-.50)*.29,yaw:(film()-.50)*.54,roll:(film()-.5)*.084,
  seat:(film()-.5)*1.13,height:.79+film()*1.08,lens:.76+film()*.98,
  style:Math.floor(film()*4),pace:.83+film()*.35,lookAside:(film()<.5?-1:1)
 }));
 const action=Math.floor(film()*actions.length), eventZ=lerp(knots[0].z+.93,knots.at(-1).z-.69,.51+film()*.081);
 const perAct=Array.from({length:3},()=>.68+film()*.54);
 const scale=[.53+film()*.49,.88+film()*.34,1.22+film()*.66];
 const s={seed,loc:13,physicsForce:Math.max(0,Math.min(1.7,Number.isFinite(Number(prefs.physics))?Number(prefs.physics):1)),format,pixel,photo,env,ending:finish,g:{name:'Модульная кассета',genre:'ХОРРОР',desc:'План собран из отдельных деталей.'},dur:15.5,
  worldJitter:r(),lookIndex,texture:looks[lookIndex],breakAt:12.91+r()*.43,evTime:7.8+r()*2.0,
  evt:['veil','thermal','echo','storm'][Math.floor(r()*4)],plot:Math.floor(r()*8),
  title:'Модульная кассета',sceneBuilt:false,knots,placements,density,grade,strength,cinematography,action,eventZ,perAct,scale,colors:[kitMats[ia].c,kitMats[ib].c],ia,ib,ratio,finishInk,
  finger:hash(knots.map(k=>[k.w,k.x,k.y,k.z].map(v=>Math.round(v*3)).join(',')).join('|')+'-'+placements.map(p=>p.type+'/'+p.secondary).join('|')),
  unique:placements.map(p=>p.type+'-'+p.secondary).join('.')+'/'+ia+'-'+ib+'/'+Math.round(ratio*100)+'/'+env+'/'+density+'/'+action};
 return s;
}
function buildKitMesh(s,geom){
 const {tri,quad,box,beam,lathe}=geom;
 const rand=rng(hash(s.seed+'@mix-details')),p=s.knots,zMin=p[0].z-5,zMax=p.at(-1).z+9;
 const steel=[.235,.255,.255], dark=[.105,.141,.156], lamp=[.71,.89,.82], rope=[.404,.351,.257], plant=[.101,.243,.180], rust=[.423,.254,.162];
 const weight=(c,k)=>c.map(x=>x*k);
 const mat=(ratio=s.ratio)=>mixF(...s.colors,ratio);
 function terrain(x,z){
  const n=mixAt(s,z),edge=clamp((Math.abs(x-n.x)-n.w*.47)/4.3,0,1);
  const relief=(s.worldJitter-.49)*4.3*Math.tanh((x-n.x)*.24)*(.57+.41*Math.sin(z*.21+s.worldJitter*7));
  return n.y-.065+edge*(relief+.75*Math.sin(x*.52+z*.18)+.58*Math.sin(z*.73+x*.18+s.worldJitter*4)+.44*Math.cos(x*.23-z*.36));
 }
 const zzStep=2.0;s.meshLights=[];
 for(let z=zMin;z<zMax;z+=zzStep)for(let x=-26;x<26;x+=2.2){
  const P=(x,z)=>[x,terrain(x,z),z], col=weight(mixF(mat(),[.188,.204,.186],.52),.57+rand()*.65);
  quad(P(x,z),P(x+2.2,z),P(x+2.2,z+zzStep),P(x,z+zzStep),col,3);
  if(rand()<.072&&Math.abs(x-mixAt(s,z).x)>4){
   lathe(x,terrain(x,z),z,[[0,.46+rand()],[.38,.74+rand()],[.2+rand(),.28+rand()*.5]],5,weight(col,1.08),2,rand()*PIfix(),.21);
  }
 }
 // Continuous walkable strip shares consecutive ports and exact elevation.
 for(let z=zMin;z<zMax;z+=.73){
  const n=mixAt(s,z),v=mixAt(s,z+.73),d=(.88+.12*Math.sin(z*.25))*n.w*.47,e=v.w*.46;
  const p1=[n.x-d,n.y+.043,z],p2=[n.x+d,n.y+.043,z],p3=[v.x+e,v.y+.043,z+.73],p4=[v.x-e,v.y+.043,z+.73];
  quad(p1,p2,p3,p4,weight(mixF(mat(),steel,.56),.81+.28*rand()),3);
  if(rand()<.34){
   const b=n.x+n.w*.50,h=n.y-.02;
   box(b,h,z,.112,.129,.73,weight(steel,1.25),2);
   if(rand()>.42)box(n.x-n.w*.5,h,z,.112,.129,.73,steel,2);
  }
 }
 for(const [index,d] of s.placements.entries()){
  const r=rng(d.salt),node=mixAt(s,d.z),mirror=d.side;
  const col=mat(d.ratio), c2=mixF(col,steel,.48),edge=Math.max(2.1,node.w*.65),width=.9+.45*r();
  const floor=(x,z)=>terrain(x,z);
  const block=(u,y,v,w,h,l,c=col,k=2,yaw=d.angle)=>box(node.x+u,node.y+y,d.z+v,w,h,l,c,k,yaw);
  const stick=(a,b,w,c=col,k=2)=>{const f=([x,y,z])=>[node.x+x,node.y+y,d.z+z];beam(f(a),f(b),w,c,k);};
  const tall=2.35+r()*2.66;
  const port=(v,scale=1)=>{
   const n=mixAt(s,d.z+v),off= n.x-node.x,w=(edge+.3)*scale,h=tall*scale;
   for (const sign of [-1,1]){
    let x=off+sign*w;
    block(x,h*.37,v,.43*scale,h*.74,.67*scale,c2);
    block(x,.13,v,.73*scale,.32,.82,col);
   }
   for(let j=0;j<9;j++){
    const a=P-j*P/9,b=P-(j+1)*P/9;
    const A=[off+Math.cos(a)*w,h*.72+Math.sin(a)*h*.29,v],B=[off+Math.cos(b)*w,h*.72+Math.sin(b)*h*.29,v];
    stick(A,B,.35*scale,weight(j%3?col:c2,1.02));
   }
  };
  switch(d.type){
   case 0:
    for(let i=0;i<Math.floor(2+r()*3);i++)port(i*1.35-1.10,1+.12*Math.sin(i));break;
   case 1:
    port(0,1.1);port(2.2,.92);
    for(const sign of [-1,1]){
     block(sign*(edge+.69),1.2,0,1.21,2.4,2.43,c2,2);
     for(let q=0;q<5;q++)block(sign*(edge+.69),.66+q*.17,-1.23,.73,.027,.039,dark,2);
    }break;
   case 2:
    for(let j=0;j<3;j++){
     const v=j*2.35-2.0,n=mixAt(s,d.z+v),off=n.x-node.x;
     for(const sign of [-1,1]) {
      block(off+sign*(edge+.44),1.62,v,.31,3.55,.37,c2);
      stick([off+sign*(edge+.55),1.12,v],[off+sign*(edge-.23),3.38,v],.17,col);
     }
     stick([off-edge-.64,3.47,v],[off+edge+.64,3.47,v],.39,steel);
    }break;
   case 3:
   case 9:
    for(let i=0;i<9;i++){
     const a0=(i/8)*P,nx=Math.cos(a0)*(edge+.80),hy=Math.sin(a0)*(tall+.1);
     if(d.type===9&&r()<.31)continue;
     const c=[node.x+nx,node.y+hy-.01,d.z+(r()-.5)*1.36],w=.35+r()*.41;
     lathe(c[0],c[1],c[2],[[0,w*.64],[w*.31,w],[w*.86,w*.53]],5,weight(col,.74+r()*.44),2,a0,.13);
     if(i!==8&&d.type===3)stick([nx,hy,0],[Math.cos(a0+P/8)*(edge+.8),Math.sin(a0+P/8)*(tall+.1),.01],w*.68,col);
    }
    for(let sign of [-1,1]){
     const x=node.x+sign*(edge+1.23),z=d.z-.35;lathe(x,floor(x,z),z,[[0,.87],[.88,1.13],[1.71,.70],[2.23,.2]],6,weight(col,.71),3,r()*P,.27);
    }break;
   case 4:
   case 10:
    for(let j=0;j<4;j++)for(const sign of [-1,1]){
     if((d.type===10&&j%2&&sign===mirror)||r()<.19)continue;
     const v=j*1.59-1.68,n=mixAt(s,d.z+v),x=n.x-node.x+sign*(edge+r()*1.14),
           h=1.94+r()*tall;
     block(x,h*.5,v,.42+width*.24,h,.53,weight(col,.9+r()*.22));
     block(x,h+.04,v,.74,.15,.65,c2);
     if(r()<.7)stick([x,h-.24,v],[x-sign*.54,h-.24,v+.45],.081,steel);
    }break;
   case 5:
   case 7:
    for(let j=0;j<4;j++){
     const v=(j-1)*1.65,n=mixAt(s,d.z+v),off=n.x-node.x;
     for(const sign of [-1,1])stick([off+sign*edge,0,v],[off+sign*edge,tall,v],.17,j%2?steel:col);
     stick([off-edge,tall,v],[off+edge,tall,v],.155,c2);
     if(d.type===5)block(off,tall+.13,v,edge*2+.38,.16,1.48,weight(col,.81),2);
     else {
      stick([off-edge,tall+.04,v],[off,tall+.73,v+.25],.14,col);
      stick([off,tall+.73,v+.25],[off+edge,tall+.04,v],.14,col);
     }
    }break;
   case 6:
    for(let j=0;j<4;j++){
     const v=j*1.36-1.61,n=mixAt(s,d.z+v);
     for(let k=0;k<8;k++){
      const a=k*P/8,b=(k+1)*P/8,w=edge+.3+Math.sin(j*.93)*.45;
      if(j%2&&k===1&&r()<.45)continue;
      stick([n.x-node.x+Math.cos(a)*w,Math.sin(a)*tall,v],[n.x-node.x+Math.cos(b)*w,Math.sin(b)*tall,v],.125+j*.022,j%2?steel:c2);
     }
    }break;
   case 8:
   case 11:
    for(let i=0;i<3;i++)for(const side of [-1,1]){
     const v=i*1.46-1.65,n=mixAt(s,d.z+v),x=n.x-node.x+side*(edge+.52),
       h=.35+i*.27+Math.abs(side-mirror)*.11;
     block(x,h*.5,v,1.25,h,1.50,c2);
     if(d.type===11){
      stick([x,.32,v-.7],[x,.32,v+.87],.27,rust);
      stick([x+side*.31,.53,v-.7],[x+side*.31,.53,v+.87],.22,steel);
     }
    }break;
  }
  // Composition: seed-driven scale and off-axis silhouette. Keep the centre
  // free for the camera, with one large foreground object at denser settings.
  if(s.density>0&&d.ruin>.25){
   const z=d.z-1.42+d.patch*1.69,n=mixAt(s,z),u=mirror*(n.w*.48+1.52+d.patch*.71);
   const x=n.x+u, y=terrain(x,z), big=s.scale[2]*s.perAct[Math.min(2,Math.floor(index*3/s.placements.length))];
   const form=(d.secondary+index)%3;
   if(form===0)box(x,y+big*.66,z,.98*big,1.31*big,1.08*big,weight(c2,.71),2,d.angle+.43);
   else if(form===1)stick([x-node.x,y-node.y,z-d.z],[x-node.x-mirror*.75,y-node.y+2.56*big,z-d.z+.47],.23*big,col,2);
   else box(x,y+.22*big,z,1.26*big,.46*big,2.38*big,weight(col,.74),2,d.angle+.85);
  }
  // Lighting is a second independent layer; place it on or beside the kit.
  if(d.patch>.26){
   const u=mirror*(edge+.24), hh=2.04+1.12*d.ruin, lightColor= d.patch>.63?[.96,.68,.38]:[.57,.82,.86];
   stick([u,.03,-.57],[u,hh,-.57],.082,steel);
   stick([u,hh,-.57],[u-mirror*.49,hh,-.57],.072,steel);
   block(u-mirror*.49,hh-.078,-.57,.35,.15,.29,dark);
   block(u-mirror*.49,hh-.154,-.57,.27,.030,.23,lightColor,4);
   s.meshLights.push({p:[node.x+u-mirror*.49,node.y+hh-.16,d.z-.57],c:lightColor});
  }
  // Prop recipe comes from an independent draw. Shape, repeats and
  // orientation change without disturbing the walking lane.
  for(let j=0;j<[1,4,8][s.density]+Math.floor(r()*2);j++){
   const z=d.z-3.15+j*(s.density===2?.82:1.34)+r()*.78,n=mixAt(s,z),sign=(j%3===0?-mirror:mirror);
   const x=n.x+sign*(n.w*.51+1.76+r()*(s.density===2?5:3.81)),y=floor(x,z),a=(r()-.5)*P,h=(.55+r()*1.12)*s.scale[j%3];
   const obj=(d.secondary+(r()<.30?Math.floor(r()*9):0))%10;
   if(obj===0||obj===6){
    for(let k=0;k<2+(obj===6?1:0);k++) {
     const f=(.86-k*.18)*h,xx=x+sign*k*.14;
     box(xx,y+.40*k+f*.23,z+(k%2)*.16,f,.49*f,.84*f,k%2?c2:col,2,a+k*.23);
     box(xx,y+.40*k+f*.39,z+(k%2)*.16,f*1.03,.051,.87*f,weight(rope,.76),1,a+k*.23);
    }
   }else if(obj===1||obj===5){
    const c=obj===5?rust:dark;
    lathe(x,y,z,[[0,h*.40],[.15,h*.48],[h*.90,h*.48],[h,h*.40]],8,c,2,a);
    lathe(x,y,z,[[.15,h*.51],[.23,h*.51],[.25,h*.48]],8,steel,2,a);
    lathe(x,y,z,[[h*.72,h*.51],[h*.79,h*.51],[h*.81,h*.48]],8,col,2,a);
   }else if(obj===2||obj===8){
    beam([x,y,z],[x+.09,y+h*2.1,z+.13],.19,col,2);
    beam([x+.09,y+h*2.1,z+.13],[x-sign*.43,y+h*2.1+.08,z+.13],.11,c2,2);
    box(x-sign*.43,y+h*2.1-.018,z+.13,.34,.15,.28,steel,2);
    box(x-sign*.43,y+h*2.1-.101,z+.13,.24,.028,.23,weight(lamp,.80+r()*.42),4);
   }else if(obj===3||obj===9){
    const radius=.52+r()*1.21;
    lathe(x,y,z,[[0,.15],[h*2.67,.048]],5,rope,1,a);
    for(let k=0;k<3;k++){
     const base=h*(.93+k*.45),w=radius*(1-k*.19);
     lathe(x,y,z,[[base,w],[base+.31,w*.66],[base+h*.97,.016]],5,weight(plant,.68+r()*.46),1,a+k*.47,.11);
    }
   }else{
    for(let k=0;k<5;k++){
     const w=.13+r()*.61,px=x+(r()-.5)*1.67,pz=z+(r()-.5)*1.35;
     lathe(px,floor(px,pz),pz,[[0,w*.59],[w*.24,w],[w*.52,w*.48]],6,weight(col,.55+r()*.65),2,a,.29);
    }
   }
  }
  if(d.water){
   const z=d.z+.34,u=mixAt(s,z), side=d.side;
   const a=u.x+side*(u.w*.48+.63),b=u.x+side*(u.w*.48+4.4+r()*2.0);
   const h=u.y+.013,v=.76+d.patch*1.95;
   quad([a,h,z-v],[b,h,z-v-.27],[b,h,z+v+.20],[a,h,z+v],mixF(c2,[.115,.282,.299],.45),7);
  }
 }
 const az=s.eventZ, ev=mixAt(s,az), level=ev.y, ex=ev.x, aw=Math.max(2.35,ev.w*.64), material=weight(mat(.62),.90);
 s.actionPivot=[ex,level+2.9,az];
 let ta=0,tb=12.4;
 for(let j=0;j<20;j++){const v=(ta+tb)*.5;if(cameraMix(s,v).at[2]<az)ta=v;else tb=v;}
 s.actionCross=(ta+tb)*.5;s.actionStart=s.actionCross-(s.action===0?2.45:1.75);
 const phZ=az-.66,phNode=mixAt(s,phZ);
 const stripAt=z=>{
   const e0=zMin+Math.floor((z-zMin)/.73)*.73,e1=e0+.73,r0=mixAt(s,e0),r1=mixAt(s,e1);
   return lerp(r0.y,r1.y,(z-e0)/.73)+.049;
 };
 const deckY=Math.max(stripAt(phZ-.022),stripAt(phZ+.445));
 s.physics=makeObjectPhysics(s,s.actionCross-2.55,deckY,Math.max(.69,phNode.w*.38));
 s.physics.center=phNode.x;s.physics.z=phZ;
 // Deck and the two moving meshes use the same height as the contact solver.
 // The original random structure is left untouched; no extra fixed map.
 const ph=s.physics;
 for(let j=0;j<2&&s.physicsForce>0;j++){
    const a=ph.base[j], xx=ph.center+a.x, mid=ph.z+.23, type=13+j;
    box(xx,a.y,mid,a.w,a.h,.42,j?rust:mixF(material,[.34,.213,.12],.55),type);
    for(const dir of [-1,1]){
      box(xx+dir*a.w*.31,a.y,mid-.225,.057,a.h*.94,.028,j?weight(steel,1.3):weight(rope,.76),type);
      box(xx,a.y+dir*a.h*.32,mid-.225,a.w*.93,.046,.026,j?steel:weight(rope,.93),type);
      box(xx,a.y+dir*a.h*.39,mid,.052,.045,.436,j?weight(rust,.69):weight(material,.79),type);
    }
    beam([xx-a.w*.27,a.y-a.h*.24,mid-.251],[xx+a.w*.27,a.y+a.h*.24,mid-.251],.032,j?dark:weight(material,.76),type);
 }
 if(s.physicsForce>0){
   const b=ph.base[0],x=ph.center+b.x,z=ph.z+.23,y=deckY+2.49;
   beam([x,y,z],[x,b.y+b.h*.49,z],.024,dark,16);
   box(x,y,z,.27,.11,.21,metalBracketColor(),2);
   function metalBracketColor(){return mixF(steel,material,.49);}
 }

 switch(s.action){
 case 0:
  for(const sign of [-1,1])box(ex+sign*aw,level+1.55,az,.23,3.10,.28,steel,2);
  box(ex,level+3.08,az,aw*2+.27,.25,.28,steel,2);
  for(let i=0;i<11;i++)box(ex,level+.26+i*.23,az+.06,aw*2-.14,.185,.10,material,8);
  break;
 case 1:
  stickMount();beam([ex,level+2.92,az],[ex,level+2.32,az],.041,dark,9);
  box(ex,level+2.29,az,.56,.14,.42,steel,9);
  box(ex,level+2.197,az,.42,.033,.31,[.91,.73,.45],12);
  break;
 case 2:
  break;
 case 3:
  quad([ex-aw-2.5,level-.60,az-3.5],[ex+aw+2.5,level-.60,az-3.5],[ex+aw+2.5,level-.60,az+4.0],[ex-aw-2.5,level-.60,az+4.0],mixF(material,[.11,.28,.30],.64),11);
  break;
 case 4:
  stickMount();
  box(ex,level+2.82,az,1.13,.14,.31,dark,2);
  box(ex,level+2.738,az,.92,.035,.23,[.87,.93,.69],12);
  break;
 }
 if(s.action!==1&&s.physicsForce>0){
   const q=s.physics, x=ex-.62, z=az-.16,y=level+3.09;
   s.actionPivot=[x,y,z];
   beam([ex-aw,y+.08,z],[ex+aw,y+.08,z],.085,steel,2);
   beam([x,y,z],[x,y-.81,z],.032,dark,9);
   box(x,y-.825,z,.43,.115,.31,steel,9);
   box(x,y-.893,z,.345,.033,.229,[.86,.71,.40],15);
 }
 function stickMount(){
  for(const sign of [-1,1])box(ex+sign*aw,level+1.54,az,.16,3.08,.17,material,2);
  beam([ex-aw,level+2.99,az],[ex+aw,level+2.99,az],.17,steel,2);
 }
 // End marker is constructed from the same raw struts and palette rather than a fixed level.
 const z=p.at(-1).z+1.38, n=mixAt(s,z),h=2.42+.55*s.finishInk, w=1.65+.54*s.finishInk;
 const col=mixF(mat(),steel,.31);
 for(const side of [-1,1]){
  box(n.x+side*w,n.y+h*.48,z,.29,h,.55,col,2);
  box(n.x+side*(w+.15),n.y+.16,z,.63,.36,.78,dark,2);
 }
 beam([n.x-w,n.y+h,z],[n.x+w,n.y+h,z],.23,col,2);
 if(s.ending==='exit')box(n.x,n.y+h*.46,z+.18,w*1.91,h*.86,.062,[.59,.78,.70],6);
 s.focus=[n.x,n.y+1.4,z+.14];s.localLight=[n.x-.12,n.y+h-.12,z-.61];s.sceneBuilt=true;
}
function PIfix(){return Math.PI;}
function cameraMix(s,t){
 if(s.ending==='loop'&&t>=s.breakAt)t=(t-s.breakAt)*.74;
 const L=s.ending==='loop'?s.breakAt-.12:14.19;
 const p=clamp((t-.18)/(L-.18),0,1);
 const first=s.cinematography[0],mid=s.cinematography[1],last=s.cinematography[2];
 const b=sm((p-.26)/.19),c=sm((p-.66)/.18);
 const pull=k=>lerp(lerp(first[k],mid[k],b),last[k],c);
 const q=clamp(p+(pull('pace')-1)*Math.sin(p*P)*.18,0,1);
 const z=lerp(s.knots[0].z+.93,s.knots.at(-1).z-.69,q), n=mixAt(s,z),ahead=mixAt(s,z+4.4);
 const breathe=Math.sin(t*5.40)*.037*Math.sin(p*P), drift=pull('seat')+breathe;
 const x=n.x+drift,y=n.y+pull('height')+breathe*.46, eye=[x,y,z];
 const parallel=lerp(first.lookAside,mid.lookAside,b);
 const reveal=sm((p-.36)/.12)*(1-sm((p-.55)/.13));
 const revealWeight=mid.style%2?.63:mid.style===2?1:.27;
 const rawDir=fUnit(fSub([ahead.x+pull('yaw')*4.3+parallel*reveal*revealWeight,ahead.y+pull('height')+pull('pitch')*3.4-.54*sm((p-.34)/.12)*(1-sm((p-.51)/.22))*(s.physicsForce>0?1:0),z+5.23],eye));
 const dir=rawDir,right0=fUnit(fCross([0,1,0],dir)),up0=fCross(dir,right0),roll=pull('roll');
 const right=right0.map((v,k)=>v*Math.cos(roll)+up0[k]*Math.sin(roll)),up=fCross(dir,right);
 return {at:eye,dir,right,up,lens:pull('lens')};
}
function scenePLY(s){
 const m=meshesFrontier(s), count=m.length/10;
 const header=new TextEncoder().encode('ply\nformat binary_little_endian 1.0\ncomment Night Cut modular geometry\nelement vertex '+count+'\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nelement face '+(count/3)+'\nproperty list uchar int vertex_indices\nend_header\n');
 const result=new Uint8Array(header.length+count*15+(count/3)*13);result.set(header);
 const d=new DataView(result.buffer);let p=header.length;
 for(let i=0;i<m.length;i+=10){
  d.setFloat32(p,m[i],true);d.setFloat32(p+4,-m[i+2],true);d.setFloat32(p+8,m[i+1],true);p+=12;
  for(let c=0;c<3;c++)result[p++]=Math.round(clamp(m[i+6+c],0,1)*255);
 }
 for(let at=0;at<count;at+=3){
  result[p++]=3;d.setUint32(p,at,true);d.setUint32(p+4,at+2,true);d.setUint32(p+8,at+1,true);p+=12;
 }
 return new Blob([result],{type:'application/octet-stream'});
}

function meshesFrontier(s){
 const r=rng(hash(s.seed+'layer-geometry-v5')),m=s.loc-10, o=[], pr=(x,k)=>x.map(c=>c*k);
 const b=(v,n,c,k)=>o.push(...v,...n,...c,k);
 function tri(a,v,w,c,k=0){
  const n=fUnit(fCross(fSub(v,a),fSub(w,a)));
  b(a,n,c,k);b(v,n,c,k);b(w,n,c,k);
 }
 function quad(a,v,w,q,c,k=0){tri(a,v,w,c,k);tri(a,w,q,c,k);}
 function box(x,y,z,w,h,d,c,k=0,yaw=0){
  const cs=Math.cos(yaw),sn=Math.sin(yaw);
  const a=[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]].map(([u,v,q])=>[x+u*w*.5*cs-q*d*.5*sn,y+v*h*.5,z+u*w*.5*sn+q*d*.5*cs]);
  for(const [p,n] of [[[0,1,2,3],.90],[[7,6,5,4],.81],[[0,3,7,4],.71],[[1,5,6,2],.80],[[3,2,6,7],1.11],[[0,4,5,1],.60]]){
   const f=p.map(i=>a[i]);quad(...f,pr(c,n),k);
  }
 }
 function beam(a,b,w,c,k=0){
  const d=fUnit(fSub(b,a)),u=fUnit(fCross(d,Math.abs(d[1])>.9?[0,0,1]:[0,1,0])),v=fCross(d,u);
  const pts=p=>[[-1,-1],[1,-1],[1,1],[-1,1]].map(([i,j])=>p.map((x,e)=>x+w*.5*(i*u[e]+j*v[e])));
  const x=pts(a),y=pts(b);
  for(let i=0;i<4;i++){const n=(i+1)%4;quad(x[i],x[n],y[n],y[i],pr(c,.80+i*.075),k);}
  quad(...x,c,k);quad(...y,c,k);
 }
 function lathe(x,y,z,rings,n,c,k=0,tilt=0,twist=0){
  const pts=rings.map(([hy,rad,dz=0],j)=>Array.from({length:n},(_,i)=>{
   const p=i/n*P*2+twist*j+tilt;
   return [x+rad*Math.sin(p)+dz,y+hy,z+rad*Math.cos(p)];
  }));
  for(let j=0;j<pts.length-1;j++){
   for(let i=0;i<n;i++){
    const q=(i+1)%n;quad(pts[j][i],pts[j][q],pts[j+1][q],pts[j+1][i],pr(c,.84+r()*.26),k);
   }
  }
 }
 if(s.loc===13){
  buildKitMesh(s,{tri,quad,box,beam,lathe});
  return new Float32Array(o);
 }
 const yFloor=(x,z)=>m===0?forestFloor(s,x,z):m===1?seaFloor(s,x,z):0;
 if(m<2){
  const wx=55,wz=90,dx=m===0?2.45:3.1,dz=m===0?2.45:3.1,col=m===0?[.171,.177,.145]:[.185,.280,.275];
  for(let z=-6;z<wz;z+=dz)for(let x=-wx;x<wx;x+=dx){
   const V=(x,z)=>[x,yFloor(x,z),z],col2=pr(col,.71+r()*.44);
   quad(V(x,z),V(x+dx,z),V(x+dx,z+dz),V(x,z+dz),col2,m===0?1:3);
  }
 }
 if(m===0){
  const pathX=z=>forestX(s,z);
  // Mud track as a continuous strip on a separate heightfield, with rails and hand-split ties.
  for(let z=-5;z<47;z+=.86){
   const a=pathX(z),b1=pathX(z+.86),w=1.36+.18*Math.sin(z*.7);
   const v=(x,z)=>[x,yFloor(x,z)+.047,z];
   quad(v(a-w,z),v(a+w,z),v(b1+w,z+.86),v(b1-w,z+.86),[.25,.236,.214],3);
  }
  for(let i=0;i<336;i++){
   const z=-3+r()*89,x=(r()-.5)*122,f=pathX(z),proximity=Math.abs(x-f);if(proximity<2.1||z>32&&z<41&&proximity<6)continue;
   const y=yFloor(x,z),h=4.8+r()*10.4,r0=.15+r()*.32,angle=r()*P,n=5+Math.floor(r()*2), col=i%8===0?[.119,.157,.141]:[.077,.113,.101];
   lathe(x,y,z,[[0,r0],[h*.47,r0*.62],[h*.90,r0*.22,h*.03]],5,[.119,.102,.083],1,angle);
   const radius=.75+r()*1.75;
   if(i%11===0){
    for(let k=0;k<4;k++){
      const side=k%2?1:-1,height=h*(.34+k*.11);
      beam([x,y+height,z],[x+side*(1.15+r()*2),y+height+.45+r()*1.4,z+.4+r()*.5],r0*.47,[.112,.105,.093],1);
    }
   }else for(let j=0;j<5;j++){
    const base=h*(.31+j*.113),w=radius*(1-j*.12), center=(r()-.5)*.49;
    lathe(x,y,z,[[base-.21,w*.69,center],[base,w,center],[base+h*.105,w*.53,center+.11],[base+h*.254,.02,center+.20]],n,pr(col,.86+r()*.35),1,angle+j*.41,.085);
   }
  }
  for(let i=0;i<104;i++){
   const z=r()*64,x=pathX(z)+(r()<.5?-1:1)*(1.60+r()*22),y=yFloor(x,z),w=.135+r()*.90;
   if(Math.abs(x-pathX(z))<2.0)continue;
   lathe(x,y,z,[[0,w*.71],[w*.32,w],[w*.51,w*.65]],5,[.227,.250,.240],1,r()*P,.27);
  }
  for(let side of [-1,1])for(let i=0;i<18;i++){
   const zz=5+i*1.6,x=pathX(zz)+side*(side>0?2.33:2.86),y=yFloor(x,zz),x2=pathX(zz+1.6)+side*(side>0?2.33:2.86),y2=yFloor(x2,zz+1.6);
   if(r()<.11)continue;
   beam([x,y,zz],[x+(r()-.5)*.18,y+.8+r()*.35,zz],.125,[.219,.168,.113],1);
   if(r()>.30)beam([x,y+.51,zz],[x2,y2+.47,zz+1.6],.081,[.246,.214,.159],1);
  }
  const x=pathX(39.1),y=yFloor(x,39.1);
  for(const side of [-1,1]){
   box(x+side*2.35,y+1.32,39.4,1.04,3.01,2.4,[.268,.294,.266],2);
   const pole=x+side*3.2;
   beam([pole,y,33.8],[pole,y+4.0,33.6],.146,[.145,.162,.148],2);
   beam([pole,y+4.0,33.6],[x+side*2.13,y+4.0,33.8],.12,[.144,.162,.149],2);
   box(x+side*2.13,y+3.92,33.8,.58,.21,.56,[.16,.183,.16],2);
   box(x+side*2.13,y+3.805,33.8,.45,.035,.43,side===1?[1,.665,.27]:[.57,.82,.74],4);
  }
  box(x,y+3.12,39.4,5.87,.71,2.40,[.293,.313,.281],2);
  box(x,y+1.35,40.52,3.7,2.77,.16,[.054,.067,.06],0);
  s.focus=[x,y+1.04,40.35];s.localLight=[x+2.10,y+3.76,33.72];s.exitDisplay={pos:s.focus,w:3.66,h:2.57};
 }else if(m===1){
  const floor=(x,z)=>seaFloor(s,x,z), hx=-.4+s.worldJitter*1.20;
  // A ribbed wreck pitched up to expose a cargo breach.
  const rings=[[12,.34,.2],[17,2.8,.30],[21,4.2,-.33],[28,4.63,-1.23],[34,4.35,-1.43],[38,3.43,-1.86],[44,.45,-2.62]];
  const hull=rings.map(([z,w,x],j)=>Array.from({length:15},(_,i)=>{
    const a=2*P*i/15+.20;return [hx+x+Math.cos(a)*w,floor(1,28)+.87+Math.sin(a)*w*.78+(z-17)*.082,z];
  }));
  for(let j=0;j<hull.length-1;j++){
   for(let i=0;i<15;i++){
    if((j===1||j===2)&&(i>=0&&i<=5)||j===3&&i>=1&&i<=2)continue;
    const k=(i+1)%15;quad(hull[j][i],hull[j+1][i],hull[j+1][k],hull[j][k],pr([.220,.328,.315],.65+r()*.52),2);
   }
   for(let i=0;i<15;i++){
    const k=(i+1)%15;beam(hull[j][i],hull[j][k],.144,[.270,.385,.335],2);
   }
  }
  for(let j=1;j<=4;j++){
   for(let i=0;i<15;i++)if(j<4&&(i===1||i===4))beam(hull[j][i],hull[j+1][i],.198,[.270,.30,.264],2);
  }
  const cy=floor(1,28)+1.4;
  for(let j=0;j<9;j++){
   const z=24+j*1.32,x=hx-2.20-(z-24)*.04;
   beam([x,cy+3.27,z],[x+.42+r()*.35,cy+4.7+r(),z+.32],.31,[.279,.353,.308],2);
  }
  box(hx-2.6,cy+4.12,29,2.53,2.02,6.2,[.22,.31,.29],2,-.08);
  const a=[hx-2.6,cy+4.7,31.0],b1=[hx-2.7,cy+7.82,32.1];
  beam(a,b1,.187,[.198,.309,.276],2);beam(b1,[hx-.51,cy+7.9,32.1],.110,[.198,.309,.276],2);
  for(let i=0;i<114;i++){
   const z=r()*58,x=(r()-.5)*80,y=floor(x,z);if(Math.abs(x-hx+1)<6.7&&z>13&&z<45)continue;
   const w=.21+r()*1.80;
   lathe(x,y,z,[[0,w*.65],[w*.29,w],[w*.49,w*.47]],5,[.196,.329,.301],3,r()*P,.23);
   for(let j=0;j<3;j++){
    const size=.6+r()*3.2,dx=(r()-.5)*1.2,dz=(r()-.5)*1.6;
    const top=[x+dx,y+size,z+dz],base=[x+dx*.17,y,z+dz*.22],mid=[x+dx+.10,y+size*.54,z+dz*.5];
    quad([base[0]-.054,base[1],base[2]],fV(mid[0]-.11,mid[1],mid[2]),top,fV(mid[0]+.13,mid[1],mid[2]),[.086,.278+r()*.07,.203],5);
   }
  }
  for(let i=0;i<24;i++){
   const z=10+r()*25,x=hx+3+r()*15,y=floor(x,z),w=.31+r()*1.4;
   if(z>16&&z<31&&x>hx+5&&x<hx+10)continue;
   box(x,y+w*.13,z,w,w*.23,w*.51,[.225,.266,.24],2,r()*P);
  }
  s.focus=[hx+.3,cy+.40,34.9];s.localLight=[hx+2.88,cy+3.65,31.45];s.exitDisplay={pos:s.focus,w:2.75,h:2.12};
 }else{
  const roof=4.7+s.worldJitter*.65;
  // Streets below are real empty depth, not a backdrop. Camera crosses a narrow bridge between roofs.
  box(1,roof-.6,4,12,1.10,23.8,[.211,.219,.225],3);
  box(1,roof-8.6,4,11.7,15.4,23.6,[.160,.176,.183],2);
  box(4.5,roof-.69,32,14.4,1.24,17.4,[.212,.225,.230],3);
  box(4.5,roof-7.9,32,14.2,14,17.1,[.16,.173,.181],2);
  box(2.56,roof-.22,19.7,2.88,.37,8.29,[.225,.253,.255],2,.11);
  for(let side of [-1,1]){
   const x0=2.56+side*1.32;
   for(let z=15.8;z<23.5;z+=.95){
    const x=x0+(z-19.7)*-.11;
    beam([x,roof,z],[x,roof+.93,z],.081,[.294,.346,.379],2);
    beam([x,roof+.90,z],[x-.104,roof+.90,z+.95],.068,[.302,.355,.388],2);
   }
   box(side*5.71+1,roof+.47,3.2,.23,.91,21.5,[.212,.230,.231],2);
  }
  for(let i=0;i<5;i++){
   const x=i%2===0?-2.59:4.54,z=-1.1+i*3.1;
   box(x,roof+.78,z,1.7,1.04,1.44,[.299,.333,.342],2,.045);
   for(let k=0;k<6;k++)box(x+(k-2.5)*.24,roof+.78,z-.735,.14,.53,.056,[.119,.160,.165],2);
  }
  const far=33;
  box(3.1,roof+2.55,far,7.07,5.1,3.8,[.244,.253,.251],2);
  box(3.1,roof+1.11,far-1.931,1.61,2.22,.06,[.054,.064,.066],0);
  box(3.1,roof+2.62,far-2.11,.87,.19,.52,[.65,.83,.88],4);
  box(3.1,roof+5.23,far,7.44,.27,4.18,[.253,.269,.274],2);
  for(let side of [-1,1]){
   for(let idx=0;idx<28;idx++){
    const z=-15+idx*3.65+r()*2.2,x=3.0+side*(12.3+r()*26),w=2.5+r()*4.6,d=2.3+r()*6.4,h=7+r()*28,y=-17;
    box(x,y+h/2,z,w,h,d,pr([.171,.189,.201],.75+r()*.51),2);
    box(x,y+h+.145,z,w*1.03,.29,d*1.03,[.213,.235,.245],2);
    for(let fl=1;fl<h/2.26;fl++){
     for(let q=1;q<5;q++){
      const warm=r()<.14,lit=warm?[.70,.47,.255]:r()<.18?[.278,.524,.546]:[.112,.163,.189],opacity=lit[0]>.25?4:0;
      const yy=y+fl*2.19,xf=x+(q/5-.48)*w;
      box(xf,yy,z-d*.505,w*.103,.715,.036,lit,opacity);
      const zf=z+(q/5-.48)*d;
      box(x-side*w*.505,yy,zf,.037,.77,d*.091,lit,opacity);
     }
    }
   }
  }
  for(let q=0;q<7;q++){
   const z=3+q*7.7;
   beam([-10.2,roof+11.7,z],[4.3,roof+10.7,z],.033,[.124,.137,.144],2);
   beam([4.3,roof+10.7,z],[15.2,roof+12.0,z+1],.034,[.121,.135,.142],2);
  }
  s.roof=roof;s.focus=[3.09,roof+1.11,far-1.995];s.localLight=[3.07,roof+2.60,far-2.64];s.exitDisplay={pos:s.focus,w:1.55,h:2.18};
 }
 if(s.ending==='exit'&&m===2){
  const p=s.exitDisplay.pos;
  const col=m===0?[.83,.72,.47]:m===1?[.34,.83,.76]:[.64,.85,.85];
  box(p[0],p[1],p[2]-.113,s.exitDisplay.w,s.exitDisplay.h,.037,col,6,m===1?.16:0);
 }
 s.sceneBuilt=true;
 return new Float32Array(o);
}
function forestX(s,z){return Math.sin(z*.102+s.worldJitter*.71)*3.16+.25*Math.sin(z*.28);}
function forestFloor(s,x,z){
 const off=x-forestX(s,z);
 return -.052*z+.48*Math.sin(z*.20)+Math.min(1.7,Math.abs(off)*.15)*(Math.sin(x*.35+z*.09)*.59+.40*Math.sin(z*.47+x*.18));
}
function seaFloor(s,x,z){return -.102*z-3.40+.40*Math.sin(x*.41+z*.14)+.51*Math.sin(z*.29+x*.18+s.worldJitter);}
function buildFrontier(seed,loc,format,pixel,photo,ending){
 const q=rng(hash(seed+'@terrain')),worldJitter=q(),profile=Math.floor(q()*looks.length),when=12.92+q()*.4;
 const finish=ending==='auto'?(q()>.53?'exit':'loop'):ending;
 return {seed,loc,format,pixel,photo,ending:finish,g:frontiers[loc-10],dur:15.5,worldJitter,lookIndex:profile,texture:looks[profile],breakAt:when,
 evTime:7.7+q()*2.1,evt:['veil','thermal','echo','storm'][Math.floor(q()*4)],plot:Math.floor(q()*8),
 title:frontiers[loc-10].name,finger:hash('terrain:'+seed),unique:'terrain/'+loc+'/'+seed,sceneBuilt:false};
}
function cameraFront(s,t){
 if(s.loc===13)return cameraMix(s,t);
 if(s.ending==='loop'&&t>=s.breakAt)t=(t-s.breakAt)*.74;
 const limit=s.ending==='loop'?s.breakAt-.16:14.19;
 const p=clamp((t-.38)/(limit-.38),0,1);
 const zc=(s.loc===10?1.26: s.loc===11?-1.48:-3.51);
 let z=zc+(s.loc===10?34.2:s.loc===11?32.8:32.7)*(.60*p+.40*sm(p));
 const wave=Math.sin(p*P), q=p*p;
 let x=0,y=0,to;
 if(s.loc===10){
  x=forestX(s,z)+.09*Math.sin(t*5.9);y=forestFloor(s,x,z)+1.52+.031*Math.sin(t*8);
  const a=forestX(s,z+6.6);
  to=[lerp(a,forestX(s,39.1),q*.61),y+.30+.13*Math.sin(t*.68),z+8.8];
 }else if(s.loc===11){
  x=lerp(11.9,5.1,q)+Math.sin(z*.134+s.worldJitter)*wave*1.4;
  y=lerp(7.5,-1.3,sm(p))+.11*Math.sin(t*1.4);
  to=[lerp(.4,-1.3,q),lerp(1.23,-4.0,p),Math.max(z+10.7,19.1+p*17.6)];
 }else{
  x=1.02+2.35*sm((z-4.0)/13.2)-.75*sm((z-18.1)/5.65)+.39*sm((z-24.66)/6.7);
  y=(s.roof??5.1)+1.52+.03*Math.sin(t*9.1);
  to=[x+.21+1.72*Math.sin(p*P*1.76)*(1-sm((p-.75)/.22)),y-.13-.98*sm((z-14.4)/2)* (1-sm((z-20.38)/2.58)),z+7.0];
 }
 const at=[x,y,z],dir=fUnit(fSub(to,at)),right=fUnit(fCross([0,1,0],dir)),up=fCross(dir,right);
 return {at,dir,right,up};
}

let fwCache=null;
function setupFront(){
 const screen=document.createElement('canvas'), gl=screen.getContext('webgl',{antialias:false,preserveDrawingBuffer:true,alpha:false,depth:true,failIfMajorPerformanceCaveat:false});
 if(!gl)return null;
 const prog=(v,f)=>{
  const compile=(which,s)=>{const a=gl.createShader(which);gl.shaderSource(a,s);gl.compileShader(a);if(!gl.getShaderParameter(a,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(a));return a;};
  const p=gl.createProgram();gl.attachShader(p,compile(gl.VERTEX_SHADER,v));gl.attachShader(p,compile(gl.FRAGMENT_SHADER,f));gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(p));
  return p;
 };
 const ps=prog(`
 attribute vec2 p;
 varying vec2 uv;
 void main(){uv=p;gl_Position=vec4(p,.998,1.);}
 `,`
 precision mediump float;
 varying vec2 uv;
 uniform vec3 dir,right,up;
 uniform vec3 haze,sky,lamp;
 uniform vec2 projection;
 uniform float env,tm,gradeLift,gradeContrast,gradeSat,skyk,bmode,bamt;
 uniform vec4 sunv;uniform vec3 suncol;
 uniform vec3 gradeTone;
 float rnd(vec2 p){return fract(sin(dot(mod(p,256.),vec2(12.9898,78.233)))*4375.85);}
 void main(){
  vec3 ray=normalize(dir+right*uv.x/projection.x+up*uv.y/projection.y);
  float ht=ray.y;
  float n=rnd(floor(vec2(ray.x+ray.z*.28,ht)*392.));
  float cloud=.61+.17*sin(ray.x*5.7+ray.z*.7+tm*.018)*sin(ray.y*11.3+ray.z*3.1)+.09*sin(ray.x*18.+ray.y*21.);
  vec3 col=mix(haze,sky,smoothstep(-.075,.86,ht)*.82);
  if(skyk>.5){
   vec3 sd=normalize(sunv.xyz);float h=max(ht,0.);
   col=mix(haze,sky,pow(smoothstep(0.,.85,h),.55));
   float sdot=max(0.,dot(ray,sd));
   col+=suncol*sunv.w*(pow(sdot,6.)*.22+pow(sdot,48.)*.5+pow(sdot,700.)*2.4);
   col=mix(col,haze,exp(-max(ht,0.)*9.)*.5);
   col*=.94+.1*cloud*smoothstep(.0,.5,ht);
   if(ht<0.)col=haze;
   if(bmode>2.5)col=mix(col,vec3(.008,.009,.012),smoothstep(.7,1.,bamt));else if(bmode>.5)col=mix(col,col*.5+vec3(.01),smoothstep(.6,1.,bamt));
  }else if(env<.5){
   float moon=max(0.,dot(ray,normalize(vec3(-.25,.25,.91))));
   col=col*(.69+.38*cloud)+pow(moon,21.)*.12*lamp;
   if(moon>.9986)col=mix(col,lamp,.84);
  }else if(env<1.5){
   float beams=pow(max(0.,sin(ray.x*18.+ray.y*3.+tm*.22)),6.)*.185*smoothstep(-.32,.68,ht);
   col=col*(.82+.31*cloud)+lamp*(beams+.16*max(ht,0.));
  }else{
   col*=.59+cloud*.49;
   col+=lamp*max(0.,.19-abs(ray.y+.07)*.39)*.26;
  }
  float lum=dot(col,vec3(.2126,.7152,.0722));
  col=mix(vec3(lum),col,gradeSat)*gradeTone;
  col=max(vec3(.006),(col-.17)*gradeContrast+.17+gradeLift);
  gl_FragColor=vec4(col+(n-.5)*.032,1.);
 }`);
 const PMV=`
 attribute vec3 p,n,base,bary;
 attribute float mat;
 uniform vec3 eye,dir,right,up,pivot;
 uniform vec4 hullc;uniform float hullm;
 varying vec3 bc;
 uniform vec2 projection;
 uniform float act,tm,zs;
 uniform vec3 cratePivotA,cratePivotB,crateMoveA,crateMoveB;
 uniform float gate,pendulum,release;
 varying vec3 wp,wn,paint;
 varying float mt,d;
 void main(){
  vec3 vertex=p,normal=n;vertex.z+=zs;
  if(mat>12.5&&mat<14.5){
   vec3 core=mat<13.5?cratePivotA:cratePivotB,mot=mat<13.5?crateMoveA:crateMoveB;
   float po=cos(mot.z),si=sin(mot.z);
   mat2 rot=mat2(po,si,-si,po);
   vertex.xy=core.xy+mot.xy+rot*(vertex.xy-core.xy);normal.xy=rot*normal.xy;
  }
  if(mat>7.5&&mat<8.5)vertex.y+=gate;
  if(mat>15.5)vertex.y=mix(vertex.y,cratePivotA.y+1.12,release);
  if((mat>8.5&&mat<9.5)||(mat>14.5&&mat<15.5)||(mat>11.5&&mat<12.5&&pivot.y-p.y>.36)){
   vec2 xy=vertex.xy-pivot.xy;float co=cos(pendulum),si=sin(pendulum);mat2 rot=mat2(co,si,-si,co);
   vertex.xy=pivot.xy+rot*xy;normal.xy=rot*normal.xy;
  }
  if(mat>9.5&&mat<10.5){vertex.x-=2.0*act;vertex.y+=sin(act*3.14159)*.10;}
  if(mat>10.5&&mat<11.5)vertex.y+=.67*act;
  vec3 q=vertex-eye;d=dot(q,dir);wp=vertex;wn=normal;paint=base;mt=mat;bc=bary;
  if(hullm>.5){vec3 dv=normalize(vertex-hullc.xyz);vec3 v2=vertex+dv*(.011*d+.02);vec3 q2=v2-eye;float d2=dot(q2,dir);float nd=(d*1.003-.236)/d+.00045;gl_Position=vec4(dot(q2,right)*projection.x,dot(q2,up)*projection.y,nd*d2,d2);}
  else gl_Position=vec4(dot(q,right)*projection.x,dot(q,up)*projection.y,(d*1.003-.236)-(mat>20.5&&mat<21.5?.0016*d:0.),d);
 }`;
 const PMF=`
 precision highp float;
 varying vec3 wp,wn,paint,bc;
 varying float mt,d;
 uniform vec3 eye,dir,haze,fill,spot,local,localColor;
 uniform float density,env,tm,finish,act,gradeLift,gradeContrast,gradeSat,release,addk,tex,bmode,bamt,bth,zax,hullm;
 uniform float ptex,pulse;uniform sampler2D tF,tC,tL,tR,tG;uniform vec4 tsF,tsC,tsL,tsR,tsG;vec4 gF,gC,gL,gR,gG;
 float h3(vec3 p){p=fract(p*.1031);p+=dot(p,p.yzx+33.33);return fract((p.x+p.y)*p.z);}
 float vn(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z);}
 float fb3(vec3 p){return .55*vn(p)+.3*vn(p*2.1+7.3)+.15*vn(p*4.3+3.1);}
 vec2 uvOf(vec3 p,vec3 n){vec3 a=abs(n);return a.y>.6?p.xz:(a.x>a.z?vec2(p.z,p.y):vec2(p.x,p.y));}
 void surface(float c,vec3 p,vec3 n,out vec3 alb,out vec4 mc,out float h,out float wet,out float refl){
  alb=vec3(1.);mc=vec4(0.);h=0.;wet=0.;refl=0.;
  vec2 uv=uvOf(p,n);
  float big=fb3(p*.9),mid=fb3(p*3.3+11.),fn=vn(p*38.);
  if(c>19.5){ // v53: текстуры плоскостей из фото (сцена по фото); поверх — процедурная мелочь
   vec4 tc=c<20.5?gF:(c<21.5?gC:(c<22.5?gL:(c<23.5?gR:gG)));
   float dl=dot(tc.rgb,vec3(.33));alb=tc.rgb*2.*(.9+.2*fn)*(.94+.1*mid);h=(dl-.5)*.03+fn*.004;
  }else if(c<.5){
   vec2 b=uv/vec2(.24,.075);float row=floor(b.y);b.x+=mod(row,2.)*.5;vec2 f=fract(b);
   float mort=min(1.,step(f.x,.05)+step(f.y,.11));float tint=h3(vec3(floor(b.x),row,2.));
   alb=vec3(mix(.6,1.2,tint))*vec3(1.,.96+.08*tint,.92)*(1.-.5*mort)*(.72+.5*mid);
   float cr=abs(vn(vec3(uv*5.5,p.y*.4))-.5);alb*=1.-.55*smoothstep(.035,.0,cr);
   float st=fb3(vec3(uv.x*1.4,uv.y*.08,3.));alb*=1.-.4*smoothstep(.4,.85,st);
   h=(1.-mort)*.014+tint*.004;
  }else if(c<1.5){
   vec2 g=fract(uv/vec2(2.4,2.0));float seam=min(1.,step(g.x,.012)+step(g.y,.014));
   alb=vec3(.62+.6*big)*(.82+.3*fn)*(1.-.45*seam);
   float cr=abs(vn(vec3(uv*3.2,p.y*.3+2.))-.5);alb*=1.-.5*smoothstep(.03,.0,cr);
   float st=fb3(vec3(uv.x*.9,uv.y*.07,9.));alb*=1.-.4*smoothstep(.42,.85,st);
   h=fn*.008-seam*.01;
  }else if(c<2.5){
   float m=smoothstep(.46,.68,fb3(p*vec3(2.,1.2,2.)+5.))*(.45+.55*(1.-smoothstep(0.,2.5,p.y)*.5));
   alb=vec3(.78+.4*fn);mc=vec4(.40,.19,.08,m*.8);h=m*.012+fn*.004;refl=.1*(1.-m);
  }else if(c<3.5){
   float sp=step(.84,h3(floor(p*62.)));alb=vec3(.68+.5*fn)*(.72+.5*mid)+vec3(sp*.2);
   float cr=abs(vn(vec3(p.xz*1.3,1.))-.5);alb*=1.-.5*smoothstep(.03,.0,cr);
   float pud=n.y>.8?smoothstep(.57,.66,fb3(vec3(p.x*.3,0.,p.z*.3))):0.;wet=pud;
   alb*=1.-.45*pud;refl=.07+.55*pud;h=fn*.012*(1.-pud);
  }else if(c<4.5){
   float r=vn(vec3((p.x+p.z)*11.,p.y*.9,(p.x-p.z)*11.));float r2=vn(vec3(p.x*30.,p.y*3.5,p.z*30.));
   alb=vec3(.35+1.0*r)*(.7+.5*r2);float ms=smoothstep(.55,.8,fb3(p*1.7))*(.5+.5*n.x);mc=vec4(.1,.18,.07,ms*.55);h=r*.05+r2*.012;
  }else if(c<5.5){
   float g=n.y>.6?vn(vec3(p.x*34.,p.y*34.,p.z*1.6)):vn(vec3(p.x*28.,p.y*1.4,p.z*28.));
   float seam=n.y>.6?step(fract(p.z/.26),.07):0.;float kn=smoothstep(.93,.99,vn(p*vec3(3.,3.,.9)));
   alb=vec3(.4+.95*g)*(.78+.4*mid)*(1.-.55*seam)*(1.-.4*kn);h=g*.012-seam*.012;
  }else if(c<6.5){
   float lf=vn(p*13.)*.6+vn(p*29.)*.4;alb=vec3(.45+1.15*lf)*(.78+.45*mid);mc=vec4(.35,.4,.12,smoothstep(1.4,6.,p.y)*.14);h=lf*.05;
  }else if(c<7.5){
   float dr=smoothstep(.65,.05,p.y)*(.45+.55*fn);alb=vec3(.9+.2*fn)*(1.-dr*.6);refl=.3;mc=vec4(.3,.16,.08,dr*.12);
  }else if(c<8.5){
   alb=vec3(1.);refl=.75;
  }else if(c<9.5){
   alb=vec3(.58+.75*big)*(.78+.4*mid)*(.9+.2*fn);float li=smoothstep(.55,.75,fb3(p*5.+3.));mc=vec4(.17,.22,.11,li*.5);
   float cr=abs(vn(vec3(uv*4.,1.))-.5);alb*=1.-.5*smoothstep(.03,.0,cr);h=fn*.012+mid*.01;
  }else if(c<10.5){
   float gr=vn(p*vec3(26.,4.,26.));alb=vec3(.5+1.0*gr)*(.72+.5*mid);mc=vec4(.3,.24,.12,smoothstep(.6,.85,fb3(p*vec3(.7,0.,.7)))*.4);h=gr*.025;
  }else{
   vec2 g=fract(uv/.62);float seam=min(1.,step(g.x,.025)+step(g.y,.025));float tn=h3(vec3(floor(uv/.62),4.));
   alb=vec3(mix(.7,1.2,tn))*(.8+.35*fn)*(1.-.55*seam)*(.75+.5*mid);float cr=abs(vn(vec3(uv*2.7,5.))-.5);alb*=1.-.5*smoothstep(.03,.0,cr);h=-seam*.012+fn*.006;
  }
 }
 #ifdef DER
 vec3 gridc(vec2 g,float z){
  vec2 w1=max(fwidth(g),vec2(1e-4)),a1=abs(fract(g-.5)-.5)/w1;float l1=1.-min(min(a1.x,a1.y),1.);
  vec2 g2=g/10.,w2=max(fwidth(g2),vec2(1e-4)),a2=abs(fract(g2-.5)-.5)/w2;float l2=1.-min(min(a2.x,a2.y),1.);
  float ax=1.-min(abs(g.y-zax)/max(fwidth(g.y),1e-4)*.35,1.),ay=1.-min(abs(g.x)/max(fwidth(g.x),1e-4)*.35,1.);
  vec3 c=vec3(.2,.21,.235)*l1*.55+vec3(.34,.35,.39)*l2*.8;c=mix(c,vec3(1.,.2,.15)*1.8,ax);c=mix(c,vec3(.55,.95,.22)*1.7,ay);
  return c*exp(-z*.03);
 }
 #endif
 uniform vec3 gradeTone;
 float rnd(vec3 p){return fract(sin(dot(mod(p,128.),vec3(12.9898,71.517,35.765)))*4375.85);}
 void main(){
  vec3 n=normalize(wn);float z=length(wp-eye),world=0.;
  if(hullm>.5){gl_FragColor=vec4(1.,.46,0.,1.);return;}
  if(mt>20.5&&mt<21.5){if(bmode<.5)discard;gl_FragColor=vec4(paint*exp(-z*.018)*smoothstep(0.,.07,bamt*1.3-z/64.),1.);return;}
  if(mt>19.5&&mt<29.5){gl_FragColor=vec4(paint*exp(-z*density*.8)*addk,1.);return;}
  float t=rnd(floor(wp*16.));float t2=rnd(floor(wp*1.82));float fine=.82+.17*t+.16*t2;
  float re=abs(dot(n,normalize(vec3(-.45,.81,.45))));
  vec3 beam=normalize(wp-eye);
  float aiming=dot(beam,dir);
  float localRange=length(wp-local);
  float localGlow=1./(1.+localRange*localRange*.22);
  float torch=smoothstep(.86,.989,aiming)*1.0/(1.+z*.052+z*z*.0073);
  float horizon=1.;
  vec3 pix=paint*fine;
  if(mt>.5&&mt<1.5)pix*=.88+.12*sin((wp.x+wp.z)*1.77+wp.y*.16)*cos(wp.y*.83);
  if(mt>1.5&&mt<2.5){
   vec3 grid=abs(fract(wp*1.71)-.5);
   float gr=min(max(grid.x,grid.y),max(grid.z,grid.y));pix*=.93+gr*.20;
  }
  if(mt>2.5&&mt<3.5){
   pix*=.85+.22*sin(wp.x*.31+wp.z*.25)+.12*sin(wp.x*1.46-wp.z*1.03);
   if(env>1.5){
    float wet=pow(max(0.,sin(wp.x*.64+wp.z*.27)*cos(wp.z*.67)),1.6);
    pix=mix(pix,haze+localColor*.11,wet*.44);
    pix+=localColor*localGlow*.14*wet;
   }
  }
  if(mt>4.5&&mt<29.5)pix*=.86+sin(wp.y*2.+wp.z*.27)*.11;
  vec3 nn=n;float refl=0.,wetm=0.;
  if(ptex>.5){gF=texture2D(tF,wp.xz/tsF.xy+tsF.zw);gC=texture2D(tC,wp.xz/tsC.xy+tsC.zw);gL=texture2D(tL,vec2(wp.z/tsL.x,wp.y/tsL.y)+tsL.zw);gR=texture2D(tR,vec2(wp.z/tsR.x,wp.y/tsR.y)+tsR.zw);gG=texture2D(tG,vec2(wp.z/tsG.x,wp.y/tsG.y)+tsG.zw);}
  bool useTex=tex>.5&&(tex<1.5?true:mt<.5);
  if(useTex){
   float cls=mt>29.5?mt-30.:(mt<.5?1.:(mt<1.5?10.:(mt<2.5?11.:3.)));
   if(mt>3.5&&mt<29.5)cls=-1.;
   if(cls>-.5){
    vec3 alb;vec4 mc;float h,wet,rf;surface(cls,wp,n,alb,mc,h,wet,rf);
    pix=mix(paint*alb*.95,paint*mc.rgb*2.2,mc.a);refl=rf;wetm=wet;
    #ifdef DER
    vec3 dpx=dFdx(wp),dpy=dFdy(wp);float dhx=dFdx(h),dhy=dFdy(h);vec3 r1=cross(dpy,n),r2=cross(n,dpx);float det=dot(dpx,r1);
    vec3 sg=sign(det)*(dhx*r1+dhy*r2);nn=normalize(abs(det)*n-sg*1.0);
    float rel=(dot(nn,normalize(vec3(-.45,.81,.45)))-dot(n,normalize(vec3(-.45,.81,.45))))+.7*(dot(nn,-beam)-dot(n,-beam));
    pix*=1.+clamp(rel,-.5,.5)*1.5;
    #endif
    pix*=.82+.18*smoothstep(-.02,.02,h);
   }
  }
  re=abs(dot(nn,normalize(vec3(-.45,.81,.45))));
  vec3 col=pix*(fill*(.61+re*.46)+torch*spot*1.57)+pix*localColor*localGlow*1.77;
  if(env>.5&&env<1.5){
   float caustic=pow(max(0.,sin(wp.x*1.75+sin(wp.z*.83)+tm*.60)*sin(wp.z*1.77+wp.y*.45+tm*.88)),2.8);
   col+=col*(caustic*.22+.030)*min(1.,.50+re*.66);
  }
  if(mt>3.5&&mt<4.5)col=paint*(.91+.056*sin(tm*6.7+wp.x*.86))*(ptex>.5?1.+.35*(pulse-1.):1.);
  if(ptex>.5&&mt>53.5&&mt<54.5)col=gG.rgb*paint*(1.+.4*(pulse-1.));
  if(mt>5.5&&mt<6.5){if(finish<.015)discard;col=mix(col,paint*(.76+.21*fine),finish);}
  if((mt>6.5&&mt<7.5)||(mt>10.5&&mt<11.5)){float water=sin(wp.x*3.1+wp.z*2.7+tm*2.4)*sin(wp.z*1.9-tm*1.31);col=mix(col,haze*.6+vec3(.024,.12,.14),.44)+max(0.,water)*vec3(.022,.058,.071)*pow(1.-abs(n.y*beam.y),2.);col+=localColor*localGlow*.18;}
  if(mt>15.5&&release>.98)discard;
  if((mt>11.5&&mt<12.5)||(mt>14.5&&mt<15.5))col=paint*(1.04-act*.42)*(0.88+.12*sin(tm*5.4));
  if(useTex&&refl>.001){float fr=pow(1.-abs(dot(n,-beam)),3.);col+=haze*(.18+.9*fr)*refl*(.4+wetm*.6)+paint*wetm*.55;}
  float fog=1.-exp(-z*density);
  col=mix(col,haze,fog);
  float v=dot(col,vec3(.2126,.7152,.0722));
  col=mix(vec3(v),col,gradeSat)*gradeTone;
  col=max(vec3(.006),(col-.17)*gradeContrast+.17+gradeLift);
  #ifdef DER
  if(bmode>.5){
   float wm=smoothstep(0.,.07,bamt*1.3-z/64.);
   if(wm>.001){
    vec3 w3=max(fwidth(bc),vec3(1e-4));vec3 e3=smoothstep(vec3(0.),w3*bth,bc);float ef=1.-min(e3.x,min(e3.y,e3.z));
    float fogb=exp(-z*.022);
    bool gnd=n.y>.8&&wp.y<.6;
    vec3 gcol=gnd?gridc(wp.xz,z):vec3(0.);
    if(bmode>3.5){gl_FragColor=vec4((gnd?gcol*.5:vec3(.5,.72,.95)*ef*fogb*.34)*wm,1.);return;}
    float lam=.5+.5*dot(nn,normalize(vec3(.3,.8,.5)));
    float lp=dot(paint,vec3(.2126,.7152,.0722));
    vec3 o;
    if(bmode<1.5){
     vec3 solid=(vec3(.075,.08,.092)+vec3(.27)*lam*lam)*(.45+.8*clamp(lp,0.,1.));
     vec3 wc=vec3(.74,.8,.88)*fogb*.8;
     o=gnd?mix(solid*.6,vec3(0.),.0)+gcol:mix(solid,wc,ef*.9);
    }else if(bmode<2.5){
     o=col*.2+vec3(.004);
    }else{
     o=gnd?gcol*1.3+vec3(.008):vec3(.84,.9,.96)*ef*fogb*1.25+vec3(.006);
    }
    col=mix(col,o,wm);
   }
  }
  #endif
  gl_FragColor=vec4(col,1.);
 }`;
 const der=!!gl.getExtension('OES_standard_derivatives');
 let pm;try{pm=prog(PMV,(der?'#extension GL_OES_standard_derivatives : enable\n#define DER 1\n':'')+PMF);}catch(e){pm=prog(PMV,PMF);}
 const v=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,v);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,-1,1,1,-1,1]),gl.STATIC_DRAW);
 return {screen,gl,ps,pm,skyBuf:v,mesh:null,tape:null,meshLen:0,der};
}
let HBL={mode:0,amt:0},HK=0;
function drawFront(s,t){
 if(fwCache===null){try{fwCache=setupFront()||false;}catch(e){console.error('World renderer:',e.message);fwCache=false;}}
 if(!fwCache){drawFrontFallback(s,t);return;}
 const {screen,gl,ps,pm,skyBuf}=fwCache,W=s.format?216:360,H=s.format?384:203;
 if(screen.width!==W||screen.height!==H){screen.width=W;screen.height=H;}
 gl.viewport(0,0,W,H);
 if(fwCache.tape!==s){
  if(fwCache.mesh)gl.deleteBuffer(fwCache.mesh);
  const verts=meshesFrontier(s);
  fwCache.mesh=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,fwCache.mesh);gl.bufferData(gl.ARRAY_BUFFER,verts,gl.STATIC_DRAW);
  fwCache.tape=s;fwCache.meshLen=verts.length/10;
  if(fwCache.bary)gl.deleteBuffer(fwCache.bary);{const nv=fwCache.meshLen,bb=new Float32Array(nv*3);for(let i=0;i<nv;i++)bb[i*3+i%3]=1;fwCache.bary=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,fwCache.bary);gl.bufferData(gl.ARRAY_BUFFER,bb,gl.STATIC_DRAW);}
 }
 const [w,h]=[out.width,out.height];
 const env=s.loc===13?s.env:s.loc-10, camera=cameraFront(s,t),{at,dir,right,up}=camera, p=s.texture;
 const wrap=s.ending==='loop'&&t>=s.breakAt;
 const pressure=sm((t-s.evTime)/2.9)*(1-sm((t-s.evTime-3.1)/3));
 const spill=s.ending==='exit'?sm((t-11.49)/2.03):0;
 const flash=env===2? .16*Math.exp(-28*(t-s.evTime-.26)**2)+.18*Math.exp(-38*(t-s.evTime-1.42)**2):0;
 const fog0=[[.157,.205,.207],[.073,.245,.276],[.165,.196,.231]][env];
 const sk0=[[.077,.129,.182],[.036,.192,.259],[.107,.145,.215]][env];
 const hue=[[.70,.92,.78],[.51,.94,.87],[.70,.84,1.0]][env];
 const haze=fog0.map((v,k)=>(v*(.83+p.tone[k]*.17)+(s.evt==='veil'?.045*pressure:0)+flash*.43)*(wrap?[.83,.81,1.10][k]:1));
 const clear=sk0.map((v,k)=>(v+flash*.76)*p.tone[k]);
 let lampColor=env===0?[1,.62,.29]:env===1?[.39,1,.81]:[.60,.69,1];
 let activeLight=s.localLight;
 if(s.loc===13&&s.meshLights?.length&&t<12.5){
  const lights=s.meshLights.map(f=>({...f,cost:fLen(fSub(f.p,at))+(fDot(fSub(f.p,at),dir)<-1.6?6:0)})).sort((a,b)=>a.cost-b.cost);
  if(lights[0].cost<13){activeLight=lights[0].p;lampColor=lights[0].c;}
 }
 const pend=sceneMotion(s,t);
 if(s.physicsForce>0&&pend&&s.actionPivot&&Math.abs(at[2]-s.eventZ)<8.6){
    const len=s.action===1?.71:.87;
    const p0=s.actionPivot,b=pend[6];
    activeLight=[p0[0]+len*Math.sin(b),p0[1]-len*Math.cos(b),p0[2]];
    lampColor=[.98,.74,.47];
 }
 const loss=env===1?spill*sm((t-13.04)/1.13):0;
 const density=[.032,.052,.025][env]+p.air*.34+(s.evt==='veil'?.032*pressure:0);
 const fx=(s.format?(env===2?1.27:1.40):.84)*(camera.lens??1), fy=fx*W/H;
 const vec=(prog,id,v)=>{const a=gl.getUniformLocation(prog,id);if(a!==null)gl.uniform3fv(a,v)};
 const num=(prog,id,v)=>{const a=gl.getUniformLocation(prog,id);if(a!==null)gl.uniform1f(a,v)};
 function base(prog){
  gl.useProgram(prog);
  vec(prog,'dir',dir);vec(prog,'right',right);vec(prog,'up',up);vec(prog,'haze',haze);
  num(prog,'env',env);num(prog,'tm',t);
  gl.uniform2f(gl.getUniformLocation(prog,'projection'),fx,fy);
 }
 function attr(prog,id,count,step,off){
  const idx=gl.getAttribLocation(prog,id);gl.enableVertexAttribArray(idx);gl.vertexAttribPointer(idx,count,gl.FLOAT,false,step,off);return idx;
 }
 const grade=s.loc===13?gradeBook[s.grade]:null, amount=s.strength??0;
 const setGrade=prog=>{
   vec(prog,'gradeTone',grade?grade.c.map(v=>lerp(1,v,amount)):[1,1,1]);num(prog,'gradeLift',(grade?.lift??0)*amount);
   num(prog,'gradeContrast',lerp(1,grade?.contrast??1,amount));num(prog,'gradeSat',lerp(1,grade?.sat??1,amount));
 };
 gl.disable(gl.DEPTH_TEST);gl.disable(gl.BLEND);gl.depthMask(true);gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 {gl.useProgram(pm);num(pm,'zs',0);num(pm,'addk',0);num(pm,'ptex',0);} // общий GL-контекст с «Атмосферой»: сбросить её остаточные uniform/состояние
 base(ps);setGrade(ps);vec(ps,'sky',clear);vec(ps,'lamp',hue);gl.bindBuffer(gl.ARRAY_BUFFER,skyBuf);const a0=attr(ps,'p',2,0,0);gl.drawArrays(gl.TRIANGLES,0,6);gl.disableVertexAttribArray(a0);
 gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);base(pm);
 vec(pm,'eye',at);vec(pm,'fill',[[.71,.76,.76],[.60,.83,.83],[.64,.72,.89]][env].map(v=>(v+flash)*(wrap?.82:1)*(1-.73*loss)*(1+.2*HK)));
 vec(pm,'spot',hue.map(v=>v*(wrap?.63:1.0)*(1-.96*loss)));vec(pm,'local',activeLight);
 vec(pm,'localColor',lampColor.map((x,k)=>x*(wrap?.52:1)*(env===2?.8:1.0)*(1-.95*loss)*(1+.9*HK)));num(pm,'density',density);num(pm,'finish',spill);
 const A=s.loc===13?sm((t-(s.actionStart??7.5))/2.15):0;
 vec(pm,'pivot',s.actionPivot??[0,0,0]);num(pm,'act',A);
 const state=sceneMotion(s,t), physics=s.physics;
 num(pm,'gate',state?.[7]??0);num(pm,'pendulum',state?.[6]??0);
 num(pm,'release',physics&&!wrap?sm((t-physics.trigger)/.35):0);
 for(let j=0;j<2;j++){
   const k=j===0?'A':'B',b=physics?.base[j],z=physics?.z??0, off=3*j;
   vec(pm,'cratePivot'+k,b?[physics.center+b.x,b.y,z+.23]:[0,0,0]);
   vec(pm,'crateMove'+k,b&&state?[state[off]-b.x,state[off+1]-b.y,state[off+2]]:[0,0,0]);
 }

 setGrade(pm);num(pm,'tex',2);num(pm,'hullm',0);
 const HB=HBL,hbOn=!!fwCache.der&&HB.mode>0&&HB.amt>.001;num(pm,'bmode',hbOn?HB.mode:0);num(pm,'bamt',hbOn?HB.amt:0);num(pm,'bth',.8);num(pm,'zax',Math.ceil((at[2]+6)/12)*12);
 gl.bindBuffer(gl.ARRAY_BUFFER,fwCache.mesh);
 const attrs=[attr(pm,'p',3,40,0),attr(pm,'n',3,40,12),attr(pm,'base',3,40,24),attr(pm,'mat',1,40,36)];gl.bindBuffer(gl.ARRAY_BUFFER,fwCache.bary);attrs.push(attr(pm,'bary',3,12,0));
 gl.drawArrays(gl.TRIANGLES,0,fwCache.meshLen);attrs.forEach(a=>gl.disableVertexAttribArray(a));
 ctx.imageSmoothingEnabled=false;ctx.drawImage(screen,0,0,w,h);
 // Small moving particles, fog, and soft lens bloom. Motion characteristics
 // differ: rain falls, underwater silt rises, forest drizzle drifts laterally.
 const nearEnd=t>=11.4&&!wrap, light=nearEnd&&spill>.2&&env===2?s.focus:activeLight,q=fSub(light,at),dd=fDot(q,dir);
 if(false&&dd>1.25){
  const ix=(.5+.5*fx*fDot(q,right)/dd)*w,iy=(.5-.5*fy*fDot(q,up)/dd)*h;
  const radius=Math.min(w*.36,h*.5)*(1/(1+dd*.064));
  if(ix>-radius&&ix<w+radius&&iy>-radius&&iy<h+radius){
   const grad=ctx.createRadialGradient(ix,iy,0,ix,iy,radius);
   const rgb=env===0?'229,175,95':env===1?'132,235,213':'160,203,246';
   const power=(nearEnd&&env===2?(.17+.49*spill):.25)*p.aura*(wrap?.53:1)*(1-.98*loss);
   grad.addColorStop(0,'rgba('+rgb+','+power+')');grad.addColorStop(.28,'rgba('+rgb+','+power*.33+')');grad.addColorStop(1,'rgba('+rgb+',0)');
   ctx.globalCompositeOperation='screen';ctx.fillStyle=grad;ctx.fillRect(0,0,w,h);ctx.globalCompositeOperation='source-over';
  }
 }
 const count=0;
 const rngN=hash(s.seed+'grit');
 for(let i=0;i<count;i++){
  const z=noise(i,37,rngN), f=noise(i,1,rngN), space=Math.pow(z,1.6);
  const y=fr(noise(i,17,rngN)+t*(env===1?-.033-.11*z:.36+z*.55));
  const x=fr(noise(i,23,rngN)+t*(env===1?.021+z*.019:-.11-z*.14)+Math.sin(t*.99+i)*.016);
  if(env===1){
   const alpha=(.11+space*.22)*(.37+.62*f),size=1.1+space*3.0;
   ctx.fillStyle='rgba(153,219,206,'+alpha+')';ctx.fillRect(x*w,y*h,size,size);
   if(i%11===0&&z>.25){ctx.strokeStyle='rgba(160,218,216,.27)';ctx.lineWidth=1;ctx.beginPath();ctx.arc(x*w,y*h,1.3+4.4*z,0,2*P);ctx.stroke();}
  }else{
   ctx.strokeStyle='rgba(170,196,211,'+(.074+space*.19)+')';ctx.lineWidth=1+(z>.88?1:0);
   ctx.beginPath();ctx.moveTo(x*w,y*h);ctx.lineTo(x*w-(env===2?4:6)*z,y*h+(env===2?13:7)*space);ctx.stroke();
  }
 }
 const vig=ctx.createRadialGradient(w*.50,h*.48,h*.24,w*.5,h*.52,Math.hypot(w*.53,h*.55));
 vig.addColorStop(0,'#0000');vig.addColorStop(.65,'#03060a35');vig.addColorStop(1,'#02040be0');ctx.fillStyle=vig;ctx.fillRect(0,0,w,h);

 if(s.photo&&t<2.7&&!wrap){const img=s.photo.canvas,f=Math.max(w/img.width,h/img.height)*(1+.025*t);ctx.globalAlpha=1-sm((t-.36)/2.34);ctx.drawImage(img,(w-img.width*f)/2,(h-img.height*f)/2,img.width*f,img.height*f);ctx.globalAlpha=1;}
 if(s.ending==='exit'&&env===2&&spill>.59){
  const a=sm((t-13.55)/1.31)*.34, d=fSub(s.focus,at),z=fDot(d,dir),u=fDot(d,right),v=fDot(d,up);
  if(z>.52){
   const px=(.5+.5*fx*u/z)*w,py=(.5-.5*fy*v/z)*h,r=Math.min(w*.42,h*.55)*spill;
   const glow=ctx.createRadialGradient(px,py,0,px,py,r);glow.addColorStop(0,'rgba(188,226,223,'+a+')');glow.addColorStop(1,'rgba(188,226,223,0)');ctx.fillStyle=glow;ctx.fillRect(0,0,w,h);
  }
 }
 const cut=s.ending==='loop'?1-sm((Math.abs(t-s.breakAt)-.052)/.28):.98*sm((t-(env===1?14.12:14.64))/(env===1?1.38:.85)),fade=Math.max(1-sm(t/.54),cut);
 if(fade>0){ctx.fillStyle='rgba(3,5,10,'+fade+')';ctx.fillRect(0,0,w,h);}
}
function drawFrontFallback(s,t){
 const w=out.width,h=out.height,env=s.loc===13?s.env:s.loc-10;
 const g=ctx.createLinearGradient(0,0,0,h),bg=[['#0d191c','#293835','#1d2323'],['#367078','#24474c','#16242b'],['#121e34','#293c4b','#101922']][env];
 bg.forEach((v,i)=>g.addColorStop(i*.5,v));
 ctx.fillStyle=g;ctx.fillRect(0,0,w,h);
 ctx.fillStyle='#e5d6c9';ctx.font='14px system-ui';ctx.textAlign='center';
 ctx.fillText('Для просмотра нужен WebGL. Открой в Chrome.',w/2,h*.50);ctx.textAlign='start';
}

function draw(s,t){
 {const oh=s.format?640:203;if(out.height!==oh){out.width=360;out.height=oh;}}
 if(s.loc>=10){drawFront(s,t);return;}
 if(!s.pics.length)texGen(s);const b=buffer(s),{W,H,img,depth,zbuf}=b, pix=img.data,g=s.g;
 const cam=path(s,t), [x,y,an]=cam, cx=W*.5, ev=t-s.evTime, phase=sm(ev/3.3), hit=ev>0;
 const looped=s.ending==='loop'&&t>=s.breakAt, exit=s.ending==='exit'?sm((t-11.52)/1.82):0,profile=s.texture;
 const arc=s.g.sky?.038:0, glint=(s.evt==='storm'&&hit)?(.48*Math.exp(-52*(ev-.1)**2)+.32*Math.exp(-35*(ev-1.6)**2)):0;
 const cy=H*(.49+(s.loc===4?.037:0)+arc+.012*Math.sin(t*7.9)*sm(t)+.019*Math.sin(t*1.8)-(s.evt==='surge'?.05*phase:0));
 const dx=Math.cos(an),dy=Math.sin(an),fy=W*(s.format?.89:.42), px=-dy*cx/fy,py=dx*cx/fy;
 const fault=.025+.021*Math.sin(t*8.15);
 const tex=s.pics,mist=(s.g.sky?.046:.046)+profile.air+(s.evt==='veil'?.240*phase:0)+(s.evt==='dust'?.043*phase:0);
 const light=g.light.map((v,k)=>v*profile.tone[k]*(looped?[.64,.78,1.02][k]:1));
 const eye=(s.loc===8?.635:s.loc===9?.59:.56)+.012*Math.sin(t*7.9)*sm(t);
 const flood=s.evt==='surge'?phase:0;
 const warm=s.evt==='thermal'?phase:0, rain=s.loc===7?.65:s.evt==='storm'?.4*phase:0;
 const pool=s.basins.length, office=s.loc===8, ceramic=s.loc===9;
 const shadow=s.clusters.filter(q=>(q[0]-x)**2+(q[1]-y)**2<105);
 const atmosphere=g.sky||g.ceil;
 const lamp=s.lamps.map((v,k)=>{
   const w=.85+.15*noise(k,19,s.materialSeed), fade=s.evt==='blackout'?1-.94*sm((ev-.23*k)/.49):1;
   let node=looped&&k<3?(k===0?.025:k===1?.37:.69):1;
   if(k%4===0)node*=1-.063*(.5+.5*Math.sin(t*5.15+k))**5;
   return [...v,w*fade*node];
 });
 if(exit>.001)lamp.push([s.exitPoint[0],s.exitPoint[1],1.48*exit]);
 const wallGloss=(g.wet?.63:ceramic?.59:office?.06:g.sky?.27:.16)*profile.wet;
 for(let i=0;i<W;i++){
  const o=(i-cx)/cx, rx=dx+px*o,ry=dy+py*o;
  let mx=Math.floor(x),my=Math.floor(y), ix=rx<0?-1:1,iy=ry<0?-1:1, ux=1/Math.max(.0000001,Math.abs(rx)),uy=1/Math.max(.0000001,Math.abs(ry));
  let xx=(ix>0?mx+1-x:x-mx)*ux,yy=(iy>0?my+1-y:y-my)*uy,z=0,side=0,c=1;
  for(let j=0;j<82;j++){if(xx<yy){mx+=ix;z=xx;xx+=ux;side=0;}else{my+=iy;z=yy;yy+=uy;side=1;}
   if(mx<0||my<0||mx>=s.n||my>=s.n)break;c=s.a[my*s.n+mx];if(c)break;
  }
  depth[i]=z; b.p[i]=rx; b.q[i]=ry;
  const h=fy/Math.max(.09,z),lo=cy-h*(g.sky?(c===3?.79:.25+.28*noise(mx,my,71)):(1.02-eye)),hi=cy+h*eye,u=Math.floor(fr(side===0 ?y+ry*z:x+rx*z)*64);
  const aLum=lamp.reduce((aa,l)=>Math.max(aa,l[2]/(1+((mx+.5-l[0])**2+(my+.5-l[1])**2)*.29)),0), wallFade=Math.exp(-z*mist);
  for(let j=0;j<H;j++){
   let cd,v,l,grad=0,cdepth=z,water=0,rim=0,sh=0,mb=0,mi=0,spec=0, ii=(j*W+i)*4;
   if(j>=lo&&j<hi){
    cd=tex[c]||tex[1];v=((clamp(((j-lo)/h*64)|0,0,63)*64)+u)*4;
    l=((g.sky?.65:.40)+.63*aLum-(side===1?.12:0)-fault+glint)*wallFade;
    const beam=Math.max(0,1-((i-cx*.98)/(W*.42))**2-((j-cy*.99)/(H*.44))**2);
    l+=beam*(s.evt==='blackout'?.40:.33)/(1+z*.13);grad=aLum*15;
    if(flood&&j>hi-h*.35*flood){l*=.53+.15*Math.sin(j/9+z+t*2);grad+=flood*12;}
   } else{
    const bf=j>cy, d=(bf?eye:(1.02-eye))*fy/Math.max(1,Math.abs(j-cy)),wx=x+d*rx,wy=y+d*ry;
    cdepth=g.sky&&!bf?200:d;cd=tex[bf?0:6];v=((Math.floor(fr(wy)*64)*64)+Math.floor(fr(wx)*64))*4;
    const near=1/(1+d*.089),wet=g.wet||flood>.08;
    l=(bf?.73:.57)*near+.13;
    if(bf&&d<14){
     for(const p of shadow){
      const dd=(wx-p[0])**2+(wy-p[1])**2;
      if(dd<.68)sh=Math.max(sh,1-dd/.68);
     }
     if(pool)for(const p of s.basins){
      const u=(wx-p.cx)*p.vx+(wy-p.cy)*p.vy,vv=(p.cy-wy)*p.vx+(wx-p.cx)*p.vy,gap=Math.max(Math.abs(u)-p.w,Math.abs(vv)-p.d);
      if(gap<-.02)water=1;
      else if(gap<.15)rim=1;
     }
    }
    if(!bf&&office&&d<16){
      if(fr(wx*2.0)<.025||fr(wy*2.0)<.025)l*=.56;
    }
    if(bf&&(office||ceramic)){
      let energy=0;
      for(let k=0;k<lamp.length;k++){
       const f=lamp[k],dist=(f[0]-wx)**2+(f[1]-wy)**2;
       if(dist<8.5)energy=Math.max(energy,f[2]/(1+.74*dist));
      }
      l+=.12*near+.44*near*energy;grad+=11*near*energy;
    } 
    if(!bf&&g.sky){cd=null;l=.13+.33*(1-j/Math.max(1,cy))+.10*Math.sin(i*.022+an*3+t*.09)*Math.cos(j*.08+i*.011)+.052*noise((i+Math.floor(an*205))>>4,j>>3,21)+glint*.56;grad=-13;}
    if(!bf&&!g.sky){
      const fw=office?.34:ceramic?.19:s.loc===0?.19:.14,fh=office?.69:ceramic?.49:s.loc===0?.61:.45;
      const fixture=lamp.find(q=>Math.abs(q[0]-wx)<fw&&Math.abs(q[1]-wy)<fh);
      if(fixture){
       const rim=Math.max(Math.abs(fixture[0]-wx)/fw,Math.abs(fixture[1]-wy)/fh);
       cd=null;l=lerp(.65,1,near)*fixture[2]*(rim>.88?.44:1);
       grad=(rim>.88?7:22)*fixture[2];
      }
    }
    if(bf&&d<27){
     const gloss=Math.min(.83,(water?.74:wallGloss)+(flood*.22)+(rim?.11:0));
     if(gloss>.07){
      const onGlass=2*hi-j+Math.sin(wy*4.5+wx*2.7+t*2.2)*(water?2.5:.39);
      if(onGlass>=lo&&onGlass<hi){
       mi=(clamp(((onGlass-lo)/h*64)|0,0,63)*64+u)*4;
       mb=gloss*wallFade/(1+d*.032);
      }
      const d2=(eye+.98)*fy/Math.max(1,j-cy),tx=x+d2*rx,ty=y+d2*ry;
      if(d2<21)for(const e of lamp){
       const du=e[0]-tx,dv=e[1]-ty,dist=du*du+dv*dv*.48;
       if(dist<1.6)spec=Math.max(spec,gloss*e[2]*(1-dist/1.6)**3/(1+d2*.10));
      }
     }
    }
    if(bf&&wet){l*=1+.17*Math.sin(wx*8+wy*3+t*2)+.12*Math.sin(wx*2-wy*6+t*3);grad+=7+10*flood;}
    if(bf&&s.loc===0){
     const dia=(s.orient%2===0)?wy:wx,k=(s.way[0][(s.orient%2===0)?1:0]);
     if(Math.abs(Math.abs(dia-k)-2.15)<.043){cd=null;l=.48*near;grad=3;}
     else if(Math.abs(Math.abs(dia-k)-1.51)<.071){cd=null;l=.61*near;grad=16;}
     else if(Math.abs(dia-k)>1.52){l*=.62;}

    }
   }
   zbuf[ii>>2]=cdepth;
   if(sh)l*=1-.49*sh;
   if(water||rim){
    const dd=clamp(cdepth,0,85),wx=x+dd*rx,wy=y+dd*ry;
    const c1=Math.sin(wx*8.6+Math.sin(wy*4.2+t*1.29)+t*.78),c2=Math.sin(wy*9.52-wx*4.6-t*2.2);
    cd=null;grad=water?(c1*c2>.53?21:8):(rim?20:grad);
    l=water?.43+.15*c1*c2:.45; l*=1/(1+dd*.048);
   }
   const grain=0, vign=Math.max(.56,1-(.24*(i/cx-1)**2+.13*(j/(H*.5)-1)**2));
   for(let k=0;k<3;k++){
    let vv=((cd?cd[v+k]:(grad<0?atmosphere[k]*2.05:light[k]))*l+light[k]*.0035*Math.max(0,grad)+grain)*vign+3;
    if(water)vv*=k===0?.34:k===1?.92:1.06;
    if(mb>0){const c0=tex[c]||tex[1];vv=lerp(vv,c0[mi+k]*(.39+.31*aLum),mb*.58);}
    vv+=light[k]*.56*spec;
    if(looped)vv*=k===0?.75:k===1?.84:1.035;
    if(s.evt==='veil')vv+=phase*(1-wallFade)*atmosphere[k]*.43;
    if(s.evt==='thermal')vv+=warm*(k===0?32:k===1?10:-7)*(.34+.68*(1-j/H));
    if(s.pixel)vv=Math.round(vv/8)*8;
    pix[ii+k]=vv;
   }
   pix[ii+3]=255;
  }
 }
 rasterProps(s,b,{x,y,dx,dy,fy,cx,cy,mist,phase,glint,lamp,eye,exit});
 haloPass(s,b,{x,y,dx,dy,fy,cx,cy,lamp,eye,exit,t});
 lg.putImageData(img,0,0);layerSprite(s,t,cam,lg,cx,cy,fy,W,H,depth);frameBeams(s,cam,lg,cx,cy,fy,W,H,depth,eye);
 if(s.photo&&t<2.8&&!looped){
  const p=s.photo.canvas,scale=Math.max(W/p.width,H/p.height)*(1+.035*t);
  lg.globalAlpha=1-sm((t-.7)/2);lg.imageSmoothingEnabled=false;
  lg.drawImage(p,(W-scale*p.width)/2,(H-scale*p.height)/2,scale*p.width,scale*p.height);lg.globalAlpha=1;
  lg.fillStyle='rgba(44,23,49,'+(.35*(1-sm((t-.7)/2)))+')';lg.fillRect(0,0,W,H);
 }
 const w=out.width,h=out.height,ty=s.format?30:19;ctx.imageSmoothingEnabled=false;ctx.drawImage(low,0,0,w,h);
 if(!s.pixel){ctx.fillStyle='#02020822';for(let j=1;j<h;j+=4)ctx.fillRect(0,j,w,1);}
 const rainPower=0;
 if(rainPower>0){
  ctx.strokeStyle=s.loc===2?'rgba(234,244,251,.50)':s.evt==='dust'?'rgba(173,138,101,.36)':'rgba(144,180,210,.38)';
  ctx.lineWidth=s.pixel?2:1;
  for(let n=0;n<Math.floor(87*rainPower);n++){
   const j=fr(noise(n,17,85)+(t*(s.loc===2?.134:.60)+n*.16)), k=fr(noise(n,83)+(t*(s.loc===2?.11:.08)),), h0=noise(n,31)*10+2;
   ctx.beginPath();ctx.moveTo(k*w,j*h);ctx.lineTo(k*w+(s.loc===2?6:1),j*h+h0*(s.loc===2?.38:1));ctx.stroke();
  }
 }
 if(s.evt==='echo'&&hit){
  const n=sm(ev/.35)*(1-sm((ev-.55)/2.0));
  if(n>.01){ctx.globalAlpha=n*.33;const x=3*Math.sin(ev*87),y=2*Math.sin(ev*52);ctx.drawImage(out,x,y,w,h);ctx.globalAlpha=1;}
 }
 if(s.evt==='surge'&&flood>0){ctx.fillStyle='rgba(8,67,70,'+(flood*.25)+')';ctx.fillRect(0,h*(1-flood*.49),w,h);}
 const begin=1-sm(t/.53);
 const splice=s.ending==='loop'?1-sm((Math.abs(t-s.breakAt)-.070)/.245):0;
 const normalFade=s.ending==='exit'?.97*sm((t-14.64)/.85):.24*sm((t-15.15)/.35);
 if(exit>.64&&t>13.20){
   const b=exit*sm((t-13.20)/1.5);
   ctx.fillStyle='rgba(186,226,207,'+(.065*b)+')';ctx.fillRect(0,0,w,h);
 }
 const fade=Math.max(begin,splice,normalFade);
 if(fade>0){ctx.fillStyle='rgba(5,4,10,'+clamp(fade,0,1)+')';ctx.fillRect(0,0,w,h)}
}
/* ======================================================================
   Трек Студия: слой «Хоррор-клип». Всё ниже — наш код поверх движка «Ночной монтаж 9».
   Свой звук исходника выключен (audioGraph/renderAudio не включены), звучит только трек.
   Детерминированно: сид трека + счётчик → сеттинг; события трека → вспышки/тряска/гул/глитч/склейки.
   ====================================================================== */
const NC={version:1};
const FW=720,FH=1280,FPS=30,AW=360,AH=640;
const F=document.createElement('canvas');F.width=FW;F.height=FH;const fx=F.getContext('2d',{alpha:false});
const WK=document.createElement('canvas');WK.width=AW;WK.height=AH;const wk=WKctx();function WKctx(){return WK.getContext('2d',{alpha:false,willReadFrequently:true});}
const PH=document.createElement('canvas');PH.width=AW;PH.height=AH;const phx=PH.getContext('2d',{alpha:false,willReadFrequently:true});
const sstep=(a,b,x)=>sm((x-a)/(b-a));
const HOOKRE=/hook|хук|chorus|припев/i;

/* ---------- события трека: огибающие (детерминированные, не FFT) ---------- */
function lowerBound(a,t){let lo=0,hi=a.length;while(lo<hi){const m=(lo+hi)>>1;if(a[m][0]<t)lo=m+1;else hi=m;}return lo;}
function envHits(a,t,tau,win,boost){ // вспышка от ударов: max vel*exp(-dt/tau) среди ударов за win секунд до t
 if(!a||!a.length)return 0;let i=lowerBound(a,t+1e-6)-1,best=0;
 for(;i>=0&&t-a[i][0]<=win;i--){const dt=t-a[i][0];if(dt<0)continue;const v=Math.min(1.3,a[i][1]??.8)*Math.exp(-dt/tau);if(v>best)best=v;}
 return best*(boost||1);
}
function hitIndex(a,t,win){let i=lowerBound(a,t+1e-6)-1;return i>=0&&t-a[i][0]<=win?i:-1;}
function bassGate(a,t){ // 808: [t,dur,midi,vel]
 if(!a||!a.length)return 0;let i=lowerBound(a,t+1e-6)-1,best=0;
 for(;i>=0&&t-a[i][0]<=2.2;i--){const n=a[i],dt=t-n[0],end=n[1];let g=dt<0?0:sstep(0,.04,dt)*(dt<end?1:Math.exp(-(dt-end)/.18));g*=Math.min(1.2,n[3]??.8);if(g>best)best=g;}
 return Math.min(1,best);
}
const FXG=new Set(['gate','chop','stutter','freeze','glitch','gap']);
/* ---------- параметры клипа ---------- */
function sectionsOf(ev){return (ev&&ev.sections||[]).filter(s=>s.t1>s.t0).sort((a,b)=>a.t0-b.t0);}
function pickWindow(ev,Lreq){
 const dur=ev.dur||60,L=Math.min(Lreq,Math.max(8,dur-.5)),secs=sectionsOf(ev),bar=4*60/(ev.bpm||120);
 const hooks=secs.filter(s=>HOOKRE.test(s.name));
 let h0=hooks.length?hooks[0].t0:(secs[1]?secs[1].t0:dur*.4);
 let w0=Math.max(0,Math.min(h0-4,dur-L));w0=Math.floor(w0/bar+1e-6)*bar;if(w0>dur-L)w0=Math.max(0,dur-L);
 return {w0,L,bar,h0,hooks:hooks.map(s=>s.t0),secs};
}
function sigOf(t){return t.unique+'|'+t.finger;}

/* план клипа: сеттинг от сида трека + счётчика; история недавних */
NC.plan=function(o){
 if(o.mode==='live'&&NC.live)return NC.live.plan(o);
 if(o.mode==='pw'){if(NC.pw&&o.live&&o.live.raw&&o.live.info&&o.live.info.src==='model')return NC.pw.plan(o);o=Object.assign({},o,{mode:o.pmode==='world'?'atmo':'p2w'});} // (v58) нет глубины -> запасной путь: эвристический sceneFromImage
 if(o.mode==='p2w')return p2wPlan(o);
 if((o.mode||'atmo')!=='horror')return atmoTop(o);
 const ev=o.ev||{},Lreq=[15,30,60].includes(o.L)?o.L:15,W=pickWindow(ev,Lreq),L=Math.round(W.L*FPS)/FPS;
 const baseSeed=String(o.seed??ev.seed??'x')+'#'+(o.counter|0),hist=(o.hist||[]).slice(-24);
 const ph=o.photo||null,PI=ph?2.5:0,secs=W.secs;
 const rs=rng(hash(baseSeed+'@clip'));
 const pixel=o.style==='pix'?1:0;
 let t0=null,sig='',tries=0,lastLocs=hist.slice(-3).map(h=>+String(h).split('/')[0]);
 const worldFor=o.world??-2;
 for(let a=0;a<40;a++){
  const seed=(hash(baseSeed+':'+a)>>>0).toString(36).toUpperCase().padStart(7,'0')+'-'+a;
  const tp=build(seed,worldFor,0,pixel,ph?o.photoSrc:null,'auto',{});
  const s=sigOf(tp);tries=a+1;t0=tp;sig=s;
  if(!hist.includes(s)&&!lastLocs.includes(tp.loc)&&!hist.slice(-8).some(h=>String(h).split('|')[0].split('/').slice(0,2).join('/')===tp.unique.split('/').slice(0,2).join('/')))break;
 }
  // кадры по шотам
 const N=o.edit==='beat'?Math.max(1,Math.round((L-PI)/15)):1,span=L-PI,cuts=[0];
 const bounds=[...secs.map(s=>s.t0-W.w0),...W.hooks.map(h=>h-W.w0)].filter(x=>x>PI+2&&x<L-2);
 for(let k=1;k<N;k++){const ideal=PI+span*k/N;let b=ideal,bd=2.5;for(const x of bounds){const d=Math.abs(x-ideal);if(d<bd){bd=d;b=x;}}cuts.push(b);}
 cuts.push(L);cuts[0]=PI;
 const shots=[];
 for(let k=0;k<N;k++){
  const a=cuts[k],b=cuts[k+1],len=b-a,last=k===N-1;
  let tp=k===0?t0:build((hash(baseSeed+':s'+k)>>>0).toString(36).toUpperCase().padStart(7,'0')+'-'+k,t0.loc,0,pixel,null,'auto',{});
  // якорь аномалии: старт хука внутри шота, иначе секционная граница, иначе середина
  const inH=W.hooks.map(h=>h-W.w0).filter(x=>x>=a-.01&&x<b-1.2);
  let anchor=inH.length?inH[0]-a:null;
  if(anchor===null){const cand=bounds.filter(x=>x>a+1.5&&x<b-2).map(x=>x-a);anchor=cand.length?cand[0]:len*.45;}
  anchor=clamp(anchor,.4,Math.max(.6,len-1.2));
  const evT=tp.evTime;let tau0=evT-anchor;if(tau0<.9)tau0=.9;
  let tauB=last?15.5:Math.min(13.0,evT+1.4*(len-anchor));
  let v2=(tauB-evT)/(len-anchor);if(v2>1.5){tauB=evT+1.5*(len-anchor);}
  shots.push({a,b,len,tape:tp,anchor,tau0,tauB,evT,last});
 }
 // акты: секции окна → зум/смещение/зеркало/тон на акт
 const acts=[];
 for(let i=0;i<secs.length;i++){const s=secs[i],a=s.t0-W.w0,b=s.t1-W.w0;if(b<=0||a>=L)continue;
  const r=rng(hash(baseSeed+'@act'+i));const hk=HOOKRE.test(s.name);
  r();acts.push({a:Math.max(0,a),b:Math.min(L,b),hook:hk,zoom:1,px:0,py:0,mir:false,tint:[1,1,1],heat:hk?1:0});}
 if(!acts.length)acts.push({a:0,b:L,hook:false,zoom:1,px:0,py:0,mir:false,tint:[1,1,1],heat:0});
 const FPAL={10:[[40,64,44],[22,34,26],[170,215,150],[225,190,120]],11:[[20,70,80],[10,36,48],[110,225,215],[210,250,240]],12:[[60,60,84],[34,34,50],[205,185,255],[255,140,110]],13:[[110,100,96],[62,58,56],[235,205,150],[245,120,90]]};
 const pal=[t0.g.wall,t0.g.floor,t0.g.light,t0.g.haz||t0.g.light],fp=FPAL[t0.loc]||FPAL[13],palette=pal.map((c,i)=>Array.isArray(c)?c:fp[i]),light=palette[2],fxList=(ev.fx||[]).map(f=>({t:f.t-W.w0,type:f.type})).filter(f=>f.t>-1&&f.t<L).sort((x,y)=>x.t-y.t);
 const sh=(a)=>(a||[]).map(x=>{const y=x.slice();y[0]-=W.w0;return y;}).filter(x=>x[0]>-2.5&&x[0]<L+.5);
 const P={baseSeed,L,w0:W.w0,hookT:W.h0-W.w0,PI,pixel,style:pixel?'pix':'low',shots,acts,light,
  bpm:ev.bpm||120,title:(o.title||'').slice(0,40),photo:ph,fxList,tries,sig,
  kick:sh(ev.kick),snare:sh(ev.snare),hat:sh(ev.hat),b808:sh(ev.b808),
  noEv:!(ev.kick&&ev.kick.length),
  info:{world:t0.title||t0.g.name||frontiers[t0.loc-10]?.name||'',loc:t0.loc,plot:t0.plot,evt:t0.evt,unique:t0.unique,palette,style:pixel?'pixel':'lowpoly',shots:N,tries,w0:W.w0,hookT:W.h0-W.w0,ending:t0.ending}};
 P.blend=blendPlan(o,P.hookT,L,fxList,P.bpm,baseSeed);P.info.blend=P.blend.perm?'perm':P.blend.ev.length;
 // атмосфера и оверлей «катсцены хоррор-игры» — от сида и профиля трека
 {const ra=rng(hash(baseSeed+'@atm')),pr=(ev.palette&&ev.palette.profile)||'',dk=/darkphonk|rage|drill/.test(pr),soft=/lofi|ambient|cinematic|plugg/.test(pr),hookT=W.h0-W.w0;
  const lc=t0.loc,atm={tape:ra()<(dk?.65:soft?.25:.45)?'blackout':'dying',gate:ra()<(dk?.5:.4)?'blackout':'turn',rev:ra()<(soft?.7:.45)?'fog':'burn',hook:ra()<.5?'burn':'fog',rays:(ra(),false),part:lc===10?(ra()<.5?'ash':'snow'):lc===11?'bubbles':lc===12?'drops':'dust',nPart:40+Math.floor(ra()*50),sil:false,silT:0,silDur:1.35};
  ra();atm.sil=false;
  const PATS=[[.1,.9,0,0,.6,0],[0,.5,0,0,0,.8],[.8,0,.3,0,0,0]],evs=[],lastT={};
  for(const f of fxList){const c=f.type==='tape'||f.type==='tapestop'?'tape':FXG.has(f.type)?'gate':(f.type==='revtail'||f.type==='rev'||f.type==='freeze')?'rev':null;if(!c)continue;if(f.t-(lastT[c]??-9)<1.3)continue;lastT[c]=f.t;
   evs.push({t:f.t,r:atm[c],n:1+Math.floor(ra()*3),pat:PATS[Math.floor(ra()*3)],dir:ra()<.5?-1:1,x:ra()});}
  evs.push({t:hookT,r:atm.hook,n:1,pat:PATS[0],dir:1,x:.2+ra()*.6});
  if(atm.sil)evs.push({t:atm.silT+1.0,r:'blackout',n:3,pat:[0,0,.5,0,0,0],dir:1,x:.5});
  evs.sort((a,b)=>a.t-b.t);P.atm=atm;P.atmEvents=[];atm.part='none';
  const LABELS=['CHAPTER IV','PART 2','CHAPTER I','ACT III','EPISODE 7','CHAPTER IX','PART 1'],OBJ=['find the key','don\'t look back','it\'s still here','keep walking','turn the lights on','she is listening','almost there','don\'t stop'];
  const on=o.ov!==false,ch=ra()<.7?{label:LABELS[Math.floor(ra()*LABELS.length)],title:P.title||'',t0:.4,t1:3.3}:null,letter=(ra(),[]);
  let obj=null;if(ra()<.55&&L>=12){const lo=Math.max(4.2,(ch?ch.t1+.6:1.2)),t=clamp(lo+ra()*(L-lo-5),lo,L-5);obj={text:OBJ[Math.floor(ra()*OBJ.length)],t0:t,t1:t+2.6};}
  P.ov={on,chapter:ch,letter,obj,save:ra()<.6?{t0:L-1.9}:null};
  P.info.ov={chapter:ch?ch.label:null,letterbox:letter.length>0,objective:obj?obj.text:null,save:!!P.ov.save};P.info.atm={tape:atm.tape,gate:atm.gate,rev:atm.rev,hook:atm.hook,rays:atm.rays,part:atm.part,silhouette:atm.sil};}
 window.NC_LAST={pal:palette,world:P.info.world,loc:P.info.loc,seed:baseSeed};
 return P;
};
NC.histPush=function(P,hist){const h=(hist||[]).concat([P.sig]);return h.slice(-24);};

/* ---------- время шота ---------- */
function shotAt(P,t){for(const s of P.shots)if(t>=s.a&&t<s.b+1e-9)return s;return P.shots[P.shots.length-1];}
function tauOf(s,t){const u=clamp(t-s.a,0,s.len);return u<=s.anchor?s.tau0+(s.evT-s.tau0)*u/s.anchor:s.evT+(s.tauB-s.evT)*(u-s.anchor)/(s.len-s.anchor);}
function actAt(P,t){for(const a of P.acts)if(t>=a.a&&t<a.b)return a;return P.acts[P.acts.length-1];}

/* ---------- фото → катсцена (2.5D) ---------- */
let PHC=null;
function photoPrep(img){ // img: canvas/ImageBitmap → кроп 9:16, пикселизация, постеризация, хоррор-грейд, карта глубины
 const cv=document.createElement('canvas');cv.width=180;cv.height=320;const c=cv.getContext('2d',{willReadFrequently:true});
 const iw=img.width,ih=img.height,tr=180/320;let sw=iw,sh=ih;if(iw/ih>tr)sw=ih*tr;else sh=iw/tr;
 c.drawImage(img,(iw-sw)/2,(ih-sh)/2,sw,sh,0,0,180,320);
 const d=c.getImageData(0,0,180,320),p=d.data,lum=new Float32Array(180*320);
 for(let i=0;i<lum.length;i++){const r=p[i*4],g=p[i*4+1],b=p[i*4+2];const l=(.3*r+.59*g+.11*b)/255;lum[i]=l;
  const gl=Math.pow(l,1.15)*.9;const lv=Math.round(gl*5)/5; // постеризация 6 ступеней
  // грейд: тени → сине-зелёные, света → тёплые ржавые
  const R=lv*(.85+.5*lv)+.02,G=lv*(.95)+.03*(1-lv),B=lv*(.95-.25*lv)+.07*(1-lv);
  p[i*4]=clamp(R*255,0,255);p[i*4+1]=clamp(G*255,0,255);p[i*4+2]=clamp(B*255,0,255);}
 c.putImageData(d,0,0);
 // глубина = размытая яркость + позиция по вертикали
 const bl=new Float32Array(lum),tmp=new Float32Array(lum.length);
 for(let pass=0;pass<2;pass++){for(let y=0;y<320;y++)for(let x=0;x<180;x++){let s=0,n=0;for(let k=-6;k<=6;k+=2){const xx=x+k;if(xx>=0&&xx<180){s+=bl[y*180+xx];n++;}}tmp[y*180+x]=s/n;}
  for(let y=0;y<320;y++)for(let x=0;x<180;x++){let s=0,n=0;for(let k=-6;k<=6;k+=2){const yy=y+k;if(yy>=0&&yy<320){s+=tmp[yy*180+x];n++;}}bl[y*180+x]=s/n;}}
 const dep=new Float32Array(lum.length);for(let y=0;y<320;y++)for(let x=0;x<180;x++)dep[y*180+x]=.6*bl[y*180+x]+.4*(y/320);
 return {cv,px:c.getImageData(0,0,180,320).data,dep};
}
function photoFrame(P,t,tl){ // рисует катсцену в WK (360×640)
 if(!P.photoPrep)P.photoPrep=photoPrep(P.photo);
 const pp=P.photoPrep,u=t/P.PI,z=1+.2*sm(u)+.04*u,cx=Math.sin(t*1.2)*16+ (u-.5)*10;
 const img=wk.createImageData(AW,AH),o=img.data,px=pp.px,dep=pp.dep;
 const flick=1+(Math.sin(t*37)*.04+(hash('f'+Math.floor(t*12))%7===0?-.2:0));
 for(let y=0;y<AH;y++){const sy=(y/AH-.5)/z+.5;const yi=clamp(Math.floor(sy*320),0,319);
  for(let x=0;x<AW;x++){const dx=((dep[yi*180+clamp(Math.floor(((x/AW-.5)/z+.5)*180),0,179)]-.5)*2)*cx*(1+u);
   const sx=((x-dx)/AW-.5)/z+.5,xi=clamp(Math.floor(sx*180),0,179),j=(yi*180+xi)*4,i=(y*AW+x)*4;
   const vg=1-.9*Math.pow(Math.hypot(x/AW-.5,y/AH-.5)*1.5,2.1);
   o[i]=px[j]*vg*flick;o[i+1]=px[j+1]*vg*flick;o[i+2]=px[j+2]*vg*flick;o[i+3]=255;}}
 wk.putImageData(img,0,0);
 // зерно + линии развёртки
 /* линии развёртки убраны: на видео давали рябь на весь экран */
 return WK;
}

/* ---------- кадр мира ---------- */
function worldFrame(P,t,tau,shot){
 const s=shot.tape;if(s.loc>=10&&fwCache===false){wk.fillStyle='#111';wk.fillRect(0,0,AW,AH);return WK;}
 draw(s,clamp(tau,0,15.5));if(out.height>=AH*1.8||out.height===AH)wk.drawImage(out,0,0);else{wk.fillStyle='#000';wk.fillRect(0,0,AW,AH);const bh=Math.round(AW*out.height/out.width);wk.imageSmoothingEnabled=true;wk.drawImage(out,0,Math.round((AH-bh)/2),AW,bh);}return WK;
}

/* ---------- атмосфера: события трека → свет/камера/туман/частицы (без RGB-сдвига и «цифровых» глитчей) ---------- */
const W2=document.createElement('canvas');W2.width=AW;W2.height=AH;const w2=W2.getContext('2d',{alpha:false,willReadFrequently:true});
let NZ=null;function noiseTex(){if(NZ)return NZ;NZ=document.createElement('canvas');NZ.width=NZ.height=128;const c=NZ.getContext('2d'),d=c.createImageData(128,128);let h=12345;for(let i=0;i<d.data.length;i+=4){h=(Math.imul(h,1103515245)+12345)>>>0;const v=(h>>>16)&255;d.data[i]=d.data[i+1]=d.data[i+2]=v;d.data[i+3]=255;}c.putImageData(d,0,0);return NZ;}
const FXCLS=t=>t==='tape'||t==='tapestop'?'tape':FXG.has(t)?'gate':(t==='revtail'||t==='rev'||t==='freeze')?'rev':null;
function sync(P,t){
 return {k:clamp(envHits(P.kick,t,.075,.3),0,1.2),s:clamp(envHits(P.snare,t,.05,.2),0,1.2),b:bassGate(P.b808,t)};
}
/* состояние атмосферных реакций в момент t: dark (блэкаут), spot (фонарик садится), turn (поворот головы), burn (прожиг), fog (волна тумана), sil (силуэт) */
function atmos(P,t){
 const A=P.atm,o={dark:0,spot:0,turn:0,turnDir:1,burn:0,burnX:.5,fog:0,fogY:1,sil:0,silK:0},beat=60/(P.bpm||120);
 const ev=P.atmEvents;
 for(let i=ev.length-1;i>=0;i--){const e=ev[i];if(e.t>t)continue;const dt=t-e.t;if(dt>3.2)break;
  if(e.r==='blackout'){const n=e.n,len=n*beat,pat=e.pat;
   if(dt<len){const step=Math.floor(dt/(beat*.5)),on=pat[step%pat.length];o.dark=Math.max(o.dark,1-on);}
   else if(dt<len+.35)o.dark=Math.max(o.dark,1-sstep(len,len+.35,dt));}
  else if(e.r==='dying'&&dt<2.4){const f=(Math.floor(t*30)+i*7)%5===0&&dt<1.5?1:0;o.spot=Math.max(o.spot,(sstep(0,1.3,dt)*(1-sstep(1.7,2.4,dt))+.35*f));}
  else if(e.r==='turn'&&dt<.8){const c=sstep(0,.12,dt)*(1-sstep(.28,.8,dt));if(c>o.turn){o.turn=c;o.turnDir=e.dir;}}
  else if(e.r==='burn'&&dt<.7){const b=Math.exp(-dt/.2);if(b>o.burn){o.burn=b;o.burnX=e.x;}}
  else if(e.r==='fog'&&dt<3.2){const f=Math.sin(Math.PI*dt/3.2);if(f>o.fog){o.fog=f;o.fogY=1-dt/3.2*1.2;}}
 }
 if(A.sil){const s0=A.silT,s1=s0+A.silDur;if(t>=s0&&t<s1){o.sil=sstep(s0,s0+.45,t)*(1-sstep(s1-.15,s1,t));o.silK=(t-s0)/A.silDur;}}
 return o;
}
function particles(P,t,lit){
 const kind=P.atm.part,n=P.atm.nPart;if(!P._pp||P._pp.length!==n){P._pp=[];for(let i=0;i<n;i++)P._pp.push(hash(P.baseSeed+'p'+i));}w2.save();
 for(let i=0;i<n;i++){const h=P._pp[i],x0=(h&1023)/1023,y0=((h>>>10)&1023)/1023,r=((h>>>20)&255)/255;let x,y,a,sz=1,col='255,240,210';
  const lampk=1-Math.hypot(x0-.5,y0-.35)*1.4;
  if(kind==='dust'){x=(x0+.015*Math.sin(t*.4+i)+t*.004*(r-.5))*AW;y=((y0+t*.012*(.3+r))%1)*AH;a=(.1+.45*Math.max(0,lampk))*(.5+.5*r);}
  else if(kind==='ash'){x=(x0+.03*Math.sin(t*.5+i*1.7))*AW;y=((y0+t*.03*(.5+r))%1)*AH;a=.25+.3*r;sz=1+(r>.7?1:0);col='170,165,160';}
  else if(kind==='snow'){x=((x0+.04*Math.sin(t*.7+i)+t*.005)%1)*AW;y=((y0+t*.045*(.4+r))%1)*AH;a=.35+.45*r;sz=1+(r>.6?1:0);col='235,240,255';}
  else if(kind==='drops'){x=((x0+t*.01)%1)*AW;y=((y0+t*.55*(.7+r*.5))%1)*AH;a=.16+.22*r;g_streak(x,y,a);continue;}
  else {x=(x0+.02*Math.sin(t*.6+i))*AW;y=(1-((1-y0+t*.03*(.4+r))%1))*AH;a=.14+.3*r;col='150,230,225';sz=2;} // пузырьки вверх
  w2.fillStyle='rgba('+col+','+clamp(a,0,.8)+')';w2.fillRect(Math.round(x),Math.round(y),sz,sz);}
 w2.restore();
}
function g_streak(x,y,a){w2.fillStyle='rgba(190,205,230,'+a+')';w2.fillRect(Math.round(x),Math.round(y),1,9);}
function rays(P,t,S,dark){
 const L=P.light,a=(.045+.02*S.k)*(1-dark);if(a<.004)return;w2.globalCompositeOperation='lighter';
 for(let i=0;i<3;i++){const bx=AW*(.18+.32*i)+Math.sin(t*.3+i*2)*10,sp=AW*(.16+.04*i),q=w2.createLinearGradient(0,0,0,AH*.7);
  q.addColorStop(0,'rgba('+L[0]+','+L[1]+','+L[2]+','+a+')');q.addColorStop(1,'rgba('+L[0]+','+L[1]+','+L[2]+',0)');w2.fillStyle=q;
  w2.beginPath();w2.moveTo(bx-6,0);w2.lineTo(bx+6,0);w2.lineTo(bx+sp+AW*.1,AH*.7);w2.lineTo(bx-sp,AH*.7);w2.closePath();w2.fill();}
 w2.globalCompositeOperation='source-over';
}
let HLUT=null;
function compose(P,t,base,S){
 const a=actAt(P,t),k=S.k,sn=S.s,b=S.b,L=P.light,A=atmos(P,t),ki=hitIndex(P.kick,t,.3),r=rng(hash('sh'+(ki<0?0:Math.round(P.kick[ki][0]*100)+':'+P.baseSeed)));
 const ph=t*(P.bpm||120)/60*Math.PI,bob=-Math.abs(Math.sin(ph))*2.1,roll=Math.sin(ph)*.0035+Math.sin(t*.7)*.002,breath=1+.007*Math.sin(t*1.1);
 const sh=0,shx=0,shy=bob*.6,zz=a.zoom*breath;
 w2.save();w2.globalCompositeOperation='source-over';w2.fillStyle='#000';w2.fillRect(0,0,AW,AH);
 w2.translate(AW/2+shx+a.px*AW*(zz-1)*2,AH/2+shy+a.py*AH*(zz-1)*2);w2.rotate(roll);if(a.mir&&t>=P.PI)w2.scale(-1,1);w2.scale(zz,zz);w2.drawImage(base,-AW/2,-AH/2);w2.restore();
 // силуэт в конце коридора (один раз за клип)
 // тон акта
 const tn=a.tint;w2.globalCompositeOperation='multiply';w2.fillStyle='rgb('+clamp(tn[0]*255,0,255)+','+clamp(tn[1]*255,0,255)+','+clamp(tn[2]*255,0,255)+')';w2.fillRect(0,0,AW,AH);
 w2.globalCompositeOperation='source-over';
 if(P.atm.rays)rays(P,t,S,A.dark);

 // туман волной
 if(A.fog>.01){const y=clamp(A.fogY,-.2,1.2)*AH,q=w2.createLinearGradient(0,y-AH*.5,0,y+AH*.45);q.addColorStop(0,'rgba(185,195,200,0)');q.addColorStop(.55,'rgba(185,195,200,'+(.5*A.fog)+')');q.addColorStop(1,'rgba(185,195,200,'+(.62*A.fog)+')');w2.fillStyle=q;w2.fillRect(0,0,AW,AH);}
 // кик → лампа, снейр → свет, 808 → гул

 
 
 // плёночный прожиг: тёплое пятно от края, рваный край
 if(false&&A.burn>.01){const bx=A.burnX*AW,g=w2.createRadialGradient(bx,AH*.2,6,bx,AH*.2,AH*.8);g.addColorStop(0,'rgba(255,214,150,'+(.75*A.burn)+')');g.addColorStop(.35,'rgba(255,120,40,'+(.45*A.burn)+')');g.addColorStop(1,'rgba(120,20,0,0)');w2.fillStyle=g;w2.fillRect(0,0,AW,AH);}
 w2.globalCompositeOperation='multiply';
 if(b>.02){w2.fillStyle='rgba(0,0,0,'+(b*.18)+')';w2.fillRect(0,0,AW,AH);}
 // блэкаут и «фонарик садится»
 if(A.dark>.01){w2.fillStyle='rgba(0,0,0,'+(.93*A.dark)+')';w2.fillRect(0,0,AW,AH);}
 if(A.spot>.01){const rad=AH*(.62-.34*A.spot),g=w2.createRadialGradient(AW/2,AH*.5,rad*.15,AW/2,AH*.5,rad);g.addColorStop(0,'rgba(255,255,255,1)');g.addColorStop(1,'rgba(0,0,0,'+(1-.04*A.spot)+')');w2.fillStyle=g;w2.fillRect(0,0,AW,AH);}
 w2.globalCompositeOperation='source-over';
 const vg=w2.createRadialGradient(AW/2,AH/2,AH*.2,AW/2,AH/2,AH*.74);vg.addColorStop(0,'rgba(0,0,0,0)');vg.addColorStop(1,'rgba(0,0,0,'+(.26+b*.4)+')');w2.fillStyle=vg;w2.fillRect(0,0,AW,AH);
 // зерно плёнки (мягко)
 /* зерно убрано: мерцающий шум давал рябь */
 // склейка акта: короткое затемнение + тёплая вспышка экспозиции
 if(out.height<AH){const bh=Math.round(AW*out.height/out.width),y0=Math.round((AH-bh)/2),id=w2.getImageData(0,y0,AW,bh),d=id.data;if(!HLUT){HLUT=new Uint8Array(256);for(let i=0;i<256;i++)HLUT[i]=Math.round(SC(i/255,1.3)*255);}for(let i=0;i<d.length;i+=4){d[i]=HLUT[d[i]];d[i+1]=HLUT[d[i+1]];d[i+2]=HLUT[d[i+2]];}w2.putImageData(id,0,y0);}
 return W2;
}

/* ---------- оверлей «катсцена хоррор-игры»: титул главы / летербокс / цель / иконка сохранения. Не больше одного текстового элемента ---------- */
const TC=document.createElement('canvas'),tcx=TC.getContext('2d');
function ovState(P,t){
 const o=P.ov,r={text:null,bars:0,save:0};if(!o||!o.on)return r;
 const env=(a,b,f)=>sstep(a,a+f,t)*(1-sstep(b-f,b,t));
 if(o.chapter&&t>=o.chapter.t0&&t<o.chapter.t1)r.text={kind:'chapter',a:env(o.chapter.t0,o.chapter.t1,.7)};
 else if(o.obj&&t>=o.obj.t0&&t<o.obj.t1)r.text={kind:'obj',a:env(o.obj.t0,o.obj.t1,.5)};
 for(const [a,b] of o.letter)r.bars=Math.max(r.bars,env(a,b,.4));
 if(o.save&&t>=o.save.t0)r.save=sstep(o.save.t0,o.save.t0+.3,t);
 return r;
}
NC.textState=(P,t)=>{if(P.mode==='atmo')return (P.title&&P.ov&&P.ov.on&&t>=P.atmo.endT&&P.atmo.endT<P.L)?['title']:[];const s=ovState(P,t);return s.text?[s.text.kind]:[];};
function pxText(txt,font,px,sc,x,y,a,ls){ // крупные «PS1»-буквы: рисуем мелко, масштабируем без сглаживания
 const w=Math.ceil((FW/sc)),h=Math.ceil(px*2.4);TC.width=w;TC.height=h;tcx.clearRect(0,0,w,h);tcx.font=font;tcx.textBaseline='middle';tcx.textAlign='left';
 let tw=0;for(const c of txt)tw+=tcx.measureText(c).width+ls;tw-=ls;let cx=(w-tw)/2;
 for(const c of txt){tcx.fillStyle='rgba(0,0,0,.9)';tcx.fillText(c,cx+1,h/2+1);tcx.fillStyle='rgba(222,214,196,1)';tcx.fillText(c,cx,h/2);cx+=tcx.measureText(c).width+ls;}
 fx.save();fx.imageSmoothingEnabled=false;fx.globalAlpha=clamp(a,0,1);fx.drawImage(TC,0,0,w,h,0,y-h*sc/2,w*sc,h*sc);fx.restore();
}
function overlay(P,t){
 const S=ovState(P,t);if(!P.ov||!P.ov.on)return;const g=fx;
 if(S.bars>.01){const h=Math.round(150*S.bars);g.fillStyle='#000';g.fillRect(0,0,FW,h);g.fillRect(0,FH-h,FW,h);}
 if(S.text){const q=S.text.a;
  if(S.text.kind==='chapter'){const br=.9+.1*Math.sin(t*2.3);g.fillStyle='rgba(0,0,0,'+(.38*q)+')';g.fillRect(0,FH*.3,FW,FH*.2);
   pxText(P.ov.chapter.label,'bold 11px Georgia,"Times New Roman",serif',11,3,0,FH*.355+Math.sin(t*1.4)*2,q*br*.8,3);
   pxText(P.ov.chapter.title,'bold 21px Georgia,"Times New Roman",serif',21,3,0,FH*.425+Math.sin(t*1.4+1)*2,q*br,2);}
  else pxText(P.ov.obj.text,'10px "Courier New",monospace',10,2,0,FH*.8,q*.75,1);
 }
 if(S.save>.01){const on=Math.floor(t*2.4)%2===0?1:.55,x=FW-132,y=FH-(S.bars>.01?190:130),u=3.2;g.save();g.globalAlpha=S.save*on;g.fillStyle='#e8e0cc';g.fillRect(x,y,24*u,24*u);g.fillStyle='#16130f';g.fillRect(x+5*u,y,14*u,8*u);g.fillRect(x+5*u,y+13*u,14*u,11*u);g.fillStyle='#e8e0cc';g.fillRect(x+7*u,y+15*u,10*u,2*u);g.fillRect(x+7*u,y+19*u,10*u,2*u);g.fillRect(x+14*u,y+1.5*u,3*u,5*u);g.restore();}
}


/* ======================================================================
   Режим «Атмосфера»: 8 локаций на ТОМ ЖЕ WebGL-движке, что и хоррор-миры «Ночного монтажа» (шейдеры setupFront: геометрия, перспектива, туман, свет, пост).
   Геометрия строится кубиками/балками/токарными телами/лоскутами (как meshesFrontier), свет запекается в вершины, объёмные конусы/блики/лучи — аддитивным проходом.
   Кадр — окно 4:3 / 16:9 / 1:1 по центру 720x1280, горизонт в нижней трети, ручная камера; «один план» / «нарезка в бит»; на хуке — поезд / фары / вспышка; в конце карточка названия.
   ====================================================================== */
const ALOCS=['street','yard','field','rails','grave','forest','dock','bus'];
const ALOC_ID={street:20,yard:21,field:22,rails:23,grave:24,forest:25,dock:26,bus:27,photo:28};
const ALOC_RU={street:'Ночная улица',yard:'Двор с фонарём',field:'Поле в синий час',rails:'Рельсы из окна поезда',grave:'Часовня и кресты',forest:'Лес на солнце',dock:'Мостки у воды',bus:'Салон ночного автобуса',photo:'Сцена по фото'};
const ALOC_COVER={street:12,yard:12,field:10,rails:10,grave:10,forest:10,dock:11,bus:1,photo:12};
const TOD={
 blue:{top:[16,30,64],hor:[132,160,196],glow:[224,206,190],fog:[96,118,150],ground:[26,34,44],sil:[10,14,24],lamp:[255,176,96]},
 night:{top:[4,7,16],hor:[44,50,76],glow:[255,170,90],fog:[30,36,56],ground:[12,14,18],sil:[3,4,8],lamp:[255,160,80]},
 dusk:{top:[40,36,74],hor:[240,152,100],glow:[255,204,130],fog:[124,92,104],ground:[32,26,32],sil:[12,9,16],lamp:[255,180,100]},
 over:{top:[170,178,180],hor:[238,242,240],glow:[255,255,250],fog:[196,206,204],ground:[46,54,50],sil:[14,18,16],lamp:[255,230,190]},
 day:{top:[92,136,176],hor:[222,234,238],glow:[255,250,230],fog:[176,204,194],ground:[44,74,38],sil:[12,26,12],lamp:[255,240,200]},
 sun:{top:[52,86,140],hor:[238,200,156],glow:[255,240,206],fog:[190,160,130],ground:[42,52,62],sil:[6,6,8],lamp:[255,240,200]}};
const LOCTOD={street:['night','dusk','blue'],yard:['night','blue'],field:['blue','dusk','over'],rails:['over','day','dusk'],grave:['over','night'],forest:['day','sun','blue'],dock:['sun','dusk','blue'],bus:['night'],photo:['night','blue','dusk','over','day','sun']};
const LOCGR={street:{ex:.98,de:.42,tint:[.98,1,1.04],bl:0},yard:{ex:.98,de:.4,tint:[1.02,1,.98],bl:0},field:{ex:1,de:.45,tint:[.97,1,1.04],bl:0},rails:{ex:1,de:.45,tint:[.93,1.02,1.03],bl:0},grave:{ex:1,de:1,tint:[1,1,1],bl:0},forest:{ex:.88,de:.52,tint:[.99,1.02,.97],bl:0},dock:{ex:.9,de:.48,tint:[1.03,1,.96],bl:0},bus:{ex:1.05,de:.4,tint:[1.01,.99,1],bl:0},photo:{ex:1,de:.4,tint:[1,1,1],bl:0}};
const LOCV={street:1.5,yard:.35,field:1.2,rails:16,grave:.7,forest:.9,dock:.55,bus:9};
const LOCH={street:1.65,yard:1.6,field:1.55,rails:2.3,grave:1.5,forest:1.5,dock:1.7,bus:1.25,photo:1.6};
const ZP=48;
const rgbs=(c,a)=>a===undefined?'rgb('+(c[0]|0)+','+(c[1]|0)+','+(c[2]|0)+')':'rgba('+(c[0]|0)+','+(c[1]|0)+','+(c[2]|0)+','+a+')';
const v3c=c=>[c[0]/255,c[1]/255,c[2]/255];
const mixc=(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t];

/* ---------- набор примитивов + запечённый свет и AO; текстуры — в шейдере по классу поверхности ---------- */
/* классы поверхности (mat): 30 кирпич, 31 бетон, 32 металл/ржавчина, 33 асфальт-плитка, 34 кора, 35 доски, 36 листва, 37 краска авто, 38 стекло, 39 камень */
const SF={brick:30,conc:31,metal:32,asph:33,bark:34,wood:35,leaf:36,paint:37,glass:38,stone:39};
function a3kit(R,lightsRef){
 const sets={main:{s:[],a:[],h:[]},int:{s:[],a:[],h:[]},train:{s:[],a:[],h:[]}};let cur=sets.main,bake=true,surf=0,subCell=0;let lights=lightsRef;const tris={n:0,objs:0};
 const sel=[];let selOpen=null;
 const sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],cr=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],un=a=>{const h=Math.hypot(a[0],a[1],a[2])||1;return [a[0]/h,a[1]/h,a[2]/h];},pr=(c,k)=>[c[0]*k,c[1]*k,c[2]*k];
 const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
 function lightAt(p,n){let m0=0,m1=0,m2=0;for(let i=0;i<lights.length;i++){const L=lights[i];for(let q=-1;q<=1;q++){const dx=L.p[0]-p[0],dy=L.p[1]-p[1],dz=L.p[2]+q*ZP-p[2],d2=dx*dx+dy*dy+dz*dz;if(d2>L.r2)continue;const d=Math.sqrt(d2)||1,nl=Math.max(.2,Math.abs(n[0]*dx+n[1]*dy+n[2]*dz)/d),f=L.I*nl/(1+d2/L.k);m0+=f*L.c[0];m1+=f*L.c[1];m2+=f*L.c[2];}}return [Math.min(m0,3.5),Math.min(m1,3.5),Math.min(m2,3.5)];}
 const ss=(a,b,x)=>{const t=Math.max(0,Math.min(1,(x-a)/(b-a)));return t*t*(3-2*t);};
 // дешёвая запечённая окклюзия: у земли, под карнизами/выступами (по высоте и наклону), в нишах
 function aoAt(p,n){let a=1;const ny=Math.abs(n[1]);if(ny<.7)a*=.5+.5*ss(0,1.2,p[1]);else if(n[1]>.7)a*=.82+.18*ss(0,.12,p[1]);return a;}
 function put(a,b,c,col,k,n,hide){tris.n++;const kk=(k===0&&surf)?surf:k;const tgt=kk===20?cur.a:cur.s;if(kk!==20)cur.h.push(hide||0);
  for(const p of [a,b,c]){let r=col[0],g=col[1],bl=col[2];if(bake&&kk!==20&&kk!==4){if(lights.length){const m=lightAt(p,n);r*=1+m[0];g*=1+m[1];bl*=1+m[2];}const ao=aoAt(p,n);r*=ao;g*=ao;bl*=ao;}tgt.push(p[0],p[1],p[2],n[0],n[1],n[2],r,g,bl,kk);}}
 function tri(a,b,c,col,k=0){const n=cr(sub(b,a),sub(c,a));if(Math.hypot(n[0],n[1],n[2])<1e-9)return;put(a,b,c,col,k,un(n),0);}
 function quad(a,b,c,d,col,k=0){let n1=cr(sub(b,a),sub(c,a)),n2=cr(sub(c,a),sub(d,a));const l1=Math.hypot(n1[0],n1[1],n1[2]),l2=Math.hypot(n2[0],n2[1],n2[2]);if(l1<1e-9&&l2<1e-9)return;const n=un(l1>=l2?n1:n2);put(a,b,c,col,k,n,1);put(a,c,d,col,k,n,2);}
 const lerp3=(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t];
 function quadS(a,b,c,d,col,k,cell){const la=Math.hypot(...sub(b,a)),lb=Math.hypot(...sub(d,a));let nu=Math.max(1,Math.ceil(la/cell)),nv=Math.max(1,Math.ceil(lb/cell));while(nu*nv>140){nu=Math.max(1,nu-1);nv=Math.max(1,nv-1);}
  if(nu*nv===1){quad(a,b,c,d,col,k);return;}
  const P=(i,j)=>lerp3(lerp3(a,b,i/nu),lerp3(d,c,i/nu),j/nv);
  for(let j=0;j<nv;j++)for(let i=0;i<nu;i++){quad(P(i,j),P(i+1,j),P(i+1,j+1),P(i,j+1),pr(col,.9+R()*.2),k);}}
 function face(a,b,c,d,col,k){if(subCell&&Math.max(Math.hypot(...sub(b,a)),Math.hypot(...sub(d,a)))>subCell*1.4)quadS(a,b,c,d,col,k,subCell);else quad(a,b,c,d,col,k);}
 function box(x,y0,z,w,h,d,col,k=0,yaw=0){tris.objs++;const cs=Math.cos(yaw),sn=Math.sin(yaw);const a=[[-1,0,-1],[1,0,-1],[1,1,-1],[-1,1,-1],[-1,0,1],[1,0,1],[1,1,1],[-1,1,1]].map(([u,v,q])=>[x+u*w*.5*cs-q*d*.5*sn,y0+v*h,z+u*w*.5*sn+q*d*.5*cs]);
  for(const [p,s] of [[[0,1,2,3],.9],[[7,6,5,4],.81],[[0,3,7,4],.71],[[1,5,6,2],.8],[[3,2,6,7],1.11],[[0,4,5,1],.6]]){const f=p.map(i=>a[i]);face(f[0],f[1],f[2],f[3],pr(col,s),k);}}
 function beam(a,b,w,col,k=0){const d=un(sub(b,a)),u=un(cr(d,Math.abs(d[1])>.9?[0,0,1]:[0,1,0])),v=cr(d,u);const pts=p=>[[-1,-1],[1,-1],[1,1],[-1,1]].map(([i,j])=>[p[0]+w*.5*(i*u[0]+j*v[0]),p[1]+w*.5*(i*u[1]+j*v[1]),p[2]+w*.5*(i*u[2]+j*v[2])]);const x=pts(a),y=pts(b);for(let i=0;i<4;i++){const n=(i+1)%4;quad(x[i],x[n],y[n],y[i],pr(col,.8+i*.075),k);}}
 // цилиндр/конус вдоль произвольной оси: n граней, крышки
 function cyl(a,b,r0,r1,n,col,k=0,caps=true,tw=0){tris.objs++;const d=un(sub(b,a)),u=un(cr(d,Math.abs(d[1])>.9?[1,0,0]:[0,1,0])),v=cr(d,u);
  const ring=(p,r)=>Array.from({length:n},(_,i)=>{const t=i/n*Math.PI*2+tw;return [p[0]+r*(Math.cos(t)*u[0]+Math.sin(t)*v[0]),p[1]+r*(Math.cos(t)*u[1]+Math.sin(t)*v[1]),p[2]+r*(Math.cos(t)*u[2]+Math.sin(t)*v[2])];});
  const A=ring(a,r0),B=ring(b,r1);for(let i=0;i<n;i++){const q=(i+1)%n;quad(A[i],A[q],B[q],B[i],pr(col,.78+.3*Math.abs(Math.cos(i/n*6.28))),k);}
  if(caps){for(let i=0;i<n;i++){const q=(i+1)%n;if(r1>1e-4)tri(B[i],B[q],b,pr(col,1.05),k);if(r0>1e-4)tri(A[q],A[i],a,pr(col,.6),k);}}}
 function lathe(x,y,z,rings,n,col,k=0,tilt=0,jit=0,sz=1){tris.objs++;const pts=rings.map(([hy,rad,dx=0])=>Array.from({length:n},(_,i)=>{const p=i/n*Math.PI*2+tilt;const j=1+(jit?(R()-.5)*jit:0);return [x+rad*Math.sin(p)*j+dx,y+hy,z+rad*Math.cos(p)*j*sz];}));for(let j=0;j<pts.length-1;j++)for(let i=0;i<n;i++){const q=(i+1)%n;quad(pts[j][i],pts[j][q],pts[j+1][q],pts[j+1][i],pr(col,.84+R()*.26),k);}}
 // икосфера с шумом вершин (кроны, кусты, камни)
 const IV=(()=>{const t=(1+Math.sqrt(5))/2,v=[[-1,t,0],[1,t,0],[-1,-t,0],[1,-t,0],[0,-1,t],[0,1,t],[0,-1,-t],[0,1,-t],[t,0,-1],[t,0,1],[-t,0,-1],[-t,0,1]].map(un);const f=[[0,11,5],[0,5,1],[0,1,7],[0,7,10],[0,10,11],[1,5,9],[5,11,4],[11,10,2],[10,7,6],[7,1,8],[3,9,4],[3,4,2],[3,2,6],[3,6,8],[3,8,9],[4,9,5],[2,4,11],[6,2,10],[8,6,7],[9,8,1]];return {v,f};})();
 function ico(x,y,z,rx,ry,rz,col,k=0,subd=1,jit=.3,flat=0){tris.objs++;const seed=Math.floor(R()*1e6);const nz=d=>{let h=Math.imul(Math.round(d[0]*997)+31,73856093)^Math.imul(Math.round(d[1]*997)+17,19349663)^Math.imul(Math.round(d[2]*997)+5,83492791)^seed;h^=h>>>13;h=Math.imul(h,0x5bd1e995);h^=h>>>15;return ((h>>>0)%10000)/10000;};
  const P=d=>{const q=1+(nz(d)-.5)*2*jit;return [x+d[0]*rx*q,y+d[1]*ry*q*(flat&&d[1]<0?.45:1),z+d[2]*rz*q];};
  const tri2=(a,b,c)=>{const cc=pr(col,.8+nz(un([a[0]+b[0],a[1]+b[1],a[2]+b[2]]))*.45);tri(P(a),P(b),P(c),cc,k);};
  for(const f of IV.f){const A=IV.v[f[0]],B=IV.v[f[1]],C=IV.v[f[2]];if(subd<1){tri2(A,B,C);continue;}const m=(p,q)=>un([p[0]+q[0],p[1]+q[1],p[2]+q[2]]),AB=m(A,B),BC=m(B,C),CA=m(C,A);tri2(A,AB,CA);tri2(AB,B,BC);tri2(CA,BC,C);tri2(AB,BC,CA);}}
 function blob(x,y,z,rx,ry,rz,col,n=6,jit=.35){return ico(x,y,z,rx,ry,rz,col,0,1,jit*.7);}
 function cone(x,y,z,r,h,col,n=5,k=0){return lathe(x,y,z,[[0,r],[h*.5,r*.55],[h,0]],n,col,k,R()*6,.2);}
 function cat(a,b,sag,segs,w,col,k=0){let p=a;for(let i=1;i<=segs;i++){const t=i/segs,q=[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t-sag*4*t*(1-t),a[2]+(b[2]-a[2])*t];beam(p,q,w,col,k);p=q;}}
 function grid(x0,x1,z0,z1,dx,dz,fy,cf,k=0){for(let z=z0;z<z1-1e-6;z+=dz)for(let x=x0;x<x1-1e-6;x+=dx){const V=(a,b)=>[a,fy(a,b),b];quad(V(x,z),V(x+dx,z),V(x+dx,z+dz),V(x,z+dz),cf(x+dx/2,z+dz/2),k);}}
 // лофт по сечениям (кольца точек), боковые грани + торцы
 function loft(rings,col,k=0,capEnds=true){tris.objs++;const n=rings[0].length;for(let j=0;j<rings.length-1;j++)for(let i=0;i<n;i++){const q=(i+1)%n;quad(rings[j][i],rings[j][q],rings[j+1][q],rings[j+1][i],pr(col,.8+.3*Math.abs(Math.cos(i/n*6.28+.7))),k);}
  if(capEnds){for(const [r,s] of [[rings[0],1],[rings[rings.length-1],-1]]){const c=[0,0,0];for(const p of r){c[0]+=p[0]/n;c[1]+=p[1]/n;c[2]+=p[2]/n;}for(let i=0;i<n;i++){const q=(i+1)%n;if(s>0)tri(r[q],r[i],c,pr(col,.7),k);else tri(r[i],r[q],c,pr(col,.7),k);}}}}
 // аддитивные детали (только мягкие объёмы света; без блик-дисков и лучей-полос)
 function addQuad(a,b,c,d,col){put(a,b,c,col,20,[0,1,0]);put(a,c,d,col,20,[0,1,0]);}
 function glow(){}
 function lcone(x,y,z,rt,rb,h,col,n=8){tris.objs++;const t=cur.a;const P=(j,i)=>{const p=i/n*Math.PI*2,rr=j?rb:rt;return [x+rr*Math.sin(p),y-(j?h:0),z+rr*Math.cos(p)];};const push=(p,c)=>t.push(p[0],p[1],p[2],0,1,0,c[0],c[1],c[2],20),z0=[0,0,0];for(let i=0;i<n;i++){const q=(i+1)%n;push(P(0,i),col);push(P(0,q),col);push(P(1,q),z0);push(P(0,i),col);push(P(1,q),z0);push(P(1,i),z0);tris.n+=2;}}
 function strip(){}function ray(){}
 function light(x,y,z,c,I,k,r){lights.push({p:[x,y,z],c,I,k,r2:r*r});}
 // выделяемые объекты (для оранжевого контура «Блендера»): диапазон вершин в main-наборе
 function beginSel(id,c,r){selOpen={id,set:cur===sets.main?'main':'x',a:cur.s.length/10,c,r};}
 function endSel(){if(selOpen&&selOpen.set==='main'){selOpen.b=cur.s.length/10;if(selOpen.b>selOpen.a)sel.push(selOpen);}selOpen=null;}
 return {tri,quad,quadS,box,beam,cyl,lathe,ico,blob,cone,cat,grid,loft,addQuad,glow,lcone,strip,ray,light,lights,tris,sel,beginSel,endSel,
  useLights:a=>{lights=a||lightsRef;},surf:v=>{surf=v||0;},sub:c=>{subCell=c||0;},set:n=>{cur=sets[n];},bakeOn:v=>{bake=v;},sets,R};
}

/* ---------- общие детали ---------- */
const mul=(c,k)=>[c[0]*k,c[1]*k,c[2]*k];
// окна: ниша со стеклом, рама-фаска, переплёт, подоконник на кронштейнах, перемычка; балконы и кондиционеры
function a3windows(K,R,xw,nx,z0,z1,y0,y1,o){const cw=o.cw||1.1,ch=o.ch||1.5,sx=o.sx||2.2,sy=o.sy||3,x=xw+nx*.03;const fr=o.frame||[.17,.17,.18];
 for(let y=y0;y+ch<y1;y+=sy)for(let z=z0+.8;z+cw<z1-.4;z+=sx){const lit=R()<o.lit,col=lit?mul(o.litc,.65+R()*.8):mul(o.dark,.7+R()*.6),k=lit?4:SF.glass,xg=x-nx*.1;
  K.surf(0);
  K.quad([xg,y,z],[xg,y,z+cw],[xg,y+ch,z+cw],[xg,y+ch,z],col,k);
  const ib=.09;// фаска рамы: 4 трапеции от внешнего контура к нише
  const O=[[x+nx*.03,y-ib,z-ib],[x+nx*.03,y-ib,z+cw+ib],[x+nx*.03,y+ch+ib,z+cw+ib],[x+nx*.03,y+ch+ib,z-ib]],I=[[xg,y,z],[xg,y,z+cw],[xg,y+ch,z+cw],[xg,y+ch,z]];
  for(let i=0;i<4;i++){const q=(i+1)%4;K.quad(O[i],O[q],I[q],I[i],mul(fr,.8+i*.12),SF.conc);}
  if(R()<.8){K.quad([xg+nx*.02,y+ch*.5-.025,z],[xg+nx*.02,y+ch*.5-.025,z+cw],[xg+nx*.02,y+ch*.5+.025,z+cw],[xg+nx*.02,y+ch*.5+.025,z],fr,SF.conc);K.quad([xg+nx*.02,y,z+cw*.5-.025],[xg+nx*.02,y,z+cw*.5+.025],[xg+nx*.02,y+ch,z+cw*.5+.025],[xg+nx*.02,y+ch,z+cw*.5-.025],fr,SF.conc);}
  K.surf(SF.conc);K.box(xw+nx*.14,y-.13,z+cw/2,.3,.07,cw+.34,o.sill||[.3,.3,.32]);K.box(xw+nx*.08,y-.26,z+.15,.12,.14,.07,[.2,.2,.2]);K.box(xw+nx*.08,y-.26,z+cw-.15,.12,.14,.07,[.2,.2,.2]);K.box(xw+nx*.07,y+ch+ib,z+cw/2,.12,.1,cw+.36,mul(o.sill||[.3,.3,.32],.8));
  if(!lit&&R()<.28){K.surf(0);const cc=mul(o.curt||[.35,.3,.3],.5+R()*.5);K.quad([xg+nx*.03,y+.1,z+.05],[xg+nx*.03,y+.1,z+cw*.5],[xg+nx*.03,y+ch,z+cw*.5],[xg+nx*.03,y+ch,z+.05],cc,0);}
  if(o.balc&&R()<o.balc){K.surf(SF.conc);K.box(xw+nx*.65,y-.22,z+cw/2,1.2,.14,cw+.9,[.28,.27,.27]);K.surf(SF.metal);for(let q=0;q<=6;q++)K.beam([xw+nx*1.2,y-.1,z-.3+q*(cw+.6)/6],[xw+nx*1.2,y+.95,z-.3+q*(cw+.6)/6],.03,[.1,.1,.1]);K.beam([xw+nx*1.2,y+.95,z-.3],[xw+nx*1.2,y+.95,z+cw+.3],.05,[.12,.12,.12]);if(R()<.4){K.surf(SF.metal);K.box(xw+nx*.9,y+.0,z+cw*.3,.5,.5,.6,[.3,.3,.3]);}}
  else if(o.ac&&R()<o.ac){K.surf(SF.metal);K.box(xw+nx*.4,y+ch*.2,z+cw*.5,.5,.45,.7,[.36,.36,.36]);}
  }K.surf(0);}
// автомобиль: кузов-лофт с фасками, салон-стекло, колёса-цилиндры, зеркала, фары, бампера
function a3car(K,R,x,z,yaw,col,o={}){const c=Math.cos(yaw),s=Math.sin(yaw),P=(lx,y,lz)=>[x+lx*c+lz*s,y,z-lx*s+lz*c];
 K.beginSel('car',[x,.8,z],2.6);const ring=(w,y0,y1,zz,ch)=>[[-w+ch,y0],[w-ch,y0],[w,y0+ch],[w,y1-ch],[w-ch,y1],[-w+ch,y1],[-w,y1-ch],[-w,y0+ch]].map(([lx,y])=>P(lx,y,zz));
 const body=[[2.2,.5,.52,.72,.08],[2.05,.34,.68,.86,.12],[1.4,.3,.74,.9,.12],[.4,.3,.76,.92,.12],[-.8,.3,.76,.92,.12],[-1.5,.3,.7,.9,.12],[-2.05,.32,.66,.88,.12],[-2.22,.45,.55,.76,.08]];
 K.surf(SF.paint);K.loft(body.map(([zz,y0,y1,w,ch])=>ring(w,y0,y1,zz,ch)),col,SF.paint);
 // капот/крыша: кабина (стекло) + крыша
 const cab=[[1.05,.74,.74,.78],[.55,.74,1.2,.74],[-.6,.74,1.34,.72],[-1.35,.74,1.2,.74],[-1.62,.74,.76,.76]];
 K.surf(SF.glass);K.loft(cab.map(([zz,y0,y1,w])=>ring(w,y0,y1,zz,.1)),[.03,.045,.07],SF.glass,true);
 K.surf(SF.paint);K.loft([ring(.7,1.31,1.37,.52,.05),ring(.7,1.31,1.37,-.7,.05),ring(.66,1.28,1.37,-1.3,.05)],mul(col,1.05),SF.paint,true);
 for(const sx of[-1,1]){const a=P(sx*.78,.98,.6);K.box(a[0],.96,a[2],.14,.12,.12,mul(col,.7),0,yaw);}// зеркала
 K.surf(0);
 for(const sx of[-.83,.83])for(const sz of[-1.35,1.45]){const p0=P(sx-.1*Math.sign(sx),.34,sz),p1=P(sx+.14*Math.sign(sx),.34,sz);K.cyl(p0,p1,.34,.34,12,[.03,.03,.035],0);const q0=P(sx+.13*Math.sign(sx),.34,sz),q1=P(sx+.16*Math.sign(sx),.34,sz);K.cyl(q0,q1,.2,.2,8,[.28,.28,.3],SF.metal);}
 K.surf(SF.metal);K.box(P(0,0,2.18)[0],.22,P(0,0,2.18)[2],1.7,.16,.14,[.08,.08,.09],0,yaw);K.box(P(0,0,-2.28)[0],.22,P(0,0,-2.28)[2],1.7,.16,.14,[.08,.08,.09],0,yaw);K.surf(0);
 for(const sx of[-.62,.62]){const a=P(sx,.6,-2.2);K.box(a[0],.55,a[2],.4,.13,.06,o.tail||[1.5,.09,.07],4,yaw);if(o.head){const b=P(sx,.6,2.2);K.box(b[0],.55,b[2],.4,.15,.06,[1.5,1.4,1.15],4,yaw);K.lcone(b[0],.6,b[2]+Math.cos(yaw)*.3,.1,1.0,8,[.2,.19,.15],8);}}
 K.endSel();}
function a3tree(K,R,x,z,h,col,o={}){const trunk=o.trunk||[.24,.18,.13];
 K.beginSel('tree',[x,h*.5,z],h*.5);
 if(o.pine){K.surf(SF.bark);K.lathe(x,0,z,[[0,.28],[h*.1,.2],[h*.5,.12],[h*.8,.07]],6,trunk,SF.bark,R()*6,.2);K.surf(SF.leaf);for(let k=0;k<6;k++){const r=2.0-k*.3;K.cone(x,h*(.18+k*.13),z,r,h*.28,mul(col,2.6),7,SF.leaf);}K.surf(0);K.endSel();return;}
 K.surf(SF.bark);K.lathe(x,0,z,[[0,.46],[.35,.3],[h*.3,.2],[h*.55,.15],[h*.8,.1],[h*.9,.07]],7,trunk,SF.bark,R()*6,.18);
 const n=3+Math.floor(R()*2),cr=1.4+h*.1;for(let k=0;k<n;k++){const a=R()*6.28,rr=R()*cr*.7;K.cyl([x,h*.5,z],[x+Math.cos(a)*rr,h*.78,z+Math.sin(a)*rr],.11,.05,5,trunk,SF.bark,false);K.surf(SF.leaf);K.ico(x+Math.cos(a)*rr,h*.8+R()*.7,z+Math.sin(a)*rr,cr*(.8+R()*.5),cr*(.7+R()*.4),cr*(.8+R()*.5),mul(col,2.6*(.8+R()*.4)),SF.leaf,1,.4,1);K.surf(SF.bark);}
 K.surf(0);K.endSel();}
function a3lamp(K,R,x,z,side,o={}){const hgt=o.h||5.6,lc=o.c,I=o.I===undefined?1.6:o.I;const bx=x-side*.95,by=hgt;
 K.light(bx,by-.2,z,lc,I,o.k||14,o.r||26);K.beginSel('lamp',[x,hgt*.5,z],hgt*.5);K.surf(SF.metal);
 K.lathe(x,0,z,[[0,.24],[.12,.2],[.3,.13],[.5,.12],[.58,.16],[.66,.1],[hgt*.6,.085],[hgt,.065]],8,[.07,.07,.075],SF.metal);
 K.cyl([x,hgt,z],[x-side*.4,hgt+.22,z],.05,.045,6,[.07,.07,.075],SF.metal,false);K.cyl([x-side*.4,hgt+.22,z],[bx,hgt+.1,z],.045,.04,6,[.07,.07,.075],SF.metal,false);
 K.box(bx,hgt-.12,z,.58,.1,.3,[.1,.1,.11]);K.lathe(bx,hgt-.34,z,[[0,.12],[.1,.17],[.2,.2],[.22,.0]],8,[.09,.09,.1],SF.metal);
 K.surf(0);K.lathe(bx,hgt-.26,z,[[0,.0],[.0,.13],[.12,.14],[.15,0]],8,mul(lc,2.2),4);
 K.surf(0);K.lcone(bx,hgt-.2,z,.22,2.4,hgt-.2,mul(lc,.05),10);K.endSel();}
function a3shrubs(K,R,x0,x1,z0,z1,n,col){K.surf(SF.leaf);for(let i=0;i<n;i++)K.ico(x0+R()*(x1-x0),.3+R()*.2,z0+R()*(z1-z0),.5+R()*.6,.4+R()*.35,.5+R()*.6,mul(col,.7+R()*.6),SF.leaf,1,.35,1);K.surf(0);}
function a3scatter(K,R,n,x0,x1,z0,z1,r0,r1,col,k,subd=0,y=0){K.surf(k);for(let i=0;i<n;i++){const r=r0+R()*(r1-r0);K.ico(x0+R()*(x1-x0),y+r*.25,z0+R()*(z1-z0),r,r*(.4+R()*.4),r*(.7+R()*.5),mul(col,.65+R()*.7),k,subd,.3,1);}K.surf(0);}
function a3tufts(K,R,x0,x1,z0,z1,n,col,hh){for(let i=0;i<n;i++){const x=x0+R()*(x1-x0),z=z0+R()*(z1-z0),h=hh*(.5+R()*.8),c=mul(col,.7+R()*.7);for(let k=0;k<3;k++){const a=k*2.1+R(),w=.05+R()*.05;K.tri([x-Math.cos(a)*w,0,z-Math.sin(a)*w],[x+Math.cos(a)*w,0,z+Math.sin(a)*w],[x+Math.sin(a)*h*.3,h,z-Math.cos(a)*h*.3],c,1);}}}
// решётчатая опора с изоляторами на траверсах
function a3pylon(K,x,z,H,col,o={}){K.surf(SF.metal);const b=2.6,t=.8,lv=[0,.34,.62,.82,1];const L=[[-1,-1],[1,-1],[1,1],[-1,1]];const at=(k,f)=>[x+L[k][0]*(b+(t-b)*f)*.5,H*f,z+L[k][1]*(b+(t-b)*f)*.5];
 for(let k=0;k<4;k++)K.beam(at(k,0),at(k,1),.16,col);
 for(let i=0;i<lv.length-1;i++){for(let k=0;k<4;k++){const n=(k+1)%4;K.beam(at(k,lv[i]),at(n,lv[i+1]),.08,col);K.beam(at(n,lv[i]),at(k,lv[i+1]),.08,col);K.beam(at(k,lv[i+1]),at(n,lv[i+1]),.08,col);}}
 const arms=o.arms||[.62,.82],ends=[];for(const f of arms){const y=H*f,len=(o.len||4.2)*(1-f*.2);for(const s of[-1,1]){K.beam([x,y,z],[x+s*len,y,z],.14,col);K.beam([x,y+1.1,z],[x+s*len,y,z],.07,col);
  for(let q=0;q<4;q++)K.cyl([x+s*len,y-.1-q*.12,z],[x+s*len,y-.2-q*.12,z],.1-q*.01,.1-q*.01,8,[.5,.55,.5],SF.stone);
  K.cyl([x+s*len,y-.08,z],[x+s*len,y-.6,z],.03,.03,5,[.2,.2,.2],SF.metal,false);ends.push([x+s*len,y-.62,z]);}}K.surf(0);return ends;}
function a3train(K,R,len,xt){K.set('train');K.bakeOn(false);K.surf(SF.metal);const cars=Math.ceil(len/22);for(let c=0;c<cars;c++){const z0=c*22;K.box(xt,.9,z0+10.5,3.1,3.2,21,[.2,.22,.26]);K.box(xt,.4,z0+10.5,3.0,.7,20.8,[.1,.1,.11]);K.box(xt,4.1,z0+10.5,2.6,.25,20.5,[.55,.57,.6]);
  for(let w=0;w<8;w++){const zz=z0+1.4+w*2.5;for(const sx of[-1,1]){const lit=R()<.85;K.quad([xt+sx*1.56,2.0,zz],[xt+sx*1.56,2.0,zz+1.7],[xt+sx*1.56,3.3,zz+1.7],[xt+sx*1.56,3.3,zz],lit?[1.5,1.2,.7]:[.05,.07,.1],lit?4:0);}}
  for(const bz of[3,18]){for(const sz of[-.9,.9])K.box(xt,.1,z0+bz+sz,2.6,.7,.5,[.05,.05,.06]);}}
 K.box(xt,.6,len+2.5,3.0,3.4,5,[.25,.1,.1]);K.glow(xt-1.1,1.6,len+5.2,1.3,[.8,.75,.55]);K.glow(xt+1.1,1.6,len+5.2,1.3,[.8,.75,.55]);K.surf(0);K.bakeOn(true);K.set('main');}

/* ---------- 1. ночная улица (и внешний мир автобуса) ---------- */
function a3street(K,R,S,o={}){const lc=v3c(S.tod.lamp),side=[1,-1],neon=!!o.neon,sp=neon?8:12;
 const bpal=[[.3,.2,.17],[.34,.3,.26],[.22,.25,.3],[.36,.28,.22]];
 for(let i=0;i<ZP/sp;i++)for(const sd of side){const z=2+i*sp+(sd>0?0:sp/2);a3lamp(K,R,sd*4.15,z%ZP,sd,{c:lc,I:1.0,k:20,h:5.4+R()*.5});}
 K.grid(-3.6,3.6,0,ZP,1.2,1.2,()=>0,(x,z)=>mul([.06,.065,.075],.8+R()*.45),3);
 for(const sd of side){K.grid(sd*3.6-(sd>0?0:3),sd*3.6+(sd>0?3:0),0,ZP,1.5,1.5,()=>.14,(x,z)=>mul([.23,.22,.21],.85+R()*.3),2);
  for(let z=0;z<ZP;z+=4)K.box(sd*3.6,0,z+2,.22,.18,3.95,[.4,.39,.38],SF.conc);
  K.grid(sd*6.6-(sd>0?0:5),sd*6.6+(sd>0?5:0),0,ZP,2.5,2.5,()=>.1,(x,z)=>mul([.05,.08,.05],.6+R()*.7),1);}
 for(let z=1;z<ZP;z+=6)K.box(0,0,z,.14,.03,2.2,[.7,.66,.45]);
 for(const sd of side){let z=-2;while(z<ZP){const len=9+R()*6,h=10+R()*14,col=bpal[Math.floor(R()*bpal.length)],x=sd*(10.5+R()*1.6),w=7+R()*3,z1=Math.min(ZP+4,z+len);
   K.sub(1.7);K.box(x+sd*w*.5,0,(z+z1)/2,w,h,z1-z,col,SF.brick);K.sub(0);K.box(x-sd*.25,h-.5,(z+z1)/2,.9,.5,z1-z+.4,mul(col,1.2),SF.conc);K.box(x-sd*.12,h-1.3,(z+z1)/2,.5,.12,z1-z+.2,mul(col,1.1),SF.conc);K.box(x+sd*w*.5,h,(z+z1)/2,w*.7,1.2,(z1-z)*.8,mul(col,.7),SF.conc);K.box(x-sd*.14,0,(z+z1)/2,.3,.9,z1-z+.1,mul(col,.6),SF.stone);
   K.surf(SF.metal);for(const zc of[z+.25,z1-.25]){K.cyl([x-sd*.15,.1,zc],[x-sd*.15,h-1.2,zc],.055,.055,6,[.1,.1,.11],SF.metal,false);for(let yb=1.5;yb<h-1.2;yb+=3.2)K.box(x-sd*.12,yb,zc,.14,.08,.14,[.12,.12,.12],SF.metal);}K.surf(0);
   const xw=x-sd*0,nx=-sd;a3windows(K,R,xw,nx,z+.3,z1-.3,3.6,h-.6,{lit:neon?.55:.3,litc:[1.5,1.05,.6],dark:[.035,.05,.08],sill:[.35,.33,.3],balc:.14,ac:.1});
   // первый этаж: витрины, двери, козырьки
   for(let q=z+1;q<z1-2.5;q+=3.4+R()*1.5){const lit=R()<.6;K.quad([xw+nx*.04,.35,q],[xw+nx*.04,.35,q+2.3],[xw+nx*.04,2.7,q+2.3],[xw+nx*.04,2.7,q],lit?mul(neon?[1.2,.8,.42]:[1.5,1.1,.6],.8+R()*.5):[.04,.05,.07],lit?4:SF.glass);if(lit&&R()<.8)K.light(xw+nx*.5,1.6,q+1.1,neon?[.75,.6,.35]:[.8,.6,.35],.5,6,9);K.box(xw+nx*.5,2.9,q+1.15,1.0,.12,2.8,mul(col,.5),SF.conc);K.box(xw+nx*.06,.05,q+1.15,.1,2.7,2.5,[.1,.1,.11],SF.metal);}
   if(R()<.7)for(let q=z+2;q<z1-2;q+=4.5)K.box(xw+nx*.5,h*.5+R()*3,q,1.1,.07,1.8,[.1,.1,.1]);
   z=z1+R()*.8;}}
 for(const sd of side)for(let z=1.5;z<ZP;z+=8+R()*3){a3tree(K,R,sd*5.7,z,4.2+R()*1.5,mul([.08,.16,.07],.8+R()*.5));}
 for(const sd of side){let z=R()*8;while(z<ZP-5){a3car(K,R,sd*2.45,z,sd>0?0:Math.PI,mul([[.3,.05,.05],[.05,.1,.22],[.18,.18,.2],[.04,.08,.06],[.4,.4,.38]][Math.floor(R()*5)],.8+R()*.4),{head:R()<.1&&sd<0});z+=6+R()*9;}}
 for(const sd of side)for(let z=3;z<ZP;z+=9){K.surf(SF.metal);K.lathe(sd*3.5,.14,z,[[0,.12],[.1,.1],[.55,.09],[.7,.13],[.76,.0]],8,[.45,.4,.14],SF.metal);K.cyl([sd*5,.14,z+3],[sd*5,1.0,z+3],.3,.28,10,[.1,.14,.1],SF.metal,true);K.cyl([sd*5,1.0,z+3],[sd*5,1.06,z+3],.33,.33,10,[.07,.1,.07],SF.metal,true);K.surf(0);}
 for(let i=0;i<ZP/sp;i++){const z=(2+i*sp)%ZP;K.cat([-4.2,7.2,z],[4.2,7.3,z],.5,6,.04,[.03,.03,.03]);}
 if(neon)for(const sd of side)for(let z=3;z<ZP;z+=9+R()*5){const c=[[1.3,.8,.35],[.6,.9,1.1],[1.2,.55,.2]][Math.floor(R()*3)];K.box(sd*9.4,4+R()*3,z,.15,.8,2.6,c,4);K.light(sd*8.8,4.5,z,mul(c,.5),.7,10,16);}
 if(neon)for(let z=6;z<ZP;z+=24){K.lathe(-2.2,0,z,[[0,.1],[4.8,.1]],5,[.1,.1,.1]);K.box(-2.2,4.4,z,.3,1.2,.3,[.06,.06,.06]);K.box(-2.2,5.1,z,.18,.18,.12,[.2,1.8,.4],4);K.box(-2.2,4.7,z,.18,.18,.12,[.1,.1,.1],0);K.glow(-2.2,5.1,z,.9,[.05,.4,.1]);}
 // мусор, урны, люки, плакаты
 for(let i=0;i<22;i++){const sd=side[i%2];K.box(sd*(3.8+R()*2),.14,R()*ZP,.25+R()*.2,.2+R()*.5,.25+R()*.3,[.2,.2,.18],0,R()*3);}
 for(let z=0;z<ZP;z+=8)K.lathe(R()*2.4-1.2,0,z+R()*6,[[0,.5],[.03,.5]],10,[.03,.03,.035],0);
 a3scatter(K,R,110,-3.5,3.5,0,ZP,.03,.09,[.14,.14,.14],SF.stone,0);a3scatter(K,R,36,-9,9,0,ZP,.06,.2,[.12,.12,.11],SF.stone,1,.0);}

/* ---------- 2. двор с фонарём ---------- */
function a3yard(K,R,S){const lc=v3c(S.tod.lamp),pan=[[.5,.48,.43],[.42,.44,.47],[.5,.4,.33]];
 K.light(1.5,6.4,10,mul(lc,1),2.4,22,24);K.light(-6,4.8,30,lc,1.3,14,22);K.light(7,4.8,40,lc,1.2,14,22);
 a3lamp(K,R,2.45,10,1,{c:lc,I:0,h:6.6,k:1,r:1});a3lamp(K,R,-5,30,1,{c:lc,I:0,h:5.0});a3lamp(K,R,8,40,-1,{c:lc,I:0,h:5.0});
 K.glow(1.5,6.4,10,3.2,mul(lc,.7));
 K.grid(-14,14,0,ZP,2,2,(x,z)=>.03*Math.sin(x*.5+z*.4),(x,z)=>Math.abs(x)<9?mul([.07,.07,.075],.8+R()*.4):mul([.06,.09,.05],.7+R()*.5),3);
 K.grid(-14,-9,0,ZP,2.5,2.5,()=>.12,()=>mul([.06,.1,.05],.7+R()*.5),1);K.grid(9,14,0,ZP,2.5,2.5,()=>.12,()=>mul([.06,.1,.05],.7+R()*.5),1);
 for(const sd of[-1,1]){const x=sd*17,w=14,col=mul(pan[Math.floor(R()*3)],.9);let z=-3;while(z<ZP){const len=22,h=16;const z1=Math.min(ZP+6,z+len);
   K.sub(2);K.box(x,0,(z+z1)/2,w,h,z1-z,col,SF.conc);K.sub(0);K.box(x-sd*7.1,h,(z+z1)/2,.5,.5,z1-z,mul(col,1.2),SF.conc);K.box(x-sd*7.05,0,(z+z1)/2,.3,.9,z1-z+.1,mul(col,.6),SF.stone);K.surf(SF.metal);for(const zc of[z+.3,z1-.3])K.cyl([x-sd*7.12,.1,zc],[x-sd*7.12,h-.4,zc],.06,.06,6,[.12,.12,.12],SF.metal,false);K.surf(0);
   for(let q=z+2;q<z1-2;q+=2.9){K.box(x-sd*6.9,0,q,.06,h,.08,mul(col,.6));}
   a3windows(K,R,x-sd*7,-sd,z+.3,z1-.3,2.6,h-.4,{cw:1.25,ch:1.3,sx:2.9,sy:3.0,lit:.32,litc:[1.5,1.1,.65],dark:[.04,.05,.08],sill:[.42,.4,.38],balc:.2,ac:.12});
   for(let q=z+3;q<z1-3;q+=2.9*2)for(let y=4.5;y<h-1;y+=3){if(R()<.7)K.box(x-sd*7.4,y,q+1,.9,.9,2.4,[.2,.2,.22]);}
   const dz=z+6+R()*5;K.box(x-sd*7.4,0,dz,.7,2.4,1.6,[.12,.1,.09]);K.quad([x-sd*7.08,0,dz-.7],[x-sd*7.08,0,dz+.7],[x-sd*7.08,2.2,dz+.7],[x-sd*7.08,2.2,dz-.7],[1.4,1.0,.55],4);K.box(x-sd*7.9,2.5,dz,1.6,.15,2.6,[.14,.14,.15]);K.light(x-sd*7.4,2.2,dz,[1,.75,.4],.9,6,10);K.glow(x-sd*7.3,2.4,dz,1.3,[.35,.25,.12]);
   z=z1;}}
 for(const sd of[-1,1])for(let z=2;z<ZP-3;z+=4.2+R()*.6){if(R()<.7)a3car(K,R,sd*5.6,z,Math.PI/2*(R()<.5?1:-1)*.0+ (sd>0?0:Math.PI),mul([[.3,.05,.05],[.05,.1,.22],[.2,.2,.22],[.35,.35,.3],[.04,.12,.08]][Math.floor(R()*5)],.8+R()*.4),{head:R()<.12});}
 for(let k=0;k<3;k++){const z=14+k*1.3,x=-6.6;K.box(x,0,z,.9,1.05,.8,[.06,.2,.08]);K.box(x,1.05,z,.95,.07,.85,[.05,.14,.06]);}
 K.box(-6.7,0,24,1.6,1.4,3,[.12,.22,.12]);K.box(-6.7,1.4,24,1.7,.1,3.1,[.1,.1,.1]);
 // детская площадка: качели, песочница, горка
 K.surf(SF.metal);
 const sx=4.8,sz=20;for(const dx of[-1.2,1.2]){K.beam([sx+dx,0,sz-.8],[sx+dx*.6,2.4,sz],.1,[.6,.15,.1]);K.beam([sx+dx,0,sz+.8],[sx+dx*.6,2.4,sz],.1,[.6,.15,.1]);}K.beam([sx-.8,2.4,sz],[sx+.8,2.4,sz],.1,[.6,.15,.1]);
 for(const dx of[-.4,.4]){K.beam([sx+dx,2.4,sz],[sx+dx,.55,sz],.02,[.05,.05,.05]);K.box(sx+dx,.5,sz,.4,.06,.2,[.3,.2,.1]);}
 K.box(3,0,26,2.4,.25,2.4,[.3,.25,.15]);K.box(3,0.01,26,2.1,.28,2.1,[.35,.32,.22]);
 K.box(-3,.45,14,1.8,.08,.5,[.3,.2,.1]);K.box(-3.7,0,14,.1,.45,.4,[.1,.1,.1]);K.box(-2.3,0,14,.1,.45,.4,[.1,.1,.1]);
 K.surf(0);
 for(let i=0;i<14;i++)a3tree(K,R,(R()<.5?-1:1)*(8.5+R()*3),R()*ZP,5+R()*4,mul([.08,.15,.06],.7+R()*.7),{pine:R()<.15});
 K.surf(SF.metal);for(const x of[-9,9])for(let z=0;z<ZP;z+=1.6)K.beam([x,0,z],[x,.9,z],.05,[.1,.1,.1]);K.beam([-9,.9,0],[-9,.9,ZP],.04,[.1,.1,.1]);K.beam([9,.9,0],[9,.9,ZP],.04,[.1,.1,.1]);K.surf(0);
 a3shrubs(K,R,-13,-9,0,ZP,16,[.06,.14,.06]);a3shrubs(K,R,9,13,0,ZP,16,[.06,.14,.06]);
 for(let i=0;i<22;i++)K.box(-8+R()*16,.02,R()*ZP,.4+R()*.5,.04,.4+R()*.5,[.2,.2,.18],0,R()*3);
 for(let z=0;z<ZP;z+=1)for(let k=0;k<2;k++)K.lathe(R()*16-8,0,z+R(),[[0,.5+R()*.8],[.03,.5]],9,[.05,.05,.06],0);}

/* ---------- 3. поле в синий час ---------- */
function a3field(K,R,S){const per=(z,a=1,k=1)=>Math.sin(z/ZP*6.2832*k+a);const tx=z=>1.3*per(z,.4);
 K.grid(-45,45,0,ZP,3,2.4,(x,z)=>.45*Math.sin(x*.11+z*.13)+.3*Math.sin(z/ZP*6.2832*2+x*.08)*Math.min(1,Math.abs(x)/10),(x,z)=>mul(Math.abs(x-tx(z))<1.6?[.12,.1,.08]:[.1,.13,.08],.7+R()*.7),1);
 for(let z=0;z<ZP;z+=1.2){const a=tx(z),b=tx(z+1.2);K.quad([a-1.6,.06,z],[a+1.6,.06,z],[b+1.6,.06,z+1.2],[b-1.6,.06,z+1.2],mul([.17,.13,.1],.7+R()*.5),3);
  for(const s of[-.8,.8])K.quad([a+s-.25,.075,z],[a+s+.25,.075,z],[b+s+.25,.075,z+1.2],[b+s-.25,.075,z+1.2],[.07,.055,.045],3);}
 for(let i=0;i<5;i++){const z=4+i*9+R()*4,x=tx(z)+(R()<.5?-.8:.8);K.quad([x-.7,.09,z],[x+.7,.09,z],[x+.7,.09,z+1.6],[x-.7,.09,z+1.6],mul(v3c(S.tod.hor),.75),4);}
 a3tufts(K,R,-14,14,0,ZP,1100,[.14,.2,.1],.75);a3tufts(K,R,-40,40,0,ZP,500,[.12,.17,.09],.7);
 for(let i=0;i<ZP/24;i++){const z=6+i*24;const e=a3pylon(K,-14,z,24,[.04,.045,.05],{arms:[.55,.75,.9],len:4.6});
  const e2=a3pylon(K,-14,z+24,24,[.04,.045,.05],{arms:[.55,.75,.9],len:4.6});for(let k=0;k<e.length;k++)K.cat(e[k],e2[k],1.5,8,.05,[.03,.03,.03]);}
 K.surf(SF.wood);for(let i=0;i<ZP/16;i++){const z=i*16+5;const x=tx(z)-2.2;K.lathe(x,0,z,[[0,.16],[2,.13],[5.4,.1]],7,[.14,.1,.07],SF.wood);K.beam([x-.9,5.1,z],[x+.9,5.1,z],.08,[.14,.1,.07]);K.beam([x-.9,4.7,z],[x+.9,4.7,z],.07,[.14,.1,.07]);for(const q of[-.8,-.3,.3,.8])K.cyl([x+q,5.1,z],[x+q,5.32,z],.045,.03,6,[.5,.5,.45],SF.stone,true);K.beam([x,3.6,z],[x+.5,4.9,z],.06,[.14,.1,.07]);}K.surf(0);
 for(let i=0;i<ZP/16-1;i++)K.cat([tx(i*16+5)-3.1,5.1,i*16+5],[tx(i*16+21)-3.1,5.1,i*16+21],.5,6,.03,[.03,.03,.03]);
 // вышка вдали
 {const x=9,z=ZP-2,H=44,bb=3;const at=(k,f)=>[x+[-1,1,0][k]*(bb*(1-f)+.4)*.5*(k===2?0:1),H*f,z+(k===2?1:-.5)*(bb*(1-f)+.4)*.6];for(let k=0;k<3;k++)K.beam(at(k,0),at(k,1),.28,[.05,.05,.06]);
  for(let i=0;i<14;i++){const f=i/14,f2=(i+1)/14;for(let k=0;k<3;k++){const n=(k+1)%3;K.beam(at(k,f),at(n,f2),.1,[.05,.05,.06]);K.beam(at(n,f),at(k,f2),.1,[.05,.05,.06]);}}
  for(const f of[.5,.8,1]){K.box(x,H*f,z+.1,.3,.3,.3,[1.8,.12,.08],4);K.glow(x,H*f,z+.1,2.2,[.7,.05,.03]);}}
 for(let i=0;i<18;i++){const x=(R()<.5?-1:1)*(18+R()*18),z=R()*ZP;a3tree(K,R,x,z,6+R()*6,mul([.06,.1,.06],.7+R()*.6),{pine:R()<.45});}
 for(let i=0;i<30;i++)a3tree(K,R,(R()<.5?-1:1)*(34+R()*8),R()*ZP,8+R()*6,[.04,.07,.05],{pine:R()<.5});
 K.surf(SF.wood);for(let z=0;z<ZP;z+=2.4){K.box(6,0,z,.1,.95,.1,[.12,.09,.06],SF.wood,R()*.3);}K.beam([6,.85,0],[6,.85,ZP],.05,[.1,.09,.07]);K.beam([6,.5,0],[6,.5,ZP],.05,[.1,.09,.07]);K.surf(0);
 K.sub(1.1);K.surf(SF.wood);K.box(-8,0,10,3,2.2,3.6,[.2,.12,.1]);K.sub(0);K.tri([-9.7,2.2,8],[-6.3,2.2,8],[-8,3.4,8],[.14,.09,.08]);K.tri([-9.7,2.2,12],[-6.3,2.2,12],[-8,3.4,12],[.14,.09,.08]);K.quad([-9.7,2.2,8],[-9.7,2.2,12],[-8,3.4,12],[-8,3.4,8],[.12,.08,.07]);K.quad([-6.3,2.2,8],[-6.3,2.2,12],[-8,3.4,12],[-8,3.4,8],[.1,.07,.06]);K.surf(0);
 K.quad([-6.48,.8,9.2],[-6.48,.8,10.8],[-6.48,1.8,10.8],[-6.48,1.8,9.2],[1.6,1.1,.5],4);K.light(-6,1.4,10,[1,.7,.35],1.0,8,12);K.glow(-6.3,1.3,10,1.8,[.4,.25,.12]);
 for(let i=0;i<5;i++){const x=R()*20-6,z=R()*ZP;K.lathe(x,0,z,[[0,.0],[0,.9],[.9,.9],[.9,0]],8,[.22,.2,.1],0,R(),0,.5);}
 a3scatter(K,R,120,-14,14,0,ZP,.05,.2,[.15,.14,.12],SF.stone,0);a3shrubs(K,R,-14,14,0,ZP,30,[.08,.12,.06]);}

/* ---------- 4. рельсы из окна поезда ---------- */
function a3rails(K,R,S){const bal=[.16,.15,.14],ss=v3c(S.tod.glow);
 K.grid(-60,60,0,ZP,3,2.4,(x,z)=>x>-2&&x<9?-.012*Math.abs(x-3)+(Math.abs(x-3)>4.5?-.5*(Math.abs(x-3)-4.5):0):-0.5+.35*Math.sin(x*.08+z*.12),(x,z)=>mul(x>-3&&x<10?[.15,.14,.13]:[.12,.17,.08],.7+R()*.6),1);
 for(const x0 of[4.5,0]){K.grid(x0-2.2,x0+2.2,0,ZP,1.1,1.2,()=>.1,()=>mul(bal,.7+R()*.7),SF.stone);
  for(const s of[-.72,.72]){K.surf(SF.metal);K.box(x0+s,.15,ZP/2,.07,.13,ZP,[.3,.29,.28],SF.metal);K.box(x0+s,.28,ZP/2,.2,.07,ZP,[.4,.38,.36],SF.metal);K.box(x0+s,.1,ZP/2,.18,.05,ZP,[.2,.18,.16],SF.metal);K.surf(0);}
  K.surf(SF.wood);for(let z=.3;z<ZP;z+=.62){K.box(x0,.06,z,2.5,.15,.24,[.1,.07,.05],SF.wood,(R()-.5)*.05);for(const s of[-.72,.72])K.box(x0+s,.215,z,.24,.02,.2,[.2,.18,.16],SF.metal);}K.surf(0);
  for(let i=0;i<150;i++){const px=x0+(R()-.5)*3.6,pz=R()*ZP;K.ico(px,.04+R()*.04,pz,.05+R()*.07,.04+R()*.04,.05+R()*.07,mul(bal,1.1+R()*.7),SF.stone,0,.25);}}
 K.surf(SF.metal);for(let z=0;z<ZP;z+=12){const x=2.6;K.beam([x,0,z],[x,6.2,z],.22,[.14,.15,.16]);K.beam([x,5.4,z],[x+4.6,5.9,z],.1,[.14,.15,.16]);K.beam([x,6.0,z],[x+4.6,5.9,z],.08,[.14,.15,.16]);K.box(x+4.5,5.5,z,.3,.3,.3,[.5,.5,.45]);K.cat([x+4.5,5.8,z],[x+4.5,5.8,z+12],.25,6,.03,[.03,.03,.03]);K.cat([x+4.5,5.3,z],[x+4.5,5.3,z+12],.5,6,.03,[.03,.03,.03]);
  K.box(x,0,z,.7,.5,.7,[.2,.2,.2],SF.conc);}
 for(let z=0;z<ZP;z+=24){K.beam([8,0,z+3],[8,7,z+3],.2,[.1,.08,.06]);K.beam([7,6.3,z+3],[9,6.3,z+3],.1,[.1,.08,.06]);K.beam([7.2,6.9,z+3],[8.8,6.9,z+3],.1,[.1,.08,.06]);}
 K.cat([8,6.3,3],[8,6.3,27],.7,8,.03,[.03,.03,.03]);K.cat([8,6.3,27],[8,6.3,51],.7,8,.03,[.03,.03,.03]);K.surf(0);
 K.box(9,0,10,.3,2.6,.3,[.1,.1,.1]);K.box(9,2.4,10,.4,.9,.3,[.1,.1,.1]);K.box(9.01,2.8,10,.14,.14,.1,[1.7,.15,.1],4);K.glow(9.2,2.9,10,1.4,[.5,.04,.03]);
 a3shrubs(K,R,6,11,0,ZP,34,[.08,.14,.06]);a3shrubs(K,R,-3,-1,0,ZP,16,[.08,.14,.06]);
 a3tufts(K,R,-3,12,0,ZP,420,[.16,.2,.1],.8);
 for(let i=0;i<26;i++)a3tree(K,R,(R()<.5?-1:1)*(13+R()*5)+4,R()*ZP,8+R()*7,mul([.07,.13,.06],.7+R()*.6),{pine:R()<.35});
 for(let i=0;i<ZP/24;i++){const z=10+i*24,e=a3pylon(K,24,z,26,[.05,.05,.055],{arms:[.6,.8],len:4}),e2=a3pylon(K,24,z+24,26,[.05,.05,.055],{arms:[.6,.8],len:4});for(let k=0;k<e.length;k++)K.cat(e[k],e2[k],1.5,8,.05,[.03,.03,.03]);}
 K.sub(1.2);K.box(26,0,30,6,3.5,8,[.25,.18,.14],SF.brick);K.sub(0);K.box(26,3.5,30,6.4,.4,8.4,[.1,.08,.07]);K.quad([22.98,.8,28],[22.98,.8,29.6],[22.98,2.4,29.6],[22.98,2.4,28],[1.5,1.1,.55],4);K.light(22.6,1.5,29,[1,.7,.35],1,8,12);
 for(let z=0;z<ZP;z+=3)K.beam([-5,0,z],[-5,1.1,z],.07,[.1,.1,.1]);K.beam([-5,1,0],[-5,1,ZP],.03,[.1,.1,.1]);}

/* ---------- 5. часовня и кресты (ч/б) ---------- */
function a3grave(K,R,S){const st=[[.36,.35,.34],[.3,.3,.3],[.4,.39,.37]],px=z=>.9*Math.sin(z/ZP*6.2832+.7);
 K.grid(-30,30,0,ZP,2.5,2,(x,z)=>.06*Math.sin(x*.4+z*.5)+.1*Math.sin(x*.12),(x,z)=>mul(Math.abs(x-px(z))<1.2?[.19,.17,.15]:[.08,.1,.07],.7+R()*.7),1);
 for(let z=0;z<ZP;z+=1.5){const a=px(z),b=px(z+1.5);K.quad([a-1.1,.07,z],[a+1.1,.07,z],[b+1.1,.07,z+1.5],[b-1.1,.07,z+1.5],mul([.22,.2,.18],.7+R()*.5),2);}
 a3tufts(K,R,-14,14,0,ZP,900,[.1,.13,.08],.55);
 K.surf(SF.stone);
 for(const sd of[-1,1])for(let z=1;z<ZP;z+=1.9+R()*1.6){const x=sd*(2.1+R()*4.5)+px(z)*.3,c=mul(st[Math.floor(R()*3)],.7+R()*.6),ty=Math.floor(R()*5),h=1.0+R()*1.4,tw=(R()-.5)*.14;
  K.box(x,0,z,.6,.12,1.9,mul(c,.8),0,tw);K.blob(x,.1,z+.3,.35,.14,.9,[.08,.1,.07],6,.3);
  if(ty===0||ty===1){K.box(x,0,z-.7,.28,h,.22,c,0,tw);K.box(x,h*.68,z-.7,.85,.2,.22,c,0,tw);}
  else if(ty===2){K.box(x,0,z-.7,.6,h*.8,.2,c,0,tw);K.lathe(x,h*.8,z-.7,[[0,.3],[.12,.22],[.2,0]],7,c,0,0,0,.5);}
  else if(ty===3){K.box(x,0,z-.7,.35,h*.7,.3,c,0,tw);K.box(x,h*.7,z-.7,.5,.1,.4,mul(c,.8));K.box(x,h*.78,z-.7,.2,.5,.2,c,0,tw);K.box(x,h*.92,z-.7,.55,.16,.2,c,0,tw);}
  else {K.box(x,0,z-.7,.3,h*.55,.3,c,0,tw);K.box(x,h*.55,z-.7,.2,.9,.2,c,0,tw);K.box(x,h*.55+.55,z-.7,.7,.16,.2,c,0,tw);for(let a=0;a<8;a++){const t=a/8*6.28;K.beam([x+Math.cos(t)*.22,h*.55+.62+Math.sin(t)*.22,z-.8],[x+Math.cos(t+.8)*.22,h*.55+.62+Math.sin(t+.8)*.22,z-.8],.05,c);}}
  if(R()<.35)K.box(x+.3,0,z+.9,.28,.35,.2,[.2,.17,.15]);
  if(R()<.3)K.lathe(x+.55,0,z+.4,[[0,.12],[.22,.14],[.3,.09]],6,[.3,.28,.25]);}
 K.surf(0);
 // хапель
 {const x=-9,z=30,col=[.42,.4,.38];K.surf(SF.stone);K.sub(1.2);K.box(x,0,z,6,5.2,8,col);K.sub(0);K.box(x,5.2,z,6.4,.25,8.4,mul(col,.7));
  for(const sd of[-1,1]){K.quad([x+sd*3.1,5.2,z-4.2],[x+sd*3.1,5.2,z+4.2],[x,8,z+4.2],[x,8,z-4.2],[.09,.09,.1]);}K.tri([x-3.1,5.2,z-4.25],[x+3.1,5.2,z-4.25],[x,8,z-4.25],[.35,.34,.33]);K.tri([x-3.1,5.2,z+4.25],[x+3.1,5.2,z+4.25],[x,8,z+4.25],[.35,.34,.33]);
  K.box(x+3.4,0,z+4,1.2,5.2,1.0,col);K.box(x+3.4,0,z-4,1.2,5.2,1.0,col);K.box(x,5.0,z+4.5,2.2,2.4,2.2,col);K.lathe(x,7.2,z+4.5,[[0,1.7],[2.2,.05]],4,[.08,.08,.09],0,.78);K.box(x,9.2,z+4.5,.12,1.2,.12,[.1,.1,.1]);K.box(x,10.0,z+4.5,.6,.12,.12,[.1,.1,.1]);
  for(let i=0;i<3;i++){const zz=z-2.5+i*2.5;K.quad([x+3.12,1.3,zz-.5],[x+3.12,1.3,zz+.5],[x+3.12,3.4,zz+.5],[x+3.12,3.4,zz-.5],i===1?[1.2,1,.7]:[.04,.04,.05],i===1?4:0);K.lathe(x+3.12,3.4,zz,[[0,.5],[.4,.3],[.7,.0]],6,[.05,.05,.06],0,0,0,.1);}
  K.light(x+3.8,1.8,z,[1,.8,.5],.7,6,10);K.glow(x+3.6,2.2,z,2,[.3,.22,.12]);K.box(x+3.15,0,z+4.2,.1,2.6,1.2,[.1,.08,.07]);K.surf(0);}
 a3shrubs(K,R,-9,9,0,ZP,46,[.07,.1,.06]);a3scatter(K,R,260,-8,8,0,ZP,.04,.14,[.2,.19,.17],SF.stone,0);a3scatter(K,R,40,-9,9,0,ZP,.15,.4,[.3,.29,.27],SF.stone,1);
 // забор, ворота
 K.surf(SF.metal);
 for(const sd of[-1,1]){for(let z=0;z<ZP;z+=1.1){K.beam([sd*9,0,z],[sd*9,1.5,z],.06,[.05,.05,.06]);K.tri([sd*9-.06,1.5,z],[sd*9+.06,1.5,z],[sd*9,1.72,z],[.05,.05,.06]);}K.beam([sd*9,1.3,0],[sd*9,1.3,ZP],.05,[.05,.05,.06]);K.beam([sd*9,.3,0],[sd*9,.3,ZP],.05,[.05,.05,.06]);}
 K.surf(0);
 for(let i=0;i<7;i++){const x=(R()<.5?-1:1)*(8+R()*7),z=R()*ZP;const h=5+R()*3;K.lathe(x,0,z,[[0,.38],[.4,.26],[h*.3,.2],[h,.08]],7,[.05,.045,.04],SF.bark,0,.3);const br=n=>{let p=[x,h*.5,z];for(let k=0;k<n;k++){const a=R()*6.28,l=1+R()*1.8,q=[p[0]+Math.cos(a)*l,p[1]+1+R(),p[2]+Math.sin(a)*l];K.cyl(p,q,.09-k*.01,.05,5,[.05,.045,.04],SF.bark,false);const q2=[q[0]+Math.cos(a+1)*l*.6,q[1]+.8,q[2]+Math.sin(a+1)*l*.6];K.beam(q,q2,.07,[.05,.045,.04]);p=[x,h*(.5+k*.08),z];}};br(6);}
 K.lathe(3.5,0,16,[[0,.2],[.2,.2]],6,[.3,.28,.25]);{const x=3.5,z=16;K.box(x,0,z,1.6,.4,1.2,[.32,.3,.28]);K.box(x,.4,z,.25,3.6,.25,[.36,.34,.32]);K.box(x,2.9,z,1.4,.22,.25,[.36,.34,.32]);K.blob(x,3.3,z,.2,.25,.2,[.35,.33,.3],5,.1);}
 for(let i=0;i<10;i++)K.lathe((R()<.5?-1:1)*(1.8+R()*3),0,R()*ZP,[[0,.12],[.28,.07]],5,[.9,.9,.85],0);}

/* ---------- 6. лес на солнце ---------- */
function a3forest(K,R,S){const bark=[.2,.15,.1],px=z=>1.6*Math.sin(z/ZP*6.2832+.3),sun=v3c(S.tod.glow);
 K.grid(-26,26,0,ZP,2.4,2,(x,z)=>.35*Math.sin(x*.21+z*.27)+.25*Math.sin(z/ZP*6.2832*2+x*.1),(x,z)=>mul(Math.abs(x-px(z))<1?[.2,.16,.1]:[.09,.16,.06],.7+R()*.8),1);
 for(let z=0;z<ZP;z+=1.2){const a=px(z),b=px(z+1.2);K.quad([a-.9,.15,z],[a+.9,.15,z],[b+.9,.15,z+1.2],[b-.9,.15,z+1.2],mul([.26,.2,.12],.7+R()*.6),3);}
 a3tufts(K,R,-18,18,0,ZP,900,[.1,.22,.08],.9);
 for(let i=0;i<52;i++){let x=(R()<.5?-1:1)*(1.8+R()*14),z=R()*ZP;if(Math.abs(x-px(z))<1.4)x+=3.2*(x>0?1:-1);const h=13+R()*8,rr=.3+R()*.3,l=(R()-.5)*.08;
  K.lathe(x,0,z,[[0,rr*2.1],[.3,rr*1.5],[.8,rr*1.15],[h*.4,rr],[h*.8,rr*.7],[h,rr*.5,h*l]],8,mul(bark,.7+R()*.7),SF.bark,R()*6,.15);
  for(let k=0;k<3;k++){const a=R()*6.28,y=h*(.55+R()*.3);K.cyl([x+h*l*y/h,y,z],[x+Math.cos(a)*2.2,y+1.4,z+Math.sin(a)*2.2],.09,.04,5,mul(bark,.8),SF.bark,false);}K.surf(SF.leaf);
  const cx=x+h*l;for(let k=0;k<3;k++)K.blob(cx+(R()-.5)*3,h+R()*2.5,z+(R()-.5)*3,2.2+R()*1.6,1.6+R()*1.2,2.2+R()*1.6,mul([.2,.42,.14],.8+R()*.9),7,.45);K.surf(0);}
 for(let i=0;i<46;i++){const x=(R()<.5?-1:1)*(1+R()*13),z=R()*ZP;if(Math.abs(x-px(z))<1.2)continue;const n=5+Math.floor(R()*3),c=mul([.08,.22,.07],.6+R()*.8);for(let k=0;k<n;k++){const a=k/n*6.28+R()*.4,l=.7+R()*.5;K.tri([x,0,z],[x+Math.cos(a+.25)*.14,.05,z+Math.sin(a+.25)*.14],[x+Math.cos(a)*l,.6+R()*.3,z+Math.sin(a)*l],c,1);}}
 for(let i=0;i<8;i++){const x=(R()<.5?-1:1)*(2+R()*10),z=R()*ZP,a=R()*3;K.cyl([x,.28,z],[x+Math.cos(a)*4,.33,z+Math.sin(a)*4],.28,.24,7,mul(bark,.8),SF.bark,true);K.lathe(x,0,z,[[0,.0],[.2,.24],[.4,.0]],6,[.09,.2,.07],1);}
 K.surf(SF.stone);for(let i=0;i<24;i++)K.ico((R()<.5?-1:1)*(1.5+R()*12),.2,R()*ZP,.4+R()*.8,.3+R()*.4,.4+R()*.8,mul([.22,.22,.2],.6+R()*.6),SF.stone,1,.3,1);K.surf(0);
 a3scatter(K,R,90,-14,14,0,ZP,.06,.22,[.18,.18,.16],SF.stone,0);a3shrubs(K,R,-14,14,0,ZP,34,[.07,.14,.06]);
 for(let i=0;i<9;i++){const x=(R()-.5)*24,z=R()*ZP;const a=[x+6,24,z+9],b=[x,0,z];K.ray(a,b,.5+R()*.5,2.4+R()*1.6,[0,0,0],mul(sun,.09+R()*.07));}
 for(let i=0;i<140;i++){const x=(R()-.5)*30,z=R()*ZP;K.glow(x,.4+R()*4,z,.1+R()*.08,mul(sun,.9));}}

/* ---------- 7. мостки у воды ---------- */
function a3dock(K,R,S){const sun=v3c(S.tod.glow),sx=(S.sunX||0),E=S.ext||0;
 K.set('main');K.bakeOn(false);
 K.grid(-30,30,-4,60+E,1.6,1.6,(x,z)=>.025*Math.sin(x*1.3+z*.9)+.02*Math.sin(x*.7-z*1.7),(x,z)=>mul([.1,.19,.22],.8+R()*.4),7);K.grid(-70,70,-8,96+E,3.5,3.5,(x,z)=>(Math.abs(x)<30&&z<60+E&&z>-4)?-.02:0,(x,z)=>mul([.1,.19,.22],.8+R()*.4),7);
 K.grid(-70,70,84+E,110+E,5,4,(x,z)=>3.5*Math.max(0,Math.sin(x*.07+1)*.5+.5)*(1-Math.abs(z-95-E)/16)+.4*Math.sin(x*.4),(x,z)=>mul([.04,.07,.05],.7+R()*.7),0);
 for(let i=0;i<70;i++)a3tree(K,R,(R()-.5)*120,86+E+R()*20,5+R()*5,[.03,.06,.04],{pine:R()<.45});
 K.bakeOn(true);a3scatter(K,R,260,-30,30,40+E,62+E,.15,.7,[.16,.15,.14],SF.stone,1,-.1);a3scatter(K,R,300,-12,12,0,42+E,.03,.08,[.2,.17,.14],SF.stone,0,-.1);K.bakeOn(false);
 K.bakeOn(true);
 K.surf(SF.wood);for(let z=0;z<42+E;z+=.26){const bw=2.3+(R()-.5)*.04;K.box(0,.38+(R()<.12?(R()-.5)*.025:0),z+.13,bw,.06,.215,mul([.34,.24,.15],.7+R()*.6),SF.wood,(R()-.5)*.02);if(R()<.5)for(const sx of[-1,1])K.box(sx*1.0,.415,z+.13,.025,.012,.025,[.15,.15,.15],SF.metal);}
 for(let z=1.5;z<42+E;z+=3)K.box(0,.2,z,2.5,.15,.2,[.22,.15,.1],SF.wood);
 for(const s of[-1,1]){K.box(s*1.05,.1,(42+E)/2,.14,.28,42+E,[.25,.17,.1]);K.box(s*1.05,.0,(42+E)/2,.14,.12,42+E,[.2,.14,.09]);}
 for(let z=0;z<42+E;z+=3){for(const s of[-1,1]){K.lathe(s*1.05,-1.6,z,[[0,.17],[1.9,.15],[2.1,.12]],7,[.15,.1,.07],SF.wood,R()*6,.2);K.beam([s*1.05,.95,z],[s*1.05,.4,z],.05,[.2,.14,.1]);}}
 for(const s of[-1,1])for(let z=0;z<42+E;z+=3){K.beam([s*1.05,.95,z],[s*1.05,.95,z+3],.04,[.5,.45,.35]);K.beam([s*1.05,.95,z],[s*1.05,.7,z+1.5],.02,[.4,.35,.3]);}
 for(const z of[6,18,28]){K.lathe(1.2,.4,z,[[0,.12],[.35,.1],[.38,.16],[.42,.12]],8,[.12,.1,.08],SF.metal);}
 K.surf(0);
 // лодка
 {const x=3.3,z=14;K.box(x,-.1,z,1.3,.1,3.2,[.3,.22,.14],0,.1);K.beam([x-.65,.3,z-1.6],[x-.7,-.05,z],.06,[.3,.22,.14]);K.beam([x+.65,.3,z-1.6],[x+.7,-.05,z],.06,[.3,.22,.14]);K.box(x-.65,0,z,.08,.4,3,[.32,.24,.15],0,.1);K.box(x+.65,0,z,.08,.4,3,[.32,.24,.15],0,.1);K.beam([x,.2,z+1.5],[1.1,.8,z+2],.03,[.5,.45,.35]);}
 for(let i=0;i<46+Math.round(E*.8);i++){const x=(R()<.5?-1:1)*(4+R()*10),z=R()*(36+E);for(let k=0;k<4;k++)K.beam([x+k*.12,-.2,z],[x+k*.12+(R()-.5)*.3,1.5+R()*.7,z+(R()-.5)*.2],.03,[.09,.12,.05],1);K.lathe(x,1.5,z,[[0,.05],[.3,.05],[.35,0]],5,[.2,.12,.07]);}
 // солнечная дорожка
 K.bakeOn(false);for(let i=0;i<220;i++){const z=6+R()*70,x=sx*z*2.2+(R()-.5)*(3+z*.12);K.addQuad([x-.5,.02,z],[x+.5,.02,z],[x+.5,.02,z+.14],[x-.5,.02,z+.14],mul(sun,.25+R()*.6));}
 K.strip([sx*6*2.2,.03,5],[sx*(80+E)*2.2,.03,80+E],.8,9,mul(sun,.35),[0,0,0]);K.bakeOn(true);}

/* ---------- 8. салон ночного автобуса ---------- */
function a3bus(K,R,S){a3street(K,R,S,{neon:true});
 K.set('int');K.bakeOn(true);const lc=[1.4,1.25,1.05];const il=[];K.useLights(il);for(let z=-10;z<=10;z+=4)K.light(0,2.25,z,[1.0,.88,.62],5,5,9);
 K.surf(SF.asph);K.box(0,-.05,0,2.7,.05,24,[.07,.07,.075],SF.asph);K.surf(SF.metal);K.box(0,2.45,0,2.7,.06,24,[.2,.2,.21],SF.metal);
 for(const sd of[-1,1]){K.box(sd*1.33,0,0,.1,.95,24,[.14,.14,.16],SF.metal);K.box(sd*1.33,2.05,0,.1,.5,24,[.14,.14,.16],SF.metal);for(let z=-11;z<=11;z+=1.3){K.box(sd*1.3,.9,z,.14,1.2,.12,[.1,.1,.11],SF.metal);K.box(sd*1.26,.9,z,.04,1.2,.2,[.07,.07,.08],SF.metal);}K.box(sd*1.28,.9,0,.08,.05,24,[.04,.04,.04]);K.box(sd*1.28,2.0,0,.08,.05,24,[.04,.04,.04]);
  for(let z=-11.4;z<=11.4;z+=1.3)K.quad([sd*1.27,.97,z],[sd*1.27,.97,z+1.18],[sd*1.27,2.03,z+1.18],[sd*1.27,2.03,z],[.02,.03,.05],SF.glass);}
 for(const z of[-8,-4,0,4,8])K.box(0,2.38,z,.5,.04,2.2,lc,4);
 K.surf(SF.metal);for(let z=-11;z<=11;z+=2){const sd=R()<.5?-1:1;K.cyl([sd*.5,2.1,z],[sd*.5,.55,z],.022,.022,8,[.55,.55,.58],SF.metal,true);}
 K.cyl([0,2.2,-12],[0,2.2,12],.025,.025,8,[.5,.5,.55],SF.metal,true);
 for(let z=-10;z<=10;z+=2.6){const sd=R()<.5?-1:1;K.cyl([sd*.25,2.2,z],[sd*.25,1.75,z],.008,.008,4,[.1,.1,.1],0,false);K.box(sd*.25,1.62,z,.14,.02,.1,[.15,.15,.15],SF.metal);K.box(sd*.25,1.62,z,.14,.14,.02,[.1,.1,.1],SF.metal);}
 K.surf(SF.stone);
 for(let z=-10.5;z<=11;z+=1.2){for(const sd of[-1,1]){const x=sd*.85,col=R()<.5?[.07,.1,.2]:[.2,.06,.06];K.box(x,0,z,.5,.45,.5,col);K.box(x,.45,z+(.2),.5,.7,.1,col,0,0);K.box(x,.5,z+.17,.44,.6,.07,mul(col,1.15));K.box(x,1.05,z+.2,.32,.2,.08,mul(col,1.2));K.box(x+sd*.22,0,z,.06,.5,.4,[.05,.05,.05],SF.metal);for(const q of[-.2,.2])K.box(x+q,0,z,.04,.08,.04,[.05,.05,.05],SF.metal);}}
 K.surf(0);K.useLights(null);K.bakeOn(true);K.set('main');}

/* ---------- сборка мира, камера, рендер ---------- */
const A3SKY={street:null,yard:null,field:null,rails:null,grave:null,forest:null,dock:null,bus:null};
function a3cfg(S){const T=S.tod,n=S.todName,fillMap={night:[.34,.38,.54],blue:[.5,.58,.78],dusk:[.74,.56,.52],over:[.9,.95,.95],day:[.95,.98,.95],sun:[.95,.86,.72]};
 const fill=fillMap[n].slice();if(S.name==='bus'){fill[0]*=.8;fill[1]*=.8;fill[2]*=.85;}
 const dens={night:.036,blue:.03,dusk:.026,over:.026,day:.02,sun:.018}[n]*(S.name==='grave'?1.15:S.name==='forest'?1.2:1)*(S.name==='dock'?.6:1)*(S.fogMul||1);
 const hz=mixc(v3c(T.fog),v3c(T.hor),.7);
 return {haze:hz,sky:v3c(T.top),hor:v3c(T.hor),sunCol:v3c(T.glow),sunI:0,fill,dens,sunD:[S.sunX*2.4,.14+S.sunH,.97],
  env:2};}
function a3build(S){const R=rng(hash(S.seed+'@3d')),lights=[],K=a3kit(R,lights);
 ({street:a3street,yard:a3yard,field:a3field,rails:a3rails,grave:a3grave,forest:a3forest,dock:a3dock,bus:a3bus,photo:a3photo})[S.name](K,R,S);
 if(S.hook==='train')a3train(K,rng(hash(S.seed+'@train')),72,S.name==='rails'?4.5:16);
 const F=a=>new Float32Array(a);
 const BP=[[[1,0,0],[0,1,0],[0,0,1]],[[1,1,0],[0,1,0],[0,1,1]],[[1,0,1],[0,1,1],[0,0,1]]];
 const bary=h=>{const b=new Float32Array(h.length*9);for(let i=0;i<h.length;i++){const q=BP[h[i]];for(let v=0;v<3;v++)for(let c=0;c<3;c++)b[i*9+v*3+c]=q[v][c];}return b;};
 const baryA=n=>{const b=new Float32Array(n*3);for(let i=0;i<n;i++)b[i*3+i%3]=1;return b;};
 const M={main:F(K.sets.main.s),mainA:F(K.sets.main.a),int:F(K.sets.int.s),intA:F(K.sets.int.a),train:F(K.sets.train.s),trainA:F(K.sets.train.a),lights,tris:K.tris.n,objs:K.tris.objs,per:S.name!=='dock',sel:K.sel};
 for(const k of['main','int','train']){M['b'+k]=bary(K.sets[k].h);M['b'+k+'A']=baryA(M[k+'A'].length/10);}
 {const ax=[],Q=(x0,z0,x1,z1,c)=>{const y=.04;for(const p of[[x0,y,z0],[x1,y,z0],[x1,y,z1],[x0,y,z0],[x1,y,z1],[x0,y,z1]])ax.push(p[0],p[1],p[2],0,1,0,c[0],c[1],c[2],21);};
  Q(-.05,0,.05,ZP,[.55,.95,.22]);for(const z of[0,24])Q(-70,z-.05,70,z+.05,[1,.2,.15]);M.ax=F(ax);M.bax=baryA(ax.length/10);}
 return M;}
function a3stats(A){const m=A.mesh;return m?{tris:Math.round((m.main.length+m.mainA.length)/30*(m.per?3:1)+(m.int.length+m.intA.length)/30),objs:m.objs}:null;}
/* ---------- маршрут: непрерывная ходьба от первого лица по свободному коридору (без склеек) ---------- */
function a3jog(bd,z){const f=(a,b)=>{const t=Math.min(1,Math.max(0,(z-a)/(b-a)));return t*t*(3-2*t);};return bd?bd.dir*bd.dx*(f(6,12)-f(26,32)):0;} // сдвиг прохода по x на высоте z тайла (S-поворот в сцене по фото)
function a3occ(m,name,S){ // сетка занятости: точки поверхности в полосе «тело» (0,6..1,9 м), период ZP по z
 const G=.1,XR=28,nx=Math.round(2*XR/G),nz=Math.round(ZP/G),occ=new Uint8Array(nx*nz),a=m.main;
 const mark=(x,z)=>{const ix=Math.floor((x+XR)/G);if(ix<0||ix>=nx)return;const iz=(((Math.floor(z/G))%nz)+nz)%nz;occ[iz*nx+ix]=1;};
 for(let i=0;i+29<a.length;i+=30){
  const x0=a[i],y0=a[i+1],z0=a[i+2],x1=a[i+10],y1=a[i+11],z1=a[i+12],x2=a[i+20],y2=a[i+21],z2=a[i+22];
  if(Math.max(y0,y1,y2)<.6||Math.min(y0,y1,y2)>1.9)continue;
  if(Math.min(x0,x1,x2)>XR||Math.max(x0,x1,x2)<-XR)continue;
  const el=Math.max(Math.hypot(x1-x0,y1-y0,z1-z0),Math.hypot(x2-x0,y2-y0,z2-z0),Math.hypot(x2-x1,y2-y1,z2-z1));
  if(a[i+9]===1&&el<1.4)continue; // мягкая трава/кустики (mat 1) — пройти насквозь допустимо
  const n=Math.min(110,Math.max(1,Math.ceil(el/.07)));
  for(let u=0;u<=n;u++)for(let v=0;v<=n-u;v++){const bu=u/n,bv=v/n,bw=1-bu-bv,y=bw*y0+bu*y1+bv*y2;if(y<.6||y>1.9)continue;mark(bw*x0+bu*x1+bv*x2,bw*z0+bu*z1+bv*z2);}
 }
 if(name==='photo'&&S&&S.scene&&S.scene.bend){const sc=S.scene,L=sc.layout,bd=sc.bend; // «снаружи» здания — занято: иначе замкнутый маршрут уходит за стену
  for(let iz=0;iz<nz;iz++){const jz=a3jog(bd,(iz+.5)*G),xa=-L.Wl+jz-.15,xb=L.Wr+jz+.15;for(let ix=0;ix<nx;ix++){const x=-XR+(ix+.5)*G;if(x<xa||x>xb)occ[iz*nx+ix]=1;}}}
 return {occ,G,XR,nx,nz};}
function a3dist(O){ // расстояние до занятых клеток (в клетках), период по z
 const {occ,nx,nz}=O,d=new Float32Array(nx*nz).fill(999);for(let i=0;i<d.length;i++)if(occ[i])d[i]=0;
 for(let pass=0;pass<2;pass++){
  for(let iz=0;iz<nz;iz++)for(let ix=0;ix<nx;ix++){let v=d[iz*nx+ix];
   const t=(a,b,w)=>{if(b>=0&&b<nx){const q=d[((a+nz)%nz)*nx+b]+w;if(q<v)v=q;}};t(iz-1,ix,1);t(iz,ix-1,1);t(iz-1,ix-1,1.41);t(iz-1,ix+1,1.41);d[iz*nx+ix]=v;}
  for(let iz=nz-1;iz>=0;iz--)for(let ix=nx-1;ix>=0;ix--){let v=d[iz*nx+ix];
   const t=(a,b,w)=>{if(b>=0&&b<nx){const q=d[((a+nz)%nz)*nx+b]+w;if(q<v)v=q;}};t(iz+1,ix,1);t(iz,ix+1,1);t(iz+1,ix+1,1.41);t(iz+1,ix-1,1.41);d[iz*nx+ix]=v;}}
 O.d=d;return O;}
function a3near(O,x,z){const ix=Math.round((x+O.XR)/O.G),iz=((Math.round(z/O.G)%O.nz)+O.nz)%O.nz;if(ix<0||ix>=O.nx)return 999;return O.d[iz*O.nx+ix]*O.G;}
const A3XC={street:3.9,yard:0,field:0,rails:0,grave:0,forest:0,dock:0,bus:.45,photo:0};
function a3route(P){
 const A=P.atmo,S=A.S,m=A.mesh;if(A.route)return A.route;
 if(S.name==='dock'){A.route={flat:true,x:0};return A.route;}
 const O=a3dist(a3occ(m,S.name,S)),dz=.2,N=Math.round(ZP/dz),span=10,dx=.1,nc=Math.round(2*span/dx)+1;
 const xc=S.name==='street'?A3XC.street*((hash(S.seed+'@side')&1)?-1:1):0;
 const attempt=(clr)=>{
  const cost=(r,c)=>{const x=xc-span+c*dx,d=a3near(O,x,r*dz);if(d<clr)return 1e7;return (d<clr+.7?(clr+.7-d)*4:0)+.45*(x-xc)*(x-xc);};
  const cs=[];for(let r=0;r<N;r++){const row=new Float32Array(nc);for(let c=0;c<nc;c++)row[c]=cost(r,c);cs.push(row);}
  const solve=(s0)=>{let dp=new Float32Array(nc).fill(1e9);dp[s0]=cs[0][s0];const bk=[];
   for(let r=1;r<=N;r++){const nd=new Float32Array(nc).fill(1e9),b=new Int16Array(nc),row=cs[r%N];
    for(let c=0;c<nc;c++)for(let q=-3;q<=3;q++){const pc=c+q;if(pc<0||pc>=nc)continue;const v=dp[pc]+row[c]+1.5*q*q;if(v<nd[c]){nd[c]=v;b[c]=pc;}}
    dp=nd;bk.push(b);}
   if(dp[s0]>=1e7)return null;let c=s0;const path=new Int16Array(N+1);path[N]=c;for(let r=N;r>=1;r--){c=bk[r-1][c];path[r-1]=c;}return {cost:dp[s0],path};};
  const open3=()=>{ // разомкнутый DP на 3 периода из любых свободных клеток: состояния на границах периодов — кандидаты на замыкание
   let dp=Float32Array.from(cs[0]);const bk=[];
   for(let r=1;r<3*N;r++){const nd=new Float32Array(nc).fill(1e9),b=new Int16Array(nc),row=cs[r%N];
    for(let c=0;c<nc;c++)for(let q=-3;q<=3;q++){const pc=c+q;if(pc<0||pc>=nc)continue;const v=dp[pc]+row[c]+1.5*q*q;if(v<nd[c]){nd[c]=v;b[c]=pc;}}
    dp=nd;bk.push(b);}
   let c=0;for(let k=1;k<nc;k++)if(dp[k]<dp[c])c=k;if(dp[c]>=1e7)return [];const st=new Int16Array(3*N);st[3*N-1]=c;for(let r=3*N-1;r>=1;r--){c=bk[r-1][c];st[r-1]=c;}return [st[N],st[2*N]];};
  const extra=open3();
  let best=null;const cand=[...Array(nc).keys()].filter(c=>cs[0][c]<1e6).sort((a,b)=>Math.abs(a-nc/2)-Math.abs(b-nc/2)).filter((c,i)=>i%4===0).slice(0,14);for(const e of extra)if(!cand.includes(e))cand.unshift(e);
  for(const s0 of cand){const r=solve(s0);if(r&&(!best||r.cost<best.cost-1e-6))best=r;}
  if(!best){(A._dbg||(A._dbg=[])).push(clr+':dp');return null;}
  const raw=new Float32Array(N);for(let r=0;r<N;r++)raw[r]=xc-span+best.path[r]*dx;
  for(const K of[40,25,12,0]){const xr=new Float32Array(N);
   for(let r=0;r<N;r++){let q=0;for(let k=-K;k<=K;k++)q+=raw[(r+k+N*4)%N];xr[r]=q/(2*K+1);}
   let ok=true;for(let r=0;r<N&&ok;r++)if(a3near(O,xr[r],r*dz)<.4)ok=false;if(ok)return xr;}
  (A._dbg||(A._dbg=[])).push(clr+':sm');return null;};
 let xr=null,clrU=0;for(const clr of[.9,.7,.55,.45]){xr=attempt(clr);if(xr){clrU=clr;break;}}
 if(!xr){xr=new Float32Array(N).fill(xc);}
 A.route={flat:false,xr,N,dz,O,ok:!!clrU,clr:clrU,dbg:A._dbg};return A.route;}
function a3routeX(R,z){if(R.flat)return R.x;const f=((z/R.dz)%R.N+R.N)%R.N,i=Math.floor(f),u=f-i,a=R.xr[i],b=R.xr[(i+1)%R.N];return a+(b-a)*u*u*(3-2*u);}
function a3hookSlow(P,t){const h=P.hookT;return h>0?sstep(h-.2,h+.6,t)*(1-sstep(h+1.1,h+2.6,t)):0;}
function a3sTab(P){ // пройденный путь s(t): скорость ходьбы 1,3–1,8 м/с, чуть быстрее на громком, мягко замедляется на хуке
 const A=P.atmo;if(A._s)return A._s;const n=Math.ceil(P.L*60)+2,a=new Float32Array(n);
 for(let i=1;i<n;i++){const t=i/60,v=A.walk.v0*(1+.12*(loudAt(P,t)-.5))*(1-.5*a3hookSlow(P,t));a[i]=a[i-1]+v/60;}A._s=a;return a;}
function a3sAt(P,t){const a=a3sTab(P),f=clamp(t,0,P.L)*60,i=Math.min(a.length-2,Math.floor(f)),u=f-i;return a[i]*(1-u)+a[i+1]*u;}
function a3cam(P,sh,t,W,H,fx,fy){const A=P.atmo,S=A.S,wk=A.walk;if(A.camO)return A.camO;if(A.fpsCfg)return a3camFps(P,sh,t,fx,fy);const h=LOCH[S.name],R=P._R||{kS:0,sS:0,loud:.5},slow=a3hookSlow(P,t);
 const route=a3route(P),z=wk.zs+sh.zoff+a3sAt(P,t),x0=a3routeX(route,z),x1=a3routeX(route,z+1.5),dxdz=(x1-x0)/1.5;
 const ph=wk.stepHz*t,bobA=.036*(1+.3*R.loud),bob=Math.abs(Math.sin(Math.PI*ph))*bobA-bobA*.6;
 const sway=Math.sin(Math.PI*ph)*.014*(1-.5*slow);
 const yaw=Math.atan(dxdz*.8)+(.2*Math.sin(t*6.283/wk.lper+wk.yph)+.07*Math.sin(t*6.283/(wk.lper*.43)+wk.yph2))*(1-.7*slow);
 const pitch=Math.atan((2*.6-1)/fy)+.012*Math.sin(t*.5+wk.yph)-.006*Math.abs(Math.sin(Math.PI*ph))*0;
 const at=[x0+sway,h+bob,z];
 const cp=Math.cos(pitch),dir=[Math.sin(yaw)*cp,Math.sin(pitch),Math.cos(yaw)*cp];
 const hl=Math.hypot(dir[0],dir[2])||1,r=[dir[2]/hl,0,-dir[0]/hl],d=dir,u2=[d[1]*r[2]-d[2]*r[1],d[2]*r[0]-d[0]*r[2],d[0]*r[1]-d[1]*r[0]];
 return {at,dir,right:r,up:u2};}

/* ---------- v54: «игрок от первого лица» — контроллер шагов на сетке бита, взгляд-«мышь», вьюмодель с фонариком/телефоном ---------- */
function mj(u){u=clamp(u,0,1);return u*u*u*(10+u*(-15+6*u));}
function a3fpsSim(P){ // шаги на 1/16 сетки бита: узлы-шаги, узлы пути (кубик Эрмита), стопы, хук — частый шаг
 const A=P.atmo,C=A.fpsCfg;if(A.fps)return A.fps;const L=P.L,r=rng(hash(C.seed+'@fps')),beat=60/(P.bpm||120),g=beat/4,hookT=P.hookT>0?P.hookT:0,ph0=((hookT%beat)+beat)%beat;
 const v0=clamp(A.walk.v0,1.25,1.6),st0=.7+.1*r(),ft=v0/st0;let bj=0,be=9;
 for(let j=-2;j<=2;j++){const e=Math.abs(Math.log((1/(beat*Math.pow(2,j)))/ft));if(e<be){be=e;bj=j;}}
 const I0=beat*Math.pow(2,bj),f0=1/I0,stride0=clamp(v0/f0,.7,.8);let Ih=I0*.5,strideH;if(Ih>=.34)strideH=Math.min(.8,2.2*Ih);else{Ih=I0;strideH=Math.min(.92,stride0*1.22);}
 const hz0=hookT-.1,hz1=hookT+3.6,stops=[];
 {const n=L<=20?1+(r()<.5?1:0):Math.max(2,Math.round(L/15*(1+r()*.6)));
  for(let k=0,tries=0;stops.length<n&&tries<60;tries++){const a=1.7+r()*(L-4.2),d=.55+r()*.75;
   if(a+d>L-2.4||(a+d>hz0-1.8&&a<hz1+.8))continue;if(stops.some(q=>a<q.b+3.6&&a+d>q.a-3.6))continue;stops.push({a,b:a+d});}
  stops.sort((x,y)=>x.a-y.a);}
 const cAt=t=>{let c=.55+.45*sstep(0,1.2,t);for(const q of stops){const v=t<q.a?sstep(0,1,(q.a-t)/1.6):t>q.b?sstep(0,1,(t-q.b)/1.6):0;if(v<c)c=v;}return c;};
 const fH=1/Ih,hw=t=>sstep(hz0,hz0+.9,t)*(1-sstep(hz1,hz1+.9,t)),vt=t=>(stride0+(strideH-stride0)*hw(t))*(f0+(fH-f0)*hw(t))*cAt(t); // целевая скорость — гладкая: шаг = интеграл скорости
 const uu=Math.min(I0,beat),nodes=[];let t=ph0+Math.ceil((.12-ph0)/uu)*uu,s=0,stood=false;
 while(t<L+2.6){const c=cAt(t),inH=t>=hz0&&t<hz1;if(c<.2){stood=true;t+=uu;continue;}
  const I=inH?Ih:I0,Ii=I*(c<.4?2:1);let d=0;for(let k=0;k<16;k++)d+=vt(t+(k+.5)/16*Ii)*Ii/16;
  if(stood&&nodes.length)nodes[nodes.length-1].bridge=true;stood=false;
  nodes.push({t,s,d,I:Ii,bridge:false,hook:inH});s+=d;t+=Ii;}
 const kn=[];for(let i=0;i<nodes.length;i++){const n=nodes[i];kn.push({t:n.t,s:n.s});
  if(n.bridge&&i+1<nodes.length)kn.push({t:n.t+n.I,s:n.s+n.d});}
 {const q=nodes[nodes.length-1];kn.push({t:q.t+q.I,s:q.s+q.d});}
 // скорость = кусочно-постоянные наклоны узлов, сглаженные тремя проходами окна 0,3 с (ограничивает ускорение), путь — интеграл
 const hz=120,t0=-.6,n=Math.ceil((L+3.2-t0)*hz),raw=new Float32Array(n);let q=0;
 for(let i=0;i<n;i++){const tt=t0+i/hz;while(q+2<kn.length&&kn[q+1].t<=tt)q++;raw[i]=kn.length>1?(kn[q+1].s-kn[q].s)/Math.max(1e-4,kn[q+1].t-kn[q].t):0;}
 let vv=raw;const W=Math.round(.3*hz);for(let pass=0;pass<3;pass++){const o=new Float32Array(n);let acc=0;const get=i=>vv[Math.min(n-1,Math.max(0,i))];for(let i=-W;i<=W;i++)acc+=get(i);for(let i=0;i<n;i++){o[i]=acc/(2*W+1);acc+=get(i+W+1)-get(i-W);}vv=o;}
 const sp=new Float32Array(n);for(let i=1;i<n;i++)sp[i]=sp[i-1]+.5*(vv[i]+vv[i-1])/hz;
 A.fps={nodes,kn,sp,vv,t0,hz,stops,I0,Ih,stride0,strideH,vnom:f0*stride0,ph0,g,beat,eye:C.eye};return A.fps;}
function a3fpsS(F,t){const f=clamp((t-F.t0)*F.hz,0,F.sp.length-1.001),i=Math.floor(f),u=f-i;return [F.sp[i]*(1-u)+F.sp[i+1]*u,F.vv[i]*(1-u)+F.vv[i+1]*u];}
function a3fpsPhi(F,t){const N=F.nodes;if(t<=N[0].t)return (t-N[0].t)/N[0].I;if(t>=N[N.length-1].t)return N.length-1+(t-N[N.length-1].t)/N[N.length-1].I;
 let lo=0,hi=N.length-1;while(hi-lo>1){const m=(lo+hi)>>1;if(N[m].t<=t)lo=m;else hi=m;}
 const a=N[lo],b=N[hi],u=(t-a.t)/(b.t-a.t);if(!a.bridge)return lo+u;const Ires=Math.min(.6,(b.t-a.t)*.4),w=sstep(0,1,(t-(b.t-Ires))/Ires);return lo+w;}
function a3fpsTau(F,t){const N=F.nodes;let lo=0,hi=N.length-1;if(t<N[0].t)return 9;while(hi-lo>1){const m=(lo+hi)>>1;if(N[m].t<=t)lo=m;else hi=m;}return t-(t>=N[hi].t?N[hi].t:N[lo].t);}
function a3fpsHdg(P,t,zb){ // курс по маршруту, сглаженный по времени (3 прохода окна 0,5 с) — без ряби от сетки маршрута
 const A=P.atmo,F=a3fpsSim(P),route=a3route(P);A.fpsH=A.fpsH||{};const key=zb.toFixed(2);let T=A.fpsH[key];
 if(!T){const hz=60,n=Math.ceil((P.L+3.2-F.t0)*hz);let a=new Float32Array(n);
  for(let i=0;i<n;i++){const z=zb+a3fpsS(F,F.t0+i/hz)[0],xa=a3routeX(route,z+3),xb=a3routeX(route,z-1.5);a[i]=Math.atan((xa-xb)/4.5*.8);}
  const W=Math.round(.5*hz);for(let pass=0;pass<3;pass++){const o=new Float32Array(n);let acc=0;const get=i=>a[Math.min(n-1,Math.max(0,i))];for(let i=-W;i<=W;i++)acc+=get(i);for(let i=0;i<n;i++){o[i]=acc/(2*W+1);acc+=get(i+W+1)-get(i-W);}a=o;}
  T=A.fpsH[key]={a,hz};}
 const f=clamp((t-F.t0)*T.hz,0,T.a.length-1.001),i=Math.floor(f),u=f-i;return T.a[i]*(1-u)+T.a[i+1]*u;}
function a3fpsHead(P,t,zb){ // тело: позиция/скорость/боб (без взгляда); zb — z-смещение шота
 const A=P.atmo,F=a3fpsSim(P),route=a3route(P),ss=a3fpsS(F,t),z=zb+ss[0],v=ss[1],phi=a3fpsPhi(F,t),vr=clamp(v/F.vnom,0,1.45),tau=a3fpsTau(F,t);
 const bobA=.024*(.25+.75*vr),dip=.0062*3*(Math.exp(-tau/.07)-Math.exp(-tau/.03))*(.3+.7*Math.min(1,vr));
 const bob=bobA*(Math.abs(Math.sin(Math.PI*phi))-.55)-dip+.0015*Math.sin(6.283*t/3.6),sway=.015*Math.sin(Math.PI*phi)*(.3+.7*Math.min(1,vr));
 const x0=a3routeX(route,z);
 return {z,x:x0,v,vr,phi,bob,sway,dip,head:a3fpsHdg(P,t,zb),y:F.eye+bob,tau};}
function gzW(e,t){const u=t-e.t0;if(u<0)return 0;if(u<e.din)return 1.07*mj(u/e.din);if(u<e.din+.14)return 1.07-.07*mj((u-e.din)/.14);
 if(u<e.din+.14+e.hold)return 1;const v=u-e.din-.14-e.hold;return v<e.dout?1-mj(v/e.dout):0;}
function a3fpsPOI(P,e,zb,t){ // угол (рыскание/тангаж относительно курса) на цель события в момент t
 const F=a3fpsSim(P),h=a3fpsHead(P,t,zb);
 if(e.kind==='down')return [e.yw*.4,-.30];
 if(e.kind==='far')return [e.yw,.035];
 const dx=e.p[0]-h.x,dz=e.pz-h.z,dh=Math.max(1,Math.hypot(dx,dz));return [clamp(Math.atan2(dx,Math.max(1.5,dz))-h.head,-.78,.78),clamp(Math.atan2(e.p[1]-F.eye,dh),-.34,.46)];}
function a3fpsGaze(P,zb){ // события «мыши»: саккада (150–300 мс) → удержание 0,6–2 с → возврат по ходу
 const A=P.atmo,C=A.fpsCfg,key='g'+zb.toFixed(2);A.fpsG=A.fpsG||{};if(A.fpsG[key])return A.fpsG[key];
 const r=rng(hash(C.seed+'@gaze'+key)),F=a3fpsSim(P),m=A.mesh,L=P.L,pts=[];
 for(const l of m.lights||[])pts.push({p:l.p,w:1,lamp:1});for(const o of m.sel||[])pts.push({p:o.c,w:1.5,lamp:0});
 const step=Math.max(1,Math.ceil(pts.length/500)),ev=[];let t=1.1+r()*1.2;
 const stand=tt=>F.stops.some(q=>tt>q.a-.3&&tt<q.b+.3);
 while(t<L-1.4){
  if(t>P.hookT-.25&&t<P.hookT+.7){t=P.hookT+.7;continue;}
  const h=a3fpsHead(P,t,zb),roll=r(),cand=[];
  if(roll>=.2){const i0=Math.floor((h.z-2)/ZP);for(let k=Math.floor(r()*step),q=0;k<pts.length;k+=step,q++){const o=pts[k];for(let i=i0;i<=i0+1;i++){const pz=o.p[2]+(m.per?i*ZP:0),dz=pz-h.z,dx=o.p[0]-h.x;if(dz<4||dz>22)continue;const b=Math.atan2(dx,dz)-h.head;if(Math.abs(b)<.14||Math.abs(b)>.74)continue;cand.push({p:o.p,pz,w:o.w*(.6+r()*.8)*(o.lamp&&o.p[1]>2.4?1.3:1)});}}}
  let e;
  if(cand.length&&roll>=.2){cand.sort((a,b)=>b.w-a.w);const c=cand[Math.floor(r()*Math.min(5,cand.length))];e={kind:c.p[1]>2.6?'up':'poi',p:c.p,pz:c.pz};}
  else e={kind:roll<.1?'down':'far',yw:(r()<.5?-1:1)*(.22+r()*.3)};
  e.t0=t;const tg=a3fpsPOI(P,e,zb,t+.3),A0=Math.max(Math.abs(tg[0]),Math.abs(tg[1]));
  if(A0<.07){t+=.4;continue;}
  e.din=clamp(.15+.21*A0,.15,.30);e.hold=.6+r()*1.4;e.dout=.34+r()*.18;
  if(t+e.din+.14+e.hold+e.dout>L-.3)break;
  ev.push(e);t+=e.din+.14+e.hold+e.dout+(stand(t)?.4+r()*.7:.8+r()*1.6);}
 return A.fpsG[key]=ev;}
function a3camFps(P,sh,t,fx,fy){const A=P.atmo;return a3fpsPoseAt(P,t,A.walk.zs+sh.zoff);}
function a3fpsPoseAt(P,t,zb){
 const A=P.atmo,C=A.fpsCfg,h=a3fpsHead(P,t,zb),G=a3fpsGaze(P,zb);let gy=0,gp=0,gw=0;
 for(const e of G){if(t<e.t0)break;if(t>e.t0+e.din+.14+e.hold+e.dout+.01)continue;const w=gzW(e,t),a=a3fpsPOI(P,e,zb,t);gy+=w*a[0];gp+=w*a[1];gw=Math.max(gw,w);}
 const yaw=h.head+gy,pitch=.02+gp-.0045*Math.abs(Math.sin(Math.PI*h.phi))*Math.min(1,h.vr),roll=.0085*Math.sin(Math.PI*h.phi)*(.3+.7*Math.min(1,h.vr))+.011*gy;
 const cp=Math.cos(pitch),dir=[Math.sin(yaw)*cp,Math.sin(pitch),Math.cos(yaw)*cp],hl=Math.hypot(dir[0],dir[2])||1,r0=[dir[2]/hl,0,-dir[0]/hl],d=dir,u0=[d[1]*r0[2]-d[2]*r0[1],d[2]*r0[0]-d[0]*r0[2],d[0]*r0[1]-d[1]*r0[0]];
 const cr=Math.cos(roll),sr=Math.sin(roll),r=[r0[0]*cr+u0[0]*sr,r0[1]*cr+u0[1]*sr,r0[2]*cr+u0[2]*sr],u2=[u0[0]*cr-r0[0]*sr,u0[1]*cr-r0[1]*sr,u0[2]*cr-r0[2]*sr];
 return {at:[h.x+h.sway,h.y,h.z],dir,right:r,up:u2,st:{h,yaw,pitch,roll,gy,gp,gw}};}
/* вьюмодель: низкополигональная рука с фонариком/телефоном, отдельный проход с near-plane .03 */
function vmBuild(kind,seed){
 const V=[],sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],cr=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],nz=a=>{const l=Math.hypot(a[0],a[1],a[2])||1;return [a[0]/l,a[1]/l,a[2]/l];};
 const tri=(a,b,c,n,col,em)=>{for(const p of[a,b,c])V.push(p[0],p[1],p[2],n[0],n[1],n[2],col[0],col[1],col[2],em);};
 function limb(a,b,rA,rB,n,col,em,sq){const ax=nz(sub(b,a)),up=Math.abs(ax[1])<.9?[0,1,0]:[1,0,0],e1=nz(cr(ax,up)),e2=cr(ax,e1);
  const ring=(c,rr)=>Array.from({length:n},(_,i)=>{const th=(i/n+(n===4?.125:0))*6.2832,cs=Math.cos(th)*rr*(sq||1),sn=Math.sin(th)*rr;return [c[0]+e1[0]*cs+e2[0]*sn,c[1]+e1[1]*cs+e2[1]*sn,c[2]+e1[2]*cs+e2[2]*sn];});
  const A_=ring(a,rA),B_=ring(b,rB),mid=[(a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2];
  for(let i=0;i<n;i++){const j=(i+1)%n;let nn=nz(cr(sub(A_[j],A_[i]),sub(B_[i],A_[i])));const cc=[(A_[i][0]+A_[j][0]+B_[i][0]+B_[j][0])/4-mid[0],(A_[i][1]+A_[j][1]+B_[i][1]+B_[j][1])/4-mid[1],(A_[i][2]+A_[j][2]+B_[i][2]+B_[j][2])/4-mid[2]];
   if(nn[0]*cc[0]+nn[1]*cc[1]+nn[2]*cc[2]<0)nn=[-nn[0],-nn[1],-nn[2]];tri(A_[i],A_[j],B_[j],nn,col,em);tri(A_[i],B_[j],B_[i],nn,col,em);}
  for(let i=1;i+1<n;i++){tri(A_[0],A_[i],A_[i+1],[-ax[0],-ax[1],-ax[2]],col,em);tri(B_[0],B_[i],B_[i+1],ax,col,em);}}
 const skins=[[.62,.44,.34],[.45,.31,.23],[.74,.56,.45],[.34,.23,.18],[.55,.38,.30]],skin=skins[seed%skins.length],sleeve=[.16,.17,.2],metal=[.2,.2,.23],ring=[.42,.4,.34];
 if(kind==='phone'){
  limb([.42,-.52,.0],[.27,-.28,.30],.056,.043,8,sleeve,0);limb([.27,-.28,.30],[.235,-.215,.38],.04,.036,6,skin,0);
  // телефон: плита (4 стороны, сплюснутая), экран — излучающая лицевая поверхность
  const c=[.185,-.135,.43];limb([c[0]+.012,c[1]-.075,c[2]+.012],[c[0]-.012,c[1]+.075,c[2]-.012],.034,.034,4,[.1,.1,.12],0,.2);
  limb([c[0]+.011,c[1]-.07,c[2]-.0072],[c[0]-.011,c[1]+.07,c[2]-.0072],.031,.031,4,[.5,.66,.9],1.15,.12);
  limb([.255,-.2,.4],[.215,-.17,.44],.016,.014,5,skin,0);for(let k=0;k<3;k++)limb([.23-.004*k,-.19+.04*k,.45],[.19,-.17+.03*k,.47],.011,.01,5,skin,0);
 }else{
  limb([.42,-.52,.0],[.27,-.26,.31],.056,.044,8,sleeve,0);limb([.27,-.26,.31],[.232,-.2,.4],.04,.037,6,skin,0);
  // фонарик вдоль z: тело, кольцо, голова с линзой
  const a=[.215,-.182,.33],b=[.17,-.15,.52],hd=[.163,-.146,.56],ln=[.1615,-.1448,.585];
  limb(a,b,.021,.021,10,metal,0);limb([.205,-.176,.40],[.2,-.172,.415],.0235,.0235,10,ring,0);limb(b,hd,.022,.032,10,metal,0);limb(hd,ln,.033,.033,10,ring,0);limb([ln[0],ln[1],ln[2]-.0004],[ln[0],ln[1]+.00005,ln[2]+.0012],.027,.027,10,[1,.93,.74],2.1);
  // кулак: ладонь + 4 пальца поперёк корпуса + большой палец сверху
  limb([.235,-.2,.37],[.222,-.17,.45],.034,.032,6,skin,0);for(let k=0;k<4;k++){const z=.375+.026*k;limb([.232-.002*k,-.21+.003*k,z],[.17-.001*k,-.185,z+.004],.0125,.0115,5,skin,0);}
  limb([.245,-.165,.375],[.19,-.158,.435],.0125,.011,5,skin,0);
 }
 return new Float32Array(V);}
function a3vmInit(fc,gl){if(fc.vm)return fc.vm;
 const vs=`attribute vec3 p,n,col;attribute float em;uniform vec2 projection;uniform mat3 rot;uniform vec3 pivot,off;varying vec3 vn,vc;varying float ve;
 void main(){vec3 q=rot*(p-pivot)+pivot+off;vn=rot*n;vc=col;ve=em;float nr=.03,fr=3.;gl_Position=vec4(q.x*projection.x,q.y*projection.y,(q.z*(fr+nr)-2.*fr*nr)/(fr-nr),q.z);}`;
 const fs=`precision mediump float;varying vec3 vn,vc;varying float ve;uniform vec3 amb,keyc,lampc;
 void main(){vec3 n=normalize(vn);float df=max(dot(n,normalize(vec3(-.35,.7,-.6))),0.);float rim=pow(1.-abs(n.z),2.);
  vec3 c=vc*(amb+keyc*df+lampc*rim*.6);if(ve>.01)c=vc*ve;gl_FragColor=vec4(c,1.);}`;
 const sh=(ty,src)=>{const o=gl.createShader(ty);gl.shaderSource(o,src);gl.compileShader(o);if(!gl.getShaderParameter(o,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(o));return o;};
 const pr=gl.createProgram();gl.attachShader(pr,sh(gl.VERTEX_SHADER,vs));gl.attachShader(pr,sh(gl.FRAGMENT_SHADER,fs));gl.linkProgram(pr);if(!gl.getProgramParameter(pr,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(pr));
 return fc.vm={pr,bufs:{}};}
function a3vmDraw(P,gl,fc,t,fx,fy,C,R,cam,shot){
 const A=P.atmo,CF=A.fpsCfg;if(!CF||CF.hand==='none')return;let vm;try{vm=a3vmInit(fc,gl);}catch(e){return;}
 const kind=CF.hand==='phone'?'phone':'torch',key=kind+CF.seed;if(!vm.bufs[key]){const d=vmBuild(kind,hash(CF.seed+'@skin')),b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,d,gl.STATIC_DRAW);vm.bufs[key]={b,n:d.length/10};}
 const o=vm.bufs[key],pr=vm.pr,zb=A.walk.zs+shot.zoff,hd=a3fpsHead(P,Math.max(0,t-.09),zb),st=cam.st;
 // вьюмодель: качается с задержкой 90 мс; при повороте головы отстаёт; на шаге — просадка
 const yawRate=(a3fpsPoseAt(P,Math.min(P.L,t+.02),zb).st.yaw-a3fpsPoseAt(P,Math.max(0,t-.02),zb).st.yaw)/.04;
 const lag=clamp(-yawRate*.035,-.07,.07),ox=.0+hd.sway*2.2+lag,oy=hd.bob*1.9-.004*Math.abs(yawRate),oz=-.012*Math.abs(Math.sin(Math.PI*hd.phi))*Math.min(1,hd.vr)-.01*Math.abs(yawRate)*0;
 const rz=hd.sway*1.4-lag*.5,rx=-hd.bob*1.2,ry=lag*.9;
 const cz=Math.cos(rz),sz=Math.sin(rz),cx=Math.cos(rx),sx=Math.sin(rx),cy=Math.cos(ry),sy=Math.sin(ry);
 // R = Rz*Rx*Ry (столбцами)
 const Rz=[cz,sz,0,-sz,cz,0,0,0,1],Rx=[1,0,0,0,cx,sx,0,-sx,cx],Ry=[cy,0,-sy,0,1,0,sy,0,cy];
 const mul=(a,b)=>{const c=new Array(9).fill(0);for(let i=0;i<3;i++)for(let j=0;j<3;j++)for(let k=0;k<3;k++)c[j*3+i]+=a[k*3+i]*b[j*3+k];return c;};
 const rot=mul(Rz,mul(Rx,Ry));
 gl.useProgram(pr);gl.clear(gl.DEPTH_BUFFER_BIT);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.depthMask(true);gl.disable(gl.BLEND);gl.disable(gl.CULL_FACE);
 const u=(n)=>gl.getUniformLocation(pr,n),amb=C.fill.map(v=>Math.max(.2,v*.62)),sc=C.sunCol;
 gl.uniform2f(u('projection'),fx,fy);gl.uniformMatrix3fv(u('rot'),false,rot);gl.uniform3f(u('pivot'),.3,-.4,.1);gl.uniform3f(u('off'),ox+(kind==='phone'?-.045:-.075),oy+(kind==='phone'?.095:.085),oz);
 gl.uniform3f(u('amb'),amb[0],amb[1],amb[2]);gl.uniform3f(u('keyc'),.28+.25*sc[0],.28+.25*sc[1],.28+.25*sc[2]);const fl=A.fpsTorch||[.5,.45,.35];gl.uniform3f(u('lampc'),fl[0]*.9,fl[1]*.9,fl[2]*.9);
 gl.bindBuffer(gl.ARRAY_BUFFER,o.b);const loc=[['p',3,0],['n',3,12],['col',3,24],['em',1,36]].map(([nm,sz_,of])=>{const i=gl.getAttribLocation(pr,nm);gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,sz_,gl.FLOAT,false,40,of);return i;});
 gl.drawArrays(gl.TRIANGLES,0,o.n);loc.forEach(i=>gl.disableVertexAttribArray(i));gl.useProgram(null);}
const A3=document.createElement('canvas');
function a3glInit(){if(fwCache===null){try{fwCache=setupFront()||false;}catch(e){console.error('World renderer:',e.message);fwCache=false;}}return fwCache;}
/* ---------- фильтр «Блендер»: каркас/x-ray/чистый каркас; в «Авто» — моментом на хуке и fx на 1–4 удара ---------- */
function blendPlan(o,hookT,L,fxList,bpm,baseSeed){
 const r=rng(hash(baseSeed+'@blend')),beat=60/(bpm||120),st=o.style||'auto';
 const x=r(),mode=x<.45?1:x<.75?2:3;
 if(st==='blend')return {perm:true,mode,ev:[]};
 if(st!=='auto')return {perm:false,mode:0,ev:[]};
 const ev=[];
 if(r()<.85&&hookT>.6&&hookT<L-1.5)ev.push({a:hookT-.12,b:hookT-.12+1.1+r()*.8,mode});
 let n=0;for(const f of fxList||[]){if(n>=2)break;if(!(f.type==='tape'||f.type==='tapestop'||FXG.has(f.type)))continue;if(f.t<1||f.t>L-2||ev.some(e=>f.t>e.a-2.2&&f.t<e.b+1.2))continue;if(r()<.6){ev.push({a:f.t,b:f.t+beat*(1+Math.floor(r()*4)),mode:1+Math.floor(r()*3)});n++;}}
 ev.sort((a,b)=>a.a-b.a);return {perm:false,mode,ev};}
function blendAt(P,t){const B=P.blend||(P.atmo&&P.atmo.blend);if(!B)return {mode:0,amt:0};if(B.perm)return {mode:B.mode,amt:1};let amt=0,mode=0;for(const e of B.ev){const u=clamp((t-e.a)/.3,0,1),dn=clamp((e.b-t)/.36,0,1),v=Math.min(u*u*(3-2*u),dn*dn*(3-2*dn));if(v>amt){amt=v;mode=e.mode;}}return {mode,amt};}
function atmoScene(P,sh,t,g,W,H,Sy){
 const A=P.atmo,S=A.S,C=A.cfg||(A.cfg=a3cfg(S)),fc=a3glInit();
 if(!fc){const q=g.createLinearGradient(0,0,0,H);q.addColorStop(0,rgbs(S.tod.top));q.addColorStop(.65,rgbs(S.tod.hor));q.addColorStop(1,rgbs(S.tod.ground));g.fillStyle=q;g.fillRect(0,0,W,H);return;}
 const {screen,gl,ps,pm,skyBuf}=fc;if(screen.width!==W||screen.height!==H){screen.width=W;screen.height=H;}gl.viewport(0,0,W,H);
 if(!A.mesh){A.mesh=a3build(S);A.bufs={};A.bb={};for(const k of['main','mainA','int','intA','train','trainA','ax']){const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,A.mesh[k],gl.STATIC_DRAW);A.bufs[k]=b;const b2=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b2);gl.bufferData(gl.ARRAY_BUFFER,A.mesh['b'+k],gl.STATIC_DRAW);A.bb[k]=b2;}A.gl=gl;}
 const R=P._R=a3react(P,t),lk=A.ch?A.ch.lk:.3,cam0=A.camO||null,fx=cam0&&cam0.fx||A.fov,fy=cam0&&cam0.fy||fx*W/H,cam=a3cam(P,sh,t,W,H,fx,fy),{at,dir,right,up}=cam;
 const lp=1+(.35+.5*lk)*R.k+.4*lk*R.s+.12*R.hk+.05*R.b,fogk=S.name==='photo'?1:(.82+.3*R.loud)*(1-.08*R.k);
 const vec=(prog,id,v)=>{const a=gl.getUniformLocation(prog,id);if(a!==null)gl.uniform3fv(a,v)},num=(prog,id,v)=>{const a=gl.getUniformLocation(prog,id);if(a!==null)gl.uniform1f(a,v)};
 const base=prog=>{gl.useProgram(prog);vec(prog,'dir',dir);vec(prog,'right',right);vec(prog,'up',up);vec(prog,'haze',C.haze);num(prog,'env',C.env);num(prog,'tm',t);gl.uniform2f(gl.getUniformLocation(prog,'projection'),fx,fy);vec(prog,'gradeTone',[1,1,1]);num(prog,'gradeLift',0);num(prog,'gradeContrast',1.03);num(prog,'gradeSat',1);};
 const attr=(prog,id,n,step,off)=>{const i=gl.getAttribLocation(prog,id);gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,gl.FLOAT,false,step,off);return i;};
 gl.disable(gl.DEPTH_TEST);gl.disable(gl.BLEND);gl.depthMask(true);gl.clearColor(C.haze[0],C.haze[1],C.haze[2],1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 const BL=blendAt(P,t),blOn=!!fc.der&&BL.mode>0&&BL.amt>.001;
 base(ps);num(ps,'bmode',blOn?BL.mode:0);num(ps,'bamt',blOn?BL.amt:0);vec(ps,'sky',C.sky);vec(ps,'lamp',C.sunCol);{const a=gl.getUniformLocation(ps,'sunv');if(a!==null)gl.uniform4f(a,C.sunD[0]+Math.sin(t*.1)*0,C.sunD[1],C.sunD[2],C.sunI);}vec(ps,'suncol',C.sunCol);num(ps,'skyk',1);
 gl.bindBuffer(gl.ARRAY_BUFFER,skyBuf);const a0=attr(ps,'p',2,0,0);gl.drawArrays(gl.TRIANGLES,0,6);gl.disableVertexAttribArray(a0);
 gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);base(pm);vec(pm,'eye',at);vec(pm,'fill',C.fill.map(v=>v*(S.name==='photo'?1+(lp-1)*.06:lp)));{const CF=A.fpsCfg,on=CF&&CF.hand!=='none'&&!CF.nolight;let sp=[0,0,0];if(on){const I=(CF.hand==='phone'?.28:.5)*(1+.38*R.k+.14*R.hk),cc=CF.hand==='phone'?[.66,.78,1]:[1,.88,.64];sp=cc.map(v=>v*I);A.fpsTorch=sp;}vec(pm,'spot',sp);}{const pw=Math.max(0,.3*R.k+.2*R.s+.15*R.hk)*(.8+lk)*(S.name==='photo'?.05:1);vec(pm,'local',pw>.01?[at[0]+dir[0]*3.2+up[0]*.4,at[1]+dir[1]*3.2+up[1]*.4,at[2]+dir[2]*3.2+up[2]*.4]:[0,-999,0]);vec(pm,'localColor',C.sunCol.map(v=>v*pw*.55));}num(pm,'density',C.dens*fogk);num(pm,'finish',0);num(pm,'act',0);vec(pm,'pivot',[0,0,0]);num(pm,'gate',0);num(pm,'pendulum',0);num(pm,'release',0);num(pm,'tex',1);num(pm,'hullm',0);gl.uniform4f(gl.getUniformLocation(pm,'hullc'),0,0,0,0);a3ptex(gl,pm,A,S,1+(lp-1)*.1);
 num(pm,'bmode',blOn?BL.mode:0);num(pm,'bamt',blOn?BL.amt:0);num(pm,'bth',.8);num(pm,'zax',Math.ceil((at[2]+6)/12)*12);
 const zsU=gl.getUniformLocation(pm,'zs'),addk=gl.getUniformLocation(pm,'addk');
 const drawSet=(key,zs,n,first=0)=>{gl.bindBuffer(gl.ARRAY_BUFFER,A.bufs[key]);const at_=[attr(pm,'p',3,40,0),attr(pm,'n',3,40,12),attr(pm,'base',3,40,24),attr(pm,'mat',1,40,36)];gl.bindBuffer(gl.ARRAY_BUFFER,A.bb[key]);at_.push(attr(pm,'bary',3,12,0));if(zsU)gl.uniform1f(zsU,zs);gl.drawArrays(gl.TRIANGLES,first,n);at_.forEach(i=>gl.disableVertexAttribArray(i));};
 const m=A.mesh,i0=m.per?Math.floor((at[2]-4)/ZP):0,tiles=m.per?[i0,i0+1,i0+2]:[0];
 if(addk)gl.uniform1f(addk,0);
 for(const i of tiles)drawSet('main',i*ZP,m.main.length/10);
 if(m.int.length){const zi=at[2];drawSet('int',zi,m.int.length/10);}
 if(blOn){num(pm,'bmode',BL.mode);for(const i of tiles)drawSet('ax',i*ZP,m.ax.length/10);}
 const hookDt=t-P.hookT,trainOn=S.hook==='train'&&hookDt>-.2&&hookDt<3.4&&m.train.length;
 const tz=at[2]+90-(hookDt+.2)*(S.name==='rails'?45:38);
 if(trainOn)drawSet('train',tz,m.train.length/10);
 if(blOn&&BL.amt>.55&&m.sel&&m.sel.length){ // оранжевый контур выбранного объекта (инвертированный корпус)
  const vis=(ix,i)=>{const o=m.sel[ix],qx=o.c[0]-at[0],qy=o.c[1]-at[1],qz=o.c[2]+i*ZP-at[2],dz=qx*dir[0]+qy*dir[1]+qz*dir[2];if(dz<5||dz>34)return false;const lx=(qx*right[0]+qy*right[1]+qz*right[2])/dz*fx,ly=(qx*up[0]+qy*up[1]+qz*up[2])/dz*fy;return Math.abs(lx)<.8&&Math.abs(ly)<.7;};
  if(!sh.selc||sh.selc===-1||!vis(sh.selc[0],sh.selc[1])){const cand=[];m.sel.forEach((o,ix)=>{for(const i of tiles)if(vis(ix,i))cand.push([ix,i]);});const hh=hash(S.seed+'@sel'+sh.a);sh.selc=cand.length?cand[hh%cand.length]:-1;}
  if(sh.selc!==-1){const o=m.sel[sh.selc[0]],zs=sh.selc[1]*ZP;num(pm,'hullm',1);gl.uniform4f(gl.getUniformLocation(pm,'hullc'),o.c[0],o.c[1],o.c[2]+zs,0);drawSet('main',zs,o.b-o.a,o.a);num(pm,'hullm',0);}}
 if(blOn&&BL.mode===2){ // x-ray: второй проход — рёбра сквозь всё (аддитивно, без глубины)
  gl.disable(gl.DEPTH_TEST);gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);num(pm,'bmode',4);if(addk)gl.uniform1f(addk,0);
  for(const i of tiles)drawSet('main',i*ZP,m.main.length/10);
  if(m.int.length)drawSet('int',at[2],m.int.length/10);if(trainOn)drawSet('train',tz,m.train.length/10);
  gl.disable(gl.BLEND);gl.enable(gl.DEPTH_TEST);num(pm,'bmode',2);}
 // аддитивный проход: конусы света, блики, лучи, отражения
 gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);gl.depthMask(false);if(addk)gl.uniform1f(addk,Sy.lampK*(1+.25*Sy.k));
 for(const i of tiles)drawSet('mainA',i*ZP,m.mainA.length/10);
 if(m.intA.length)drawSet('intA',at[2],m.intA.length/10);
 if(trainOn&&m.trainA.length)drawSet('trainA',tz,m.trainA.length/10);
 gl.depthMask(true);gl.disable(gl.BLEND);
 if(A.fpsCfg&&A.fpsCfg.hand!=='none'&&!blOn)a3vmDraw(P,gl,fc,t,fx,fy,C,R,cam,sh);
 g.imageSmoothingEnabled=false;g.drawImage(screen,0,0,W,H);
 // экранные эффекты: блики ламп (проекция), пыль/снег/капли, рама окна поезда
 const pj=p=>{const q=[p[0]-at[0],p[1]-at[1],p[2]-at[2]],dz=q[0]*dir[0]+q[1]*dir[1]+q[2]*dir[2];if(dz<.6)return null;return [(.5+.5*fx*(q[0]*right[0]+q[1]*right[1]+q[2]*right[2])/dz)*W,(.5-.5*fy*(q[0]*up[0]+q[1]*up[1]+q[2]*up[2])/dz)*H,dz];};
 g.globalCompositeOperation='source-over';
 // частиц на экране нет (убраны)
}

/* ---------- характер звука: энергия/тьма/яркость по событиям и профилю → выбор локации, света, монтажа ---------- */
const PROF_E={rage:.95,drill:.85,darkphonk:.8,jump:.9,dnb:.9,glitchcore:.85,hyperpop:.62,plugg:.45,cinematic:.38,lofi:.18,ambient:.04,experimental:.55};
const PROF_D={rage:.75,drill:.9,darkphonk:.95,jump:.45,dnb:.6,glitchcore:.65,hyperpop:.2,plugg:.45,cinematic:.7,lofi:.4,ambient:.35,experimental:.5};
const TODB={night:0,blue:.25,over:.42,dusk:.55,sun:.72,day:.85};
const POOL_AGGR={street:3,yard:2,rails:2,grave:1},POOL_CALM={field:3,dock:3,forest:3};
function soundChar(ev){
 ev=ev||{};const dur=ev.dur||60,cnt=a=>(a||[]).length,pr=(ev.palette&&ev.palette.profile)||'experimental',bpm=ev.bpm||120;
 const hit=(cnt(ev.kick)+cnt(ev.snare))/dur,hat=cnt(ev.hat)/dur,b8=cnt(ev.b808)/dur;
 const secs=sectionsOf(ev),hk=secs.filter(x=>HOOKRE.test(x.name));let hr=1;
 if(hk.length&&secs.length>1){const inH=(t)=>hk.some(x=>t>=x.t0&&t<x.t1),cc=a=>{let h=0,o=0;for(const e of a||[]){if(inH(e[0]))h++;else o++;}return[h,o];};
  const hd=hk.reduce((q,x)=>q+x.t1-x.t0,0)||1,od=Math.max(1,dur-hd);let H=0,O=0;for(const a of[ev.kick,ev.snare,ev.hat]){const [h,o]=cc(a);H+=h;O+=o;}hr=clamp((H/hd)/Math.max(.2,O/od),.5,2.5);}
 const eP=PROF_E[pr]??.55;
 const en=clamp(.5*eP+.22*clamp((bpm-75)/90,0,1)+.14*clamp(hit/3.5,0,1)+.07*clamp(hat/8,0,1)+.07*clamp(b8/2,0,1),0,1);
 const ld=ev.lead||[];let lm=0;for(const e of ld)lm+=e[2];const bright=ld.length?clamp((lm/ld.length-52)/26,0,1):.5;
 const dark=clamp(.7*(PROF_D[pr]??.5)+.3*(1-bright),0,1);
 return {pr,en,dark,bright,hr,bpm,hit,aggr:en>=.62,calm:en<.56,speed:.6+.9*en,lk:.22+.3*en};}
function loudAt(P,t){ // огибающая «громкости» по событиям, 0..1
 if(!P._ld){const n=Math.ceil(P.L*20)+3,a=new Float32Array(n);
  for(const [arr,w,vi] of[[P.kick,1,1],[P.snare,.9,1],[P.hat,.25,1],[P.b808,.8,3]])for(const e of arr||[]){const i0=Math.max(0,Math.floor(e[0]*20));for(let i=i0;i<Math.min(n,i0+32);i++){const dt=i/20-e[0];if(dt>=0)a[i]+=w*(e[vi]??.8)*Math.exp(-dt/.5);}}
  const so=Array.from(a).sort((x,y)=>x-y),p=so[Math.floor(so.length*.95)]||1;
  for(let i=0;i<n;i++)a[i]=clamp(a[i]/Math.max(p,1e-3),0,1);
  const sm=new Float32Array(n);for(let i=0;i<n;i++){let q=0,c=0;for(let j=-4;j<=4;j++){const k=i+j;if(k>=0&&k<n){q+=a[k];c++;}}sm[i]=q/c;}P._ld=sm;
  const cu=new Float32Array(n);for(let i=1;i<n;i++)cu[i]=cu[i-1]+(.45+.9*sm[i])*(P.atmo&&P.atmo.ch?P.atmo.ch.speed/1.05:1)/20;P._cu=cu;}
 const f=clamp(t,0,P.L)*20,i=Math.min(P._ld.length-2,Math.floor(f)),u=f-i;return P._ld[i]*(1-u)+P._ld[i+1]*u;}
function cumAt(P,t){loudAt(P,0);const f=clamp(t,0,P.L)*20,i=Math.min(P._cu.length-2,Math.floor(f)),u=f-i;return P._cu[i]*(1-u)+P._cu[i+1]*u;}
function a3react(P,t){
 const k=clamp(envHits(P.kick,t,.09,.7),0,1.2),s=clamp(envHits(P.snare,t,.07,.6),0,1.2),b=bassGate(P.b808,t),loud=loudAt(P,t);
 const dh=t-P.hookT,hk=dh>=-.05?sstep(-.05,.1,dh)*Math.exp(-Math.max(0,dh)/1.1):0,bump=dh>0?(1-Math.exp(-dh/.35))*Math.exp(-dh/2.6):0;
 return {k,s,b,loud,hk,bump,dh};}
/* ---------- v51: картинка-референс → параметры мира «Атмосфера» (офлайн, без нейросети; работает на копии ~160 px) ---------- */
const REF_N=160;
function rfLab(r,g,b){const f=v=>{v/=255;return v<=.04045?v/12.92:Math.pow((v+.055)/1.055,2.4);},R=f(r),G=f(g),B=f(b);
 const X=(R*.4124+G*.3576+B*.1805)/.95047,Y=R*.2126+G*.7152+B*.0722,Z=(R*.0193+G*.1192+B*.9505)/1.08883,q=t=>t>.008856?Math.cbrt(t):7.787*t+16/116,fx=q(X),fy=q(Y),fz=q(Z);return [116*fy-16,500*(fx-fy),200*(fy-fz)];}
const rfDE=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2]);
const RF_RU={night:'ночь',blue:'сумерки',dusk:'закат',sun:'золотой час',over:'пасмурно',day:'день'};
const RF_LOC={street:'улица',yard:'двор',field:'поле',rails:'рельсы',grave:'кладбище',forest:'лес',dock:'мостки у воды',bus:'салон'};
NC.refFromImage=function(src,o){
 o=o||{};const T0=(typeof performance!=='undefined'?performance.now():Date.now());
 const sw=src.naturalWidth||src.videoWidth||src.width,sh=src.naturalHeight||src.videoHeight||src.height,kk=Math.min(1,REF_N/Math.max(sw,sh));
 const W=Math.max(8,Math.round(sw*kk)),H=Math.max(8,Math.round(sh*kk)),N=W*H;
 const cv=document.createElement('canvas');cv.width=W;cv.height=H;const cg=cv.getContext('2d',{willReadFrequently:true});cg.imageSmoothingQuality='high';cg.drawImage(src,0,0,W,H);
 const px=cg.getImageData(0,0,W,H).data,R=new Float32Array(N),G=new Float32Array(N),B=new Float32Array(N),Y=new Float32Array(N),HU=new Float32Array(N),SA=new Float32Array(N),VA=new Float32Array(N);
 for(let i=0;i<N;i++){const r=px[i*4],g=px[i*4+1],b=px[i*4+2];R[i]=r;G[i]=g;B[i]=b;Y[i]=(.2126*r+.7152*g+.0722*b)/255;
  const mx=Math.max(r,g,b),mn=Math.min(r,g,b),dl=mx-mn;VA[i]=mx/255;SA[i]=mx>0?dl/mx:0;let h=0;if(dl>0){if(mx===r)h=((g-b)/dl+6)%6;else if(mx===g)h=(b-r)/dl+2;else h=(r-g)/dl+4;}HU[i]=h*60;}
 // яркость/контраст/цвет
 const so=Array.from(Y).sort((a,b)=>a-b),pc=p=>so[Math.min(N-1,Math.floor(p*N))],Lm=so.reduce((a,b)=>a+b,0)/N,Lmed=pc(.5),con=pc(.95)-pc(.05);
 let sat=0,mr=0,mg=0,mb=0;for(let i=0;i<N;i++){sat+=SA[i]*VA[i];mr+=R[i];mg+=G[i];mb+=B[i];}sat/=N;mr/=N;mg/=N;mb/=N;
 const warm=clamp((mr-mb)/Math.max(40,mr+mg+mb)*3,-1,1);
 // k-means (k=5) в Lab, k-means++ детерминированно
 const lab=new Float32Array(N*3);for(let i=0;i<N;i++){const l=rfLab(R[i],G[i],B[i]);lab[i*3]=l[0];lab[i*3+1]=l[1];lab[i*3+2]=l[2];}
 const st=Math.max(1,Math.floor(N/3000)),ids=[];for(let i=0;i<N;i+=st)ids.push(i);
 const rr=rng(hash('ref'+W+'x'+H+':'+Math.round(Lm*1000)+':'+Math.round(mr)));
 const cen=[];{let c0=ids[Math.floor(rr()*ids.length)];cen.push([lab[c0*3],lab[c0*3+1],lab[c0*3+2]]);
  const dm=new Float32Array(ids.length).fill(1e9);
  while(cen.length<5){let tot=0;const c=cen[cen.length-1];for(let j=0;j<ids.length;j++){const i=ids[j],dd=rfDE([lab[i*3],lab[i*3+1],lab[i*3+2]],c);dm[j]=Math.min(dm[j],dd*dd);tot+=dm[j];}
   let u=rr()*tot,pick=0;for(let j=0;j<ids.length;j++){u-=dm[j];if(u<=0){pick=j;break;}}const i=ids[pick];cen.push([lab[i*3],lab[i*3+1],lab[i*3+2]]);}}
 const asg=new Uint8Array(ids.length);
 for(let it=0;it<9;it++){const sm=cen.map(()=>[0,0,0,0]);
  for(let j=0;j<ids.length;j++){const i=ids[j];let bi=0,bd=1e9;for(let c=0;c<5;c++){const dd=(lab[i*3]-cen[c][0])**2+(lab[i*3+1]-cen[c][1])**2+(lab[i*3+2]-cen[c][2])**2;if(dd<bd){bd=dd;bi=c;}}asg[j]=bi;const s=sm[bi];s[0]+=lab[i*3];s[1]+=lab[i*3+1];s[2]+=lab[i*3+2];s[3]++;}
  for(let c=0;c<5;c++)if(sm[c][3])cen[c]=[sm[c][0]/sm[c][3],sm[c][1]/sm[c][3],sm[c][2]/sm[c][3]];}
 const pal=cen.map(()=>({n:0,r:0,g:0,b:0}));for(let j=0;j<ids.length;j++){const p=pal[asg[j]],i=ids[j];p.n++;p.r+=R[i];p.g+=G[i];p.b+=B[i];}
 const palette=pal.map((p,c)=>({w:p.n/ids.length,rgb:p.n?[p.r/p.n,p.g/p.n,p.b/p.n].map(Math.round):[0,0,0],lab:cen[c]})).filter(p=>p.w>0).sort((a,b)=>b.w-a.w);
 // градиенты (Собель по яркости)
 const Mg=new Float32Array(N),GX=new Float32Array(N),GY=new Float32Array(N);
 for(let y=1;y<H-1;y++)for(let x=1;x<W-1;x++){const i=y*W+x,a=Y[i-W-1],b=Y[i-W],c=Y[i-W+1],d=Y[i-1],f=Y[i+1],g2=Y[i+W-1],h=Y[i+W],j=Y[i+W+1];
  const gx=(c+2*f+j)-(a+2*d+g2),gy=(g2+2*h+j)-(a+2*b+c);GX[i]=gx/4;GY[i]=gy/4;Mg[i]=Math.hypot(gx,gy)/4;}
 const ms=Array.from(Mg).sort((a,b)=>a-b),scale=Math.max(ms[Math.floor(N*.95)],.05);
 // небо: строки сверху с малой текстурой
 const rowE=new Float32Array(H),rowY=new Float32Array(H),rowC=[];
 for(let y=0;y<H;y++){let e=0,yy=0,r=0,g=0,b=0;for(let x=0;x<W;x++){const i=y*W+x;if(Mg[i]>.07)e++;yy+=Y[i];r+=R[i];g+=G[i];b+=B[i];}rowE[y]=e/W;rowY[y]=yy/W;rowC.push([r/W,g/W,b/W]);}
 let skyE=0,bad=0;for(let y=1;y<H*.85;y++){if(rowE[y]>.2){bad++;if(bad>=2)break;}else{bad=0;skyE=y;}}
 const sky=clamp((skyE-bad)/H,0,.9),skyRows=Math.max(0,Math.round(sky*H));
 // горизонт: конец неба или макс. изменение цвета строки
 let hor=sky>.08?sky:0;{let bd=0,by=Math.round(H*.4);for(let y=Math.round(H*.15);y<H*.85;y++){const a=rowC[Math.max(0,y-3)],b=rowC[Math.min(H-1,y+3)],dd=Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2]);if(dd>bd){bd=dd;by=y;}}if(hor<.08)hor=by/H;}
 const hy=Math.round(hor*H);
 // огни: маленькие яркие пятна на тёмном
 let lights=0,lightArea=0,lr=0,lg=0,lb=0;{const th=.58,mk=new Uint8Array(N);if(Lmed<.32)for(let i=0;i<N;i++)if(Y[i]>=th&&Y[i]>Lmed+.3)mk[i]=1;
  const seen=new Uint8Array(N),stk=[];for(let i0=0;i0<N;i0++){if(!mk[i0]||seen[i0])continue;let area=0,sr=0,sg=0,sb=0;stk.length=0;stk.push(i0);seen[i0]=1;
   while(stk.length){const i=stk.pop();area++;sr+=R[i];sg+=G[i];sb+=B[i];const x=i%W,y=(i/W)|0;for(const j of[x>0?i-1:-1,x<W-1?i+1:-1,y>0?i-W:-1,y<H-1?i+W:-1])if(j>=0&&mk[j]&&!seen[j]){seen[j]=1;stk.push(j);}}
   if(area<=N*.012){lights++;lightArea+=area;lr+=sr;lg+=sg;lb+=sb;}}}
 // v52: тёплые лампы на тёмном (ряды мелких ярких пятен при низкой медиане) = искусственная ночь/вечер, а не день и не «отражение неба»
 const lampNight=lights>=4&&Lmed<.3&&lightArea<=N*.03&&Lm<.4;
 // цветовые классы ниже горизонта и в нижней части
 let nLow=0,gr=0,wat=0,asp=0,dkLow=0;const y0=Math.min(H-4,Math.max(Math.round(H*.3),hy+2));
 const skyc=rowC[Math.max(0,Math.min(H-1,Math.round(H*.04)))],horc=rowC[Math.max(0,Math.min(H-1,hy-3))];
 const skySat=(Math.max(...skyc)-Math.min(...skyc))/Math.max(1,Math.max(...skyc));
 const skyLab=rfLab(skyc[0],skyc[1],skyc[2]),horLab=rfLab(horc[0],horc[1],horc[2]);
 for(let y=y0;y<H;y++)for(let x=0;x<W;x++){const i=y*W+x;nLow++;const h=HU[i],s=SA[i],v=VA[i],smooth=Mg[i]<.045;
  if(h>=62&&h<=170&&s>.16&&v>.07)gr++;
  const blu=h>=175&&h<=275&&s>.2&&v>.17;const refl=!lampNight&&skySat>.25&&v>.25&&(rfDE(lab.subarray(i*3,i*3+3),skyLab)<24||rfDE(lab.subarray(i*3,i*3+3),horLab)<24);
  if(smooth&&(blu||refl)&&!(h>=62&&h<=170&&s>.2))wat++;
  if(s<.22&&v>.07&&v<.7)asp++;
  if(v<.2)dkLow++;}
 gr/=nLow;wat/=nLow;asp/=nLow;dkLow/=nLow;
 // ориентации сильных краёв
 let nS=0,nV=0,nHz=0,nDg=0;const vm=new Uint8Array(N);
 for(let y=1;y<H-1;y++)for(let x=1;x<W-1;x++){const i=y*W+x;if(Mg[i]/scale<.5||Mg[i]<.06)continue;nS++;const ax=Math.abs(GX[i]),ay=Math.abs(GY[i]);if(ax>2*ay){nV++;vm[i]=1;}else if(ay>2*ax)nHz++;else nDg++;}
 const vFrac=nS?nV/nS:0,hFrac=nS?nHz/nS:0;let vcols=0;
 for(let x=1;x<W-1;x++){let run=0,best=0,gap=0;for(let y=Math.round(H*.1);y<H-1;y++){if(vm[y*W+x]||vm[y*W+x-1]&&gap<1&&run>0||vm[y*W+x+1]&&gap<1&&run>0){run++;gap=0;}else{gap++;if(gap>1){best=Math.max(best,run);run=0;}}}best=Math.max(best,run);if(best>=H*.14)vcols++;}
 const vRuns=vcols/W;
 // сходимость диагональных линий к точке схода (нижняя половина)
 let dgL=0,dgR=0,eL=0,eR=0;
 for(let y=Math.round(H*.45);y<H-1;y++)for(let x=1;x<W-1;x++){const i=y*W+x;if(Mg[i]/scale<.6||Mg[i]<.07)continue;const gx=GX[i],gy=GY[i],m=Math.hypot(gx,gy)||1,tx=-gy/m,ty=gx/m,k=tx*ty;const left=x<W/2;
  if(left)eL++;else eR++;if(Math.abs(k)>.25){if(left&&k<0)dgL++;else if(!left&&k>0)dgR++;}}
 const conv=(eL>8&&eR>8)?Math.min(dgL/eL,dgR/eR):0;
 const dark=clamp((.5-Lmed)/.4,0,1),lampOn=lights>=2&&Lmed<.42;
 let nat=0;for(let i=0;i<N;i++){const h=HU[i];if(h>=40&&h<=170&&SA[i]>.12&&VA[i]>.08)nat++;}nat/=N;
 // тип локации: взвешенные признаки → вероятности
 const lampy=lampOn?clamp(lights/6,0,1):0;
 const sc={
  street:1.1*vRuns+.9*conv+.85*lampy+.35*asp*(1-gr)+.3*vFrac*(lampOn?1:.3)+.3*dark*lampy-1.3*nat-1.4*wat-.4*(sky>.5?1:0),
  yard:.8*vRuns+.5*lampy+.3*dark+.25*vFrac-.9*conv-.9*gr-1.2*wat-.15,
  field:1.5*gr+.6*sky+.25*(1-vFrac)-1.4*vRuns-1.3*wat-.7*conv-.3,
  rails:2.2*conv+.5*asp+.15*hFrac-.9*vRuns-1.2*wat-.7*gr+.1*sky-.1,
  grave:.7*(1-clamp(sat/.3,0,1))+.5*(vRuns>.02&&vRuns<.12?1:0)+.25*clamp(1-sky*2,0,1)+.2*gr-.9*wat-.5*conv-.4*lampOn-.3,
  forest:.5*gr+1.0*vRuns+.9*nat+1.3*vFrac+.3*(1-sky)-1.2*wat-.9*conv-.5*lampy-.9,
  dock:2.0*wat+.35*sky+.2*hFrac-.9*vRuns-.9*gr-.4*conv-.3,
  bus:.9*(1-clamp(sky*6,0,1))+.35*dark+.4*lampy+.3*hFrac-1.2*gr-1.2*wat-1.0*vRuns-1.3*conv-.5};
 const names=Object.keys(sc),mxs=Math.max(...names.map(n=>sc[n])),ex=names.map(n=>Math.exp((sc[n]-mxs)*3.2)),zs=ex.reduce((a,b)=>a+b,0),prob={};names.forEach((n,i)=>prob[n]=ex[i]/zs);
 const rank=names.sort((a,b)=>prob[b]-prob[a]),loc=rank[0],conf=prob[loc];
 // цвета неба/горизонта/земли
 const avg=(ya,yb,x0,x1)=>{let r=0,g=0,b=0,n=0;for(let y=Math.max(0,ya);y<Math.min(H,yb);y++)for(let x=x0;x<x1;x++){const i=y*W+x;r+=R[i];g+=G[i];b+=B[i];n++;}n=n||1;return [r/n,g/n,b/n];};
 const topC=avg(0,Math.max(2,Math.round(H*.12)),0,W),horC=avg(Math.max(0,hy-Math.round(H*.1)),Math.max(hy,2),0,W),grC=avg(Math.round(H*.8),H,0,W);
 // тёплый «солнечный» акцент: самые яркие 1.5% верхних 60% кадра
 let gl=null;{const ys=[];for(let i=0;i<Math.round(N*.6);i++)ys.push(Y[i]);ys.sort((a,b)=>a-b);const th=ys[Math.floor(ys.length*.985)];let r=0,g=0,b=0,n=0;for(let i=0;i<Math.round(N*.6);i++)if(Y[i]>=th){r+=R[i];g+=G[i];b+=B[i];n++;}n=n||1;gl=[r/n,g/n,b/n];}
 const lampC=lights?[lr,lg,lb].map(v=>v/Math.max(1,lightArea)):null;
 // время суток
 const horWarm=(horC[0]-horC[2])/Math.max(60,horC[0]+horC[1]+horC[2])*3,horL=(.2126*horC[0]+.7152*horC[1]+.0722*horC[2])/255,topL=(.2126*topC[0]+.7152*topC[1]+.0722*topC[2])/255,topBlue=topC[2]-topC[0];
 const horDiff=Math.hypot(horC[0]-topC[0],horC[1]-topC[1],horC[2]-topC[2])/255;
 const fog=clamp(.55*clamp((.62-con)/.4,0,1)+.3*clamp((.2-sat)/.2,0,1)+.35*clamp((.18-horDiff)/.18,0,1)*(Lm>.28?1:0)+.15*(Lm>.35?1:0)-.15,0,1);
 let tod;
 if(lampNight)tod='night';
 else if(Lmed<.17&&topL<.2&&!(horWarm>.2&&horL>.4))tod='night';
 else if(horWarm>.14&&horL>.3)tod=topL<.3&&topBlue<35?'dusk':(topL<.36&&horWarm>.32?'dusk':'sun');
 else if(Lm<.42&&topBlue>8)tod='blue';
 else if(Lm<.2)tod='night';
 else if(fog>.5||sat<.13)tod='over';
 else tod='day';
 const base=TOD[tod],mx=(a,b,t)=>mixc(a,b,t),rg=a=>a.map(v=>Math.max(0,Math.min(255,Math.round(v))));
 const kref=.85;
 const lamp=lampC?rg(mx(base.lamp,(()=>{const m=Math.max(...lampC,1);return lampC.map(v=>v/m*255);})(),.75)):base.lamp;
 const hTop=rg(mx(base.top,topC,kref)),hHor=rg(mx(base.hor,horC,kref)),hGr=rg(mx(base.ground,grC.map(v=>v*.7),.7)),hGl=rg(mx(base.glow,gl,.55));
 const hFog=rg(mx(hHor,palette.reduce((a,p)=>a.map((v,i)=>v+p.rgb[i]*p.w),[0,0,0]),.4));
 const hSil=rg(palette.slice().sort((a,b)=>a.lab[0]-b.lab[0])[0].rgb.map(v=>v*.35));
 const tn=[mr,mg,mb].map(v=>v/Math.max(30,(mr+mg+mb)/3)),tint=tn.map(v=>1+(v-1)*.55).map(v=>clamp(v,.9,1.1));
 const gr0=LOCGR[loc];
 const grade={ex:clamp(gr0.ex*(.88+.5*(Lm-.3)),.78,1.12),de:clamp(.55-.9*sat,.1,.5),tint,bl:0};
 const colors=palette.map(p=>p.rgb);
 const desc=RF_LOC[loc]+', '+RF_RU[tod]+(fog>.45?', туман':'');
 const ms_=(typeof performance!=='undefined'?performance.now():Date.now())-T0;
 const h=(hash(colors.flat().join(',')+loc+tod)>>>0).toString(36);
 return {v:1,h,w:W,h2:H,loc,conf:+conf.toFixed(3),prob,tod,fog:+fog.toFixed(3),fogMul:+(.6+1.8*fog).toFixed(3),desc,
  tods:{top:hTop,hor:hHor,glow:hGl,fog:hFog,ground:hGr,sil:hSil,lamp},grade,palette:palette.map(p=>({w:+p.w.toFixed(3),rgb:p.rgb,lab:p.lab.map(v=>+v.toFixed(1))})),colors,
  feat:{L:+Lm.toFixed(3),Lmed:+Lmed.toFixed(3),con:+con.toFixed(3),sat:+sat.toFixed(3),warm:+warm.toFixed(3),sky:+sky.toFixed(3),hor:+hor.toFixed(3),gr:+gr.toFixed(3),wat:+wat.toFixed(3),asp:+asp.toFixed(3),vFrac:+vFrac.toFixed(3),vRuns:+vRuns.toFixed(3),conv:+conv.toFixed(3),lights,lightShare:+(lightArea/N).toFixed(4),hFrac:+hFrac.toFixed(3),horWarm:+horWarm.toFixed(3)},ms:Math.round(ms_*10)/10};
};
/*SG-BEGIN*/
/* ======================================================================
   v53 «Сцена по фото»: процедурная реконструкция раскладки (НЕ нейросеть-видео):
   фото -> точка схода, 4 луча-границы (пол/верх/левая/правая), метры по модели камеры, классы плоскостей,
   повторяющиеся элементы с шагом, лампы, акценты, текстуры плоскостей (гомография по лучам, тайл <=256),
   карта глубины DAV2 Small — только вспомогательный анализ плоскостей (планарность секторов); без неё — эвристики.
   Дальше a3photo строит модули в тайле ZP, камера идёт по a3route/a3cam, звук = свет ламп.
   ====================================================================== */
const SG_LONG=256,SG_H=1.6,D2R=Math.PI/180;
const sgSort=a=>Float32Array.from(a).sort();
function sgBlur3(a,W,H){const o=new Float32Array(W*H);for(let y=0;y<H;y++)for(let x=0;x<W;x++){let s=0,n=0;for(let j=-1;j<=1;j++)for(let i=-1;i<=1;i++){const xx=x+i,yy=y+j;if(xx<0||yy<0||xx>=W||yy>=H)continue;s+=a[yy*W+xx];n++;}o[y*W+x]=s/n;}return o;}
function sgBox(a,W,H,r,ch){ch=ch||1;const t=new Float32Array(a.length),o=new Float32Array(a.length),n=2*r+1;
 for(let c=0;c<ch;c++){for(let y=0;y<H;y++){let s=0;for(let x=-r;x<=r;x++)s+=a[(y*W+Math.min(W-1,Math.max(0,x)))*ch+c];for(let x=0;x<W;x++){t[(y*W+x)*ch+c]=s/n;s+=a[(y*W+Math.min(W-1,x+r+1))*ch+c]-a[(y*W+Math.max(0,x-r))*ch+c];}}
  for(let x=0;x<W;x++){let s=0;for(let y=-r;y<=r;y++)s+=t[(Math.min(H-1,Math.max(0,y))*W+x)*ch+c];for(let y=0;y<H;y++){o[(y*W+x)*ch+c]=s/n;s+=t[(Math.min(H-1,y+r+1)*W+x)*ch+c]-t[(Math.max(0,y-r)*W+x)*ch+c];}}}
 return o;}
function sgPix(src){
 const sw=src.naturalWidth||src.videoWidth||src.width,sh=src.naturalHeight||src.videoHeight||src.height,k=Math.min(1,SG_LONG/Math.max(sw,sh));
 const W=Math.max(16,Math.round(sw*k)),H=Math.max(16,Math.round(sh*k)),N=W*H,cv=document.createElement('canvas');cv.width=W;cv.height=H;
 const g=cv.getContext('2d',{willReadFrequently:true});g.imageSmoothingQuality='high';g.drawImage(src,0,0,W,H);
 const px=g.getImageData(0,0,W,H).data,R=new Float32Array(N),G=new Float32Array(N),B=new Float32Array(N),Y=new Float32Array(N);
 for(let i=0;i<N;i++){R[i]=px[i*4]/255;G[i]=px[i*4+1]/255;B[i]=px[i*4+2]/255;Y[i]=.2126*R[i]+.7152*G[i]+.0722*B[i];}
 // большая копия для текстур (до 1024 по длинной стороне)
 const kb=Math.min(1,1024/Math.max(sw,sh)),BW=Math.max(16,Math.round(sw*kb)),BH=Math.max(16,Math.round(sh*kb)),bc=document.createElement('canvas');bc.width=BW;bc.height=BH;
 const bg=bc.getContext('2d',{willReadFrequently:true});bg.imageSmoothingQuality='high';bg.drawImage(src,0,0,BW,BH);const bd=bg.getImageData(0,0,BW,BH).data;
 const Yb=sgBlur3(Y,W,H),gx=new Float32Array(N),gy=new Float32Array(N),mag=new Float32Array(N);
 for(let y=1;y<H-1;y++)for(let x=1;x<W-1;x++){const i=y*W+x;
  const a=Yb[i-W-1],b=Yb[i-W],c=Yb[i-W+1],d=Yb[i-1],e=Yb[i+1],f=Yb[i+W-1],gg=Yb[i+W],h=Yb[i+W+1];
  gx[i]=(c+2*e+h)-(a+2*d+f);gy[i]=(f+2*gg+h)-(a+2*b+c);mag[i]=Math.hypot(gx[i],gy[i]);}
 return {W,H,N,R,G,B,Y,Yb,gx,gy,mag,sw,sh,big:{W:BW,H:BH,d:bd}};}
// ---- камера: точка схода + фокус -> рыскание/тангаж; мир: x вправо, y вверх, z вдоль коридора, глаз в (0,0,0)
function sgCam(vp,f,W,H){
 const cx=W/2,cy=H/2,th=Math.atan((vp[1]-cy)/f),ps=Math.atan(-(vp[0]-cx)*Math.cos(th)/f);
 const F=[Math.sin(ps)*Math.cos(th),Math.sin(th),Math.cos(ps)*Math.cos(th)],r=[Math.cos(ps),0,-Math.sin(ps)];
 const u=[F[1]*r[2]-F[2]*r[1],F[2]*r[0]-F[0]*r[2],F[0]*r[1]-F[1]*r[0]];
 const C={f,cx,cy,th,ps,F,r,u,W,H};
 C.proj=P=>{const d=P[0]*F[0]+P[1]*F[1]+P[2]*F[2];if(d<=.05)return null;return [cx+f*(P[0]*r[0]+P[1]*r[1]+P[2]*r[2])/d,cy-f*(P[0]*u[0]+P[1]*u[1]+P[2]*u[2])/d];};
 C.ray=(x,y)=>{const a=(x-cx)/f,b=-(y-cy)/f;return [r[0]*a+u[0]*b+F[0],r[1]*a+u[1]*b+F[1],r[2]*a+u[2]*b+F[2]];};
 C.hitY=(x,y,Yp)=>{const d=C.ray(x,y);if(Math.abs(d[1])<1e-4)return null;const t=Yp/d[1];if(t<=0)return null;return [d[0]*t,Yp,d[2]*t];};
 C.hitX=(x,y,Xp)=>{const d=C.ray(x,y);if(Math.abs(d[0])<1e-4)return null;const t=Xp/d[0];if(t<=0)return null;return [Xp,d[1]*t,d[2]*t];};
 return C;}
// ---- точка схода: голосование направлений рёбер (без горизонталей/вертикалей)
function sgVP(I){
 const {W,H,N,gx,gy,mag}=I,so=sgSort(mag),thr=Math.max(so[Math.floor(N*.9)],.05),E=[];
 for(let y=2;y<H-2;y++)for(let x=2;x<W-2;x++){const i=y*W+x,m=mag[i];if(m<thr)continue;if(m<mag[i-1]||m<mag[i+1]||m<mag[i-W]||m<mag[i+W])continue;
  const dx=-gy[i]/m,dy=gx[i]/m;if(Math.abs(dy)<.17||Math.abs(dx)<.17)continue;E.push(x,y,dx,dy,Math.min(m,so[Math.floor(N*.995)]));}
 const ne=E.length/5;let tw=0;for(let k=0;k<ne;k++)tw+=E[k*5+4];
 const score=(cx,cy)=>{let s=0;for(let k=0;k<ne;k++){const o=k*5,vx=cx-E[o],vy=cy-E[o+1],l=Math.hypot(vx,vy);if(l<10)continue;const cr=Math.abs(E[o+2]*vy-E[o+3]*vx)/l,cd=Math.abs(E[o+2]*vx+E[o+3]*vy)/l;if(cd<.6)continue;s+=E[o+4]*Math.exp(-(cr/.085)*(cr/.085))*Math.min(1,l/40);}return s;};
 let best=[W*.5,H*.42],bs=-1,all=0,cnt=0;let nx=37,ny=29,x0=-.3*W,x1=1.3*W,y0=0,y1=.85*H;
 for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){const cx=x0+(x1-x0)*i/(nx-1),cy=y0+(y1-y0)*j/(ny-1),s=score(cx,cy);all+=s;cnt++;if(s>bs){bs=s;best=[cx,cy];}}
 // (v55) снимок «из-за угла»: лучшая точка вне кадра/у края -> ищем в правдоподобном окне (центр кадра, горизонт в средней трети)
 if(best[0]<.04*W||best[0]>.96*W||best[1]<.18*H||best[1]>.68*H){x0=.08*W;x1=.92*W;y0=.24*H;y1=.62*H;let b2=[W*.5,H*.42],s2=-1;
  for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){const cx=x0+(x1-x0)*i/(nx-1),cy=y0+(y1-y0)*j/(ny-1),s=score(cx,cy)*Math.exp(-(Math.pow((cx-.48*W)/(.2*W),2)+Math.pow((cy-.45*H)/(.1*H),2))/2);if(s>s2){s2=s;b2=[cx,cy];}}
  if(s2>.3*bs){best=b2;bs=s2;}else{x0=-.3*W;x1=1.3*W;y0=0;y1=.85*H;}}
 const st=[(x1-x0)/(nx-1),(y1-y0)/(ny-1)];let c0=best.slice();
 for(let j=-3;j<=3;j++)for(let i=-3;i<=3;i++){const cx=c0[0]+i*st[0]/3,cy=c0[1]+j*st[1]/3,s=score(cx,cy);if(s>bs){bs=s;best=[cx,cy];}}
 c0=best.slice();for(let j=-3;j<=3;j++)for(let i=-3;i<=3;i++){const cx=c0[0]+i*st[0]/9,cy=c0[1]+j*st[1]/9,s=score(cx,cy);if(s>bs){bs=s;best=[cx,cy];}}
 const mean=all/Math.max(1,cnt),conf=clamp((bs/Math.max(1e-6,mean)-1.5)/5,0,1)*clamp(ne/400,0,1);
 return {x:best[0],y:best[1],conf:+conf.toFixed(3),ne,share:+(bs/Math.max(1e-6,tw)).toFixed(3)};}
// ---- лучи из точки схода: гистограмма сходящихся рёбер + профиль цвета/текстуры вдоль луча -> 4 границы плоскостей
function sgRays(I,vp){
 const {W,H,R,G,B,gx,gy,mag}=I,NB=180,hist=new Float32Array(NB),P=new Float32Array(NB*5),so=sgSort(mag),thr=Math.max(so[Math.floor(I.N*.88)],.05),mx=so[Math.floor(I.N*.995)];
 for(let y=2;y<H-2;y++)for(let x=2;x<W-2;x++){const i=y*W+x,m=mag[i];if(m<thr)continue;const dx=-gy[i]/m,dy=gx[i]/m,vx=vp.x-x,vy=vp.y-y,l=Math.hypot(vx,vy);if(l<12)continue;
  const cr=Math.abs(dx*vy-dy*vx)/l,cd=Math.abs(dx*vx+dy*vy)/l;if(cd<.6||cr>.2)continue;let a=Math.atan2(y-vp.y,x-vp.x)/D2R;const b=Math.floor((a+180)/2)%NB;hist[b]+=Math.min(m,mx)*(1-cr/.2);}
 const hs=new Float32Array(NB);for(let b=0;b<NB;b++){let s=0;for(let k=-2;k<=2;k++)s+=hist[(b+k+NB)%NB]*(1-Math.abs(k)*.25);hs[b]=s;}
 const diag=Math.hypot(W,H);
 for(let b=0;b<NB;b++){const a=((b+.5)*2-180)*D2R,ca=Math.cos(a),sa=Math.sin(a);let n=0,r=0,g=0,bl=0,tx=0;for(let rr=14;rr<diag;rr+=2){const x=Math.round(vp.x+ca*rr),y=Math.round(vp.y+sa*rr);if(x<0||y<0||x>=W||y>=H)break;const i=y*W+x;r+=R[i];g+=G[i];bl+=B[i];tx+=Math.min(mag[i],mx);n++;}
  if(n>=6){P[b*5]=r/n;P[b*5+1]=g/n;P[b*5+2]=bl/n;P[b*5+3]=tx/n/Math.max(1e-6,mx)*3;P[b*5+4]=n;}else P[b*5+4]=0;}
 const D=new Float32Array(NB);for(let b=0;b<NB;b++){let l=[0,0,0,0],r=[0,0,0,0],nl=0,nr=0;for(let k=1;k<=3;k++){const bl=(b-k+NB)%NB,br=(b+k)%NB;if(P[bl*5+4]){for(let c=0;c<4;c++)l[c]+=P[bl*5+c];nl++;}if(P[br*5+4]){for(let c=0;c<4;c++)r[c]+=P[br*5+c];nr++;}}
  if(nl&&nr&&P[b*5+4]){D[b]=Math.hypot(l[0]/nl-r[0]/nr,l[1]/nl-r[1]/nr,l[2]/nl-r[2]/nr)+.35*Math.abs(l[3]/nl-r[3]/nr);}}
 const p95=a=>{const s=sgSort(a);return Math.max(1e-6,s[Math.floor(s.length*.95)]);},dn=p95(D),hn=p95(hs);
 const S=new Float32Array(NB);for(let b=0;b<NB;b++)S[b]=.5*D[b]/dn+.5*hs[b]/hn;
 const win={CR:[-84,-7],FR:[7,84],FL:[96,173],CL:[-173,-96]},out={},smax=Math.max(...S),ln=Math.log;
 for(const k of['CR','FR','FL','CL']){const [a0,a1]=win[k];let sm=0,hm=0;const idx=[];
  for(let b=0;b<NB;b++){const a=(b+.5)*2-180;if(a<a0||a>a1)continue;idx.push(b);if(S[b]>sm)sm=S[b];if(hs[b]>hm)hm=hs[b];}
  const strong=sm>=.5*smax;let bb=-1,bv=-1;
  for(const b of idx){const a=(b+.5)*2-180,t=Math.abs(Math.tan(a*D2R)),prior=Math.exp(-Math.pow(ln(Math.max(.02,t)/(k[0]==='C'?.9:.75)),2)/(2*1.1*1.1));const v=S[b]*prior;if(v>bv){bv=v;bb=b;}}
  if(strong){let b2=-1,bt=-1;for(const b of idx){const a=(b+.5)*2-180,t=Math.abs(Math.tan(a*D2R));if(S[b]>=.33*sm&&hs[b]>=.2*hm&&t>.12&&t<4&&t>bt){bt=t;b2=b;}}if(b2>=0){bb=b2;const sg=((b2+.5)*2-180)<0?(k[0]==='C'&&k[1]==='R'?1:-1):(k[1]==='R'?-1:1);let bh=hs[b2];for(let q=1;q<=4;q++){const bq=(b2+sg*q+NB)%NB;if(hs[bq]>bh){bh=hs[bq];bb=bq;}}}}
  const a=(bb+.5)*2-180;out[k]={ang:a,s:+(S[bb]/Math.max(1e-6,smax)).toFixed(3),h:+(hs[bb]/hn).toFixed(2),d:+(D[bb]/dn).toFixed(2),strong};}
 return {b:out,hist:hs,D,S,P};}
// предсказанный угол луча (от точки схода) линии (±W, Y, Z)
function sgLineAng(C,vp,X,Y){const p=C.proj([X,Y,8+40*(Math.abs(X)+Math.abs(Y))]);if(!p)return 0;return Math.atan2(p[1]-vp.y,p[0]-vp.x)/D2R;}
function sgSolveW(C,vp,ang,Y,sd){ // X (по знаку sd) такой, что линия (X,Y) идёт под углом ang
 let lo=.04,hi=80;const f=w=>sgLineAng(C,vp,sd*w,Y)-ang;let fl=f(lo),fh=f(hi);if(fl*fh>0)return Math.abs(fl)<Math.abs(fh)?lo:hi;
 for(let it=0;it<40;it++){const m=Math.sqrt(lo*hi),fm=f(m);if(fm*fl>0){lo=m;fl=fm;}else hi=m;}return Math.sqrt(lo*hi);}
function sgSolveY(C,vp,ang,X){ // высота Y (над глазом) линии (X,Y) под углом ang
 let lo=.03,hi=60;const f=y=>sgLineAng(C,vp,X,y)-ang;let fl=f(lo),fh=f(hi);if(fl*fh>0)return Math.abs(fl)<Math.abs(fh)?lo:hi;
 for(let it=0;it<40;it++){const m=Math.sqrt(lo*hi),fm=f(m);if(fm*fl>0){lo=m;fl=fm;}else hi=m;}return Math.sqrt(lo*hi);}
function sgSector(vp,ang){ // 0 пол, 1 справа, 2 верх, 3 слева по углу луча; ang: {CR,FR,FL,CL} в градусах
 return (x,y)=>{const a=Math.atan2(y-vp.y,x-vp.x)/D2R;if(a>=ang.FR&&a<ang.FL)return 0;if(a>=ang.CR&&a<ang.FR)return 1;if(a<ang.CR&&a>=ang.CL)return 2;return 3;};}
// ---- выборка из большой копии: билинейно, координаты — рабочий масштаб
function sgSamp(I,x,y,out){const b=I.big,k=b.W/I.W,X=x*k-.5,Y=y*k-.5;if(X<0||Y<0||X>=b.W-1||Y>=b.H-1)return false;
 const x0=X|0,y0=Y|0,fx=X-x0,fy=Y-y0,d=b.d,i00=(y0*b.W+x0)*4,i10=i00+4,i01=i00+b.W*4,i11=i01+4;
 for(let c=0;c<3;c++)out[c]=((d[i00+c]*(1-fx)+d[i10+c]*fx)*(1-fy)+(d[i01+c]*(1-fx)+d[i11+c]*fx)*fy)/255;return true;}
// ректификация: planeFn(u,v)->[X,Y,Z] (мир, единицы h); результат — нормированная картинка nu x nv (RGB 0..1) + доля попавших пикселей
function sgRect(I,C,planeFn,nu,nv){
 const o=new Float32Array(nu*nv*3),ok=new Uint8Array(nu*nv),tmp=[0,0,0];let n=0;
 for(let j=0;j<nv;j++)for(let i=0;i<nu;i++){const P=planeFn((i+.5)/nu,(j+.5)/nv),p=P&&C.proj(P);const k=j*nu+i;
  if(p&&p[0]>=0&&p[1]>=0&&p[0]<I.W-1&&p[1]<I.H-1&&sgSamp(I,p[0],p[1],tmp)){o[k*3]=tmp[0];o[k*3+1]=tmp[1];o[k*3+2]=tmp[2];ok[k]=1;n++;}}
 // дыры: ближайший слева/справа в строке, затем по столбцу
 let mr=0,mg=0,mb=0,c=0;for(let k=0;k<nu*nv;k++)if(ok[k]){mr+=o[k*3];mg+=o[k*3+1];mb+=o[k*3+2];c++;}
 if(c){mr/=c;mg/=c;mb/=c;}
 for(let j=0;j<nv;j++){let last=-1;for(let i=0;i<nu;i++){const k=j*nu+i;if(ok[k])last=i;else if(last>=0){const q=j*nu+last;o[k*3]=o[q*3];o[k*3+1]=o[q*3+1];o[k*3+2]=o[q*3+2];}}
  last=-1;for(let i=nu-1;i>=0;i--){const k=j*nu+i;if(ok[k])last=i;else if(last>=0&&!(o[k*3]||o[k*3+1]||o[k*3+2])){const q=j*nu+last;o[k*3]=o[q*3];o[k*3+1]=o[q*3+1];o[k*3+2]=o[q*3+2];}}}
 for(let k=0;k<nu*nv;k++)if(!(o[k*3]||o[k*3+1]||o[k*3+2])){o[k*3]=mr;o[k*3+1]=mg;o[k*3+2]=mb;}
 return {d:o,ok,nu,nv,frac:n/(nu*nv),mean:[mr,mg,mb]};}
const sgY3=(d,k)=>.2126*d[k*3]+.7152*d[k*3+1]+.0722*d[k*3+2];
// видимая дальность плоскости X=Xp (в единицах h): ближайшее Z по краям кадра
function sgNearZ(I,C,fn){let zs=[];const W=I.W,H=I.H,pts=[];for(let x=0;x<W;x+=6){pts.push([x,0],[x,H-1]);}for(let y=0;y<H;y+=6){pts.push([0,y],[W-1,y]);}
 for(const [x,y] of pts){const P=fn(x,y);if(P&&P[2]>.3&&P[2]<60)zs.push(P[2]);}zs.sort((a,b)=>a-b);return zs.length?zs[Math.floor(zs.length*.1)]:3;}
// светлые пятна: лампы/окна (контраст к окружению) — без нейросети
function sgSpots(I){
 const {W,H,N,Y,R,G,B}=I,bl=sgBox(Y,W,H,5,1),so=sgSort(Y),pk=so[Math.floor(N*.997)],th=Math.max(.5,pk*.72),m=new Uint8Array(N);
 for(let i=0;i<N;i++)if(Y[i]>=th&&Y[i]-bl[i]>.14)m[i]=1;
 const seen=new Uint8Array(N),out=[],stk=[];
 for(let i0=0;i0<N;i0++){if(!m[i0]||seen[i0])continue;let a=0,sx=0,sy=0,sw=0,r=0,g=0,b=0,x0=1e9,x1=-1,y0=1e9,y1=-1;stk.length=0;stk.push(i0);seen[i0]=1;
  while(stk.length){const i=stk.pop(),x=i%W,y=(i/W)|0,w=Y[i];a++;sx+=x*w;sy+=y*w;sw+=w;r+=R[i];g+=G[i];b+=B[i];if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y;
   for(const j of[x>0?i-1:-1,x<W-1?i+1:-1,y>0?i-W:-1,y<H-1?i+W:-1])if(j>=0&&m[j]&&!seen[j]){seen[j]=1;stk.push(j);}}
  if(a<1||a>140)continue;const mx=Math.max(r,g,b)||1;out.push({x:sx/sw,y:sy/sw,a,w:x1-x0+1,h:y1-y0+1,col:[r/mx,g/mx,b/mx],Y:sw/a});}
 return out;}
function sgPitch(zs,minGap,maxP){ // шаг повторяющихся элементов по ряду Z (м): медиана малых разностей + МНК
 zs=zs.slice().sort((a,b)=>a-b);const st=[];for(const z of zs){if(!st.length||z-st[st.length-1].z>minGap)st.push({z,n:1});else{const s=st[st.length-1];s.z=(s.z*s.n+z)/(s.n+1);s.n++;}}
 const Z=st.map(s=>s.z);if(Z.length<3)return null;const d=[];for(let i=1;i<Z.length;i++)d.push(Z[i]-Z[i-1]);const ds=d.slice().sort((a,b)=>a-b);
 let p=ds[Math.floor(ds.length*.4)];if(!(p>0))return null;
 for(let it=0;it<3;it++){const ks=Z.map(z=>Math.round((z-Z[0])/p));let sxx=0,sxy=0,sx=0,sy=0,n=Z.length;for(let i=0;i<n;i++){sx+=ks[i];sy+=Z[i];sxx+=ks[i]*ks[i];sxy+=ks[i]*Z[i];}const den=n*sxx-sx*sx;if(Math.abs(den)<1e-6)break;p=(n*sxy-sx*sy)/den;}
 const ks=Z.map(z=>Math.round((z-Z[0])/p)),z0=Z[0];let res=0;for(let i=0;i<Z.length;i++)res+=Math.abs(Z[i]-(z0+ks[i]*p));res/=Z.length;
 const miss=(ks[ks.length-1]+1)-Z.length;return {pitch:p,z0,n:Z.length,resid:res,rel:res/p,gaps:miss,stations:Z};}
function sgAuto(a,lo,hi){ // автокорреляция нормированная: лучший лаг в [lo,hi] (в отсчётах)
 const n=a.length;let m=0;for(const v of a)m+=v;m/=n;let v0=0;for(const v of a)v0+=(v-m)*(v-m);if(v0<1e-9)return {lag:0,r:0};
 let bl=0,br=-1;for(let L=lo;L<=Math.min(hi,n-4);L++){let s=0;for(let i=0;i+L<n;i++)s+=(a[i]-m)*(a[i+L]-m);const r=s/v0*n/(n-L);if(r>br){br=r;bl=L;}}return {lag:bl,r:br};}
// ---- глубина как вспомогательный анализ плоскостей: инверсная глубина на плоскости аффинна по пикселям -> R2 по сектору
function sgPlanar(I,dep,secFn){
 if(!dep||!dep.d)return null;const out=[0,1,2,3].map(()=>({n:0,sx:0,sy:0,sz:0,sxx:0,sxy:0,syy:0,sxz:0,syz:0,szz:0,mz:0}));
 for(let y=0;y<I.H;y+=2)for(let x=0;x<I.W;x+=2){const s=secFn(x,y),z=dep.d[Math.min(dep.h-1,Math.round(y/(I.H-1)*(dep.h-1)))*dep.w+Math.min(dep.w-1,Math.round(x/(I.W-1)*(dep.w-1)))],o=out[s],u=x/I.W,v=y/I.H;
  o.n++;o.sx+=u;o.sy+=v;o.sz+=z;o.sxx+=u*u;o.sxy+=u*v;o.syy+=v*v;o.sxz+=u*z;o.syz+=v*z;o.szz+=z*z;}
 return out.map(o=>{if(o.n<12)return {n:o.n,r2:0,mean:0,a:0,b:0};
  // нормальные уравнения МНК z = a u + b v + c (3x3)
  const A=[[o.sxx,o.sxy,o.sx],[o.sxy,o.syy,o.sy],[o.sx,o.sy,o.n]],bb=[o.sxz,o.syz,o.sz];
  const det=(m)=>m[0][0]*(m[1][1]*m[2][2]-m[1][2]*m[2][1])-m[0][1]*(m[1][0]*m[2][2]-m[1][2]*m[2][0])+m[0][2]*(m[1][0]*m[2][1]-m[1][1]*m[2][0]),D=det(A);
  if(Math.abs(D)<1e-9)return {n:o.n,r2:0,mean:o.sz/o.n,a:0,b:0};
  const rep=(k)=>A.map((r,i)=>r.map((v,j)=>j===k?bb[i]:v)),a=det(rep(0))/D,b=det(rep(1))/D,c=det(rep(2))/D;
  const mean=o.sz/o.n,tot=o.szz-o.n*mean*mean,ssr=o.szz-(a*o.sxz+b*o.syz+c*o.sz);return {n:o.n,r2:+clamp(1-ssr/Math.max(1e-9,tot),0,1).toFixed(3),mean:+mean.toFixed(3),a:+a.toFixed(3),b:+b.toFixed(3)};});}
// ---- текстура из ректификации: убрать освещение (деление на сильное размытие), нормировать по среднему, ресемплинг в POT-канвас
function sgTexture(rect,o){
 o=o||{};const {d,nu,nv}=rect,N=nu*nv,mean=rect.mean.slice();let src=d;
 if(o.delight!==false){const r=Math.max(3,Math.round(Math.min(nu,nv)/4)),lo=sgBox(sgBox(d,nu,nv,r,3),nu,nv,r,3),dst=new Float32Array(d.length);
  for(let i=0;i<N;i++){for(let c=0;c<3;c++){const q=lo[i*3+c]+.02;dst[i*3+c]=clamp(d[i*3+c]/q,.45,2.2)*(rect.mean[c]||.1);}}src=dst;}
 let m=[0,0,0];for(let i=0;i<N;i++)for(let c=0;c<3;c++)m[c]+=src[i*3+c];m=m.map(v=>v/N||.1);
 const id=new ImageData(nu,nv);
 for(let i=0;i<N;i++){for(let c=0;c<3;c++){const v=o.real?src[i*3+c]:src[i*3+c]/Math.max(.02,m[c])*.5;id.data[i*4+c]=clamp(Math.round(v*255),0,255);}id.data[i*4+3]=255;}
 const a=document.createElement('canvas');a.width=nu;a.height=nv;a.getContext('2d').putImageData(id,0,0);
 const pw=o.w||256,ph=o.h||256,cv=document.createElement('canvas');cv.width=pw;cv.height=ph;const g=cv.getContext('2d');g.imageSmoothingQuality='high';g.drawImage(a,0,0,pw,ph);
 return {cv,w:pw,h:ph,mean:m,real:!!o.real};}
function sgInpaint(I,spots){ // закрасить лампы в большой копии (для текстуры потолка): среднее по кольцу
 const b=I.big,k=b.W/I.W,d=b.d;
 for(const s of spots){const r=Math.max(s.w,s.h)*k*.75+3*k,R2=r*1.9,cx=s.x*k,cy=s.y*k;let sr=0,sg=0,sb=0,n=0;
  for(let a=0;a<24;a++){const t=a/24*6.2832,x=Math.round(cx+Math.cos(t)*R2),y=Math.round(cy+Math.sin(t)*R2);if(x<0||y<0||x>=b.W||y>=b.H)continue;const i=(y*b.W+x)*4;sr+=d[i];sg+=d[i+1];sb+=d[i+2];n++;}
  if(!n)continue;sr/=n;sg/=n;sb/=n;const x0=Math.max(0,Math.floor(cx-R2)),x1=Math.min(b.W-1,Math.ceil(cx+R2)),y0=Math.max(0,Math.floor(cy-R2)),y1=Math.min(b.H-1,Math.ceil(cy+R2));
  for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){const dd=Math.hypot(x-cx,y-cy);if(dd>r*1.35)continue;const w=clamp(1-(dd-r*.6)/(r*.75),0,1),i=(y*b.W+x)*4;d[i]=d[i]*(1-w)+sr*w;d[i+1]=d[i+1]*(1-w)+sg*w;d[i+2]=d[i+2]*(1-w)+sb*w;}}}
const SG_RU={floor:{conc:'бетон',asph:'асфальт',tile:'плитка',grass:'трава',water:'вода',boards:'доски',dirt:'земля',rails:'рельсы'},top:{ceiling:'навес/потолок',sky:'небо',canopy:'кроны'},
 side:{open:'открыто',wall:'стена',storefront:'витрины со светом',columns:'колонны',fence:'забор',trees:'деревья',houses:'дома с окнами',shutters:'рольставни'}};
// ---- классы боковой плоскости по ректифицированной картинке (метры по модели камеры)
function sgSideClass(rect,Z0,Z1,Hm,gw){
 const {d,nu,nv}=rect,N=nu*nv,Ym=new Float32Array(N);for(let k=0;k<N;k++)Ym[k]=sgY3(d,k);
 let mY=0,sq=0,gr=0,br=0;const so=sgSort(Ym),p99=so[Math.floor(N*.99)],bth=Math.max(.42,.68*p99);
 for(let k=0;k<N;k++){mY+=Ym[k];sq+=Ym[k]*Ym[k];const r=d[k*3]/gw[0],g=d[k*3+1]/gw[1],b=d[k*3+2]/gw[2];if(g>r*1.18&&g>b*1.1&&Ym[k]>.03)gr++;if(Ym[k]>=bth)br++;}
 mY/=N;const sY=Math.sqrt(Math.max(0,sq/N-mY*mY)),greenF=gr/N,bright=br/N;
 // профили по u: средний цвет, вертикальные края
 const cm=new Float32Array(nu*3),vE=new Float32Array(nu);
 for(let i=0;i<nu;i++){let r=0,g=0,b=0,e=0;for(let j=0;j<nv;j++){const k=j*nu+i;r+=d[k*3];g+=d[k*3+1];b+=d[k*3+2];const a=Ym[j*nu+Math.max(0,i-1)],c=Ym[j*nu+Math.min(nu-1,i+1)];e+=Math.abs(c-a);}cm[i*3]=r/nv;cm[i*3+1]=g/nv;cm[i*3+2]=b/nv;vE[i]=e/nv;}
 const med=[0,1,2].map(c=>{const a=[];for(let i=0;i<nu;i++)a.push(cm[i*3+c]);a.sort((x,y)=>x-y);return a[nu>>1];});
 const dev=new Float32Array(nu);for(let i=0;i<nu;i++)dev[i]=Math.hypot(cm[i*3]-med[0],cm[i*3+1]-med[1],cm[i*3+2]-med[2]);
 const sd=sgSort(dev),dth=Math.max(.07,sd[Math.floor(nu*.5)]*2.2),strips=[];let i=0;const L=(Z1-Z0)/nu;
 while(i<nu){if(dev[i]>dth){let j=i;while(j<nu&&dev[j]>dth)j++;const w=(j-i)*L;
   // непрерывность по высоте
   let cont=0;const ic=Math.floor((i+j)/2);for(let q=0;q<nv;q++){const k=q*nu+ic;if(Math.hypot(d[k*3]-med[0],d[k*3+1]-med[1],d[k*3+2]-med[2])>dth*.7)cont++;}cont/=nv;
   if(w>=.1&&w<=1.1&&cont>=.55)strips.push({z:Z0+(i+j)/2*L,w,cont});i=j;}else i++;}
 // периодичность вертикальных краёв
 const ve=Array.from(vE),vm=ve.reduce((a,b)=>a+b,0)/nu,vs=Math.sqrt(ve.reduce((a,b)=>a+(b-vm)*(b-vm),0)/nu),peaks=[];
 for(let q=1;q<nu-1;q++)if(ve[q]>vm+1.0*vs&&ve[q]>=ve[q-1]&&ve[q]>=ve[q+1])peaks.push(Z0+q*L);
 const ac=sgAuto(ve,Math.max(2,Math.round(.5/L)),Math.round(5/L));
 // нижняя полоса против средней (цоколь)
 const band=(a,b)=>{let s=0,c=0;for(let j=Math.floor(nv*a);j<Math.floor(nv*b);j++)for(let q=0;q<nu;q++){s+=Ym[j*nu+q];c++;}return s/Math.max(1,c);};
 const upY=band(.1,.5),lowY=band(.75,1),F={mY:+mY.toFixed(3),sY:+sY.toFixed(3),green:+greenF.toFixed(3),bright:+bright.toFixed(3),strips:strips.length,peaks:peaks.length,acR:+ac.r.toFixed(2),upY:+upY.toFixed(3),lowY:+lowY.toFixed(3)};
 let cls='wall',pitch=null,items=null;
 const sp=strips.length>=2?sgPitch(strips.map(s=>s.z),.2,6):null;
 if(mY>.18&&bright>.05&&peaks.length>=5&&upY>=lowY&&greenF<.2)cls='storefront';
 else if(strips.length>=2&&(strips.length>=3?sp&&sp.rel<.3:true)&&(mY<.2||bright<.12))cls='columns';
 else if(greenF>.3)cls='trees';
 else if(bright>.14&&peaks.length>=3&&upY>=lowY*1.05)cls='storefront';
 else if(mY<.07&&sY<.07)cls='open';
 else if(bright>.02&&bright<=.14&&peaks.length>=3&&ac.r>.25)cls='houses';
 else if(peaks.length>=9&&ac.r>.5&&mY>.12)cls='fence';
 if(cls==='columns'){const ws=strips.map(s=>s.w).sort((a,b)=>a-b);items={z:strips.map(s=>+(s.z*SG_H).toFixed(2)),w:+(ws[ws.length>>1]*SG_H).toFixed(2),col:[0,1,2].map(c=>0)};
  let rr=0,gg=0,bb=0,n=0;for(const s of strips){const ic=Math.round((s.z-Z0)/L);if(ic>=0&&ic<nu){rr+=cm[ic*3];gg+=cm[ic*3+1];bb+=cm[ic*3+2];n++;}}items.col=n?[rr/n,gg/n,bb/n]:[.3,.2,.15];
  pitch=sp?{p:+(sp.pitch*SG_H).toFixed(2),z0:+(sp.z0*SG_H).toFixed(2),n:sp.n,rel:+sp.rel.toFixed(2)}:{p:+(strips.length>1?((strips[strips.length-1].z-strips[0].z)/(strips.length-1)*SG_H):3).toFixed(2),z0:+(strips[0].z*SG_H).toFixed(2),n:strips.length,rel:.4};}
 else if(cls==='storefront'||cls==='houses'||cls==='fence'){const sp2=sgPitch(peaks,.25,8);pitch=sp2?{p:+(sp2.pitch*SG_H).toFixed(2),z0:+(sp2.z0*SG_H).toFixed(2),n:sp2.n,rel:+sp2.rel.toFixed(2)}:{p:ac.lag?+(ac.lag*L*SG_H).toFixed(2):1.4,z0:0,n:peaks.length,rel:.5};}
 return {cls,pitch,items,F,strips:strips.length};}
function sgShutter(I,C,sd,Ws,Ytop,Z0,Zd){ // (v55) рольставни/жалюзи: частые горизонтальные полосы одинакового шага (3–8 см) на боковой плоскости
 const nu=48,nv=200,Hm=(Ytop+1)*SG_H,rect=sgRect(I,C,(u,v)=>[sd*Ws,Ytop-v*(Ytop+1),Z0+u*(Zd-Z0)],nu,nv),d=rect.d,row=new Float32Array(nv),col=new Float32Array(nu);
 for(let j=0;j<nv;j++){let s=0;for(let i=0;i<nu;i++){const y=sgY3(d,j*nu+i);s+=y;}row[j]=s/nu;}
 const b=sgBox(row,nv,1,4,1),hp=Float32Array.from(row,(v,i)=>v-b[i]);let v0=0;for(const v of hp)v0+=v*v;v0=Math.sqrt(v0/nv);
 const ac=sgAuto(hp,2,Math.round(.14/(Hm/nv))),pit=ac.lag?ac.lag*Hm/nv:0;
 // доля колонок, где та же полосатость (шторы, а не одна случайная полоса)
 let ok=0;for(let i=0;i<nu;i++){const c=new Float32Array(nv);for(let j=0;j<nv;j++)c[j]=sgY3(d,j*nu+i);const bb=sgBox(c,nv,1,4,1),h2=Float32Array.from(c,(v,q)=>v-bb[q]),a2=sgAuto(h2,2,Math.round(.14/(Hm/nv)));if(a2.r>.3)ok++;}
 return {r:+ac.r.toFixed(2),pitch:+pit.toFixed(3),amp:+v0.toFixed(4),cols:+(ok/nu).toFixed(2),mean:rect.mean};}
function sgFloorClass(rect,Zlen,gw,gY){
 const {d,nu,nv}=rect,N=nu*nv,Ym=new Float32Array(N);let mY=0,sq=0,gr=0,bl=0,rN=0,bN=0;
 for(let k=0;k<N;k++){const y=sgY3(d,k);Ym[k]=y;mY+=y;sq+=y*y;const r=d[k*3]/gw[0],g=d[k*3+1]/gw[1],b=d[k*3+2]/gw[2];if(g>r*1.18&&g>b*1.1&&y>.03)gr++;if(b>r*1.2&&b>g*1.02&&y>.05)bl++;rN+=r;bN+=b;}
 mY/=N;const sY=Math.sqrt(Math.max(0,sq/N-mY*mY));
 const row=new Float32Array(nv),col=new Float32Array(nu);for(let j=0;j<nv;j++)for(let i=0;i<nu;i++){row[j]+=Ym[j*nu+i]/nu;col[i]+=Ym[j*nu+i]/nv;}
 const hp=a=>{const b=sgBox(a,a.length,1,3,1);return Float32Array.from(a,(v,i)=>v-b[i]);},Lz=Zlen/nv;
 const ar=sgAuto(hp(row),Math.max(2,Math.round(.12/Lz)),Math.round(1.5/Lz)),ac=sgAuto(hp(col),2,Math.round(nu/3));
 const F={mY:+mY.toFixed(3),sY:+sY.toFixed(3),green:+(gr/N).toFixed(3),blue:+(bl/N).toFixed(3),per:+ar.r.toFixed(2),perx:+ac.r.toFixed(2),warm:+(rN/bN).toFixed(2)};
 let cls='conc';
 if(gr/N>.3)cls='grass';else if(bl/N>.45&&sY<.05)cls='water';
 else if(ar.r>.55&&ac.r<.45&&sY>.03)cls='boards';
 else if(ar.r>.4&&ac.r>.4)cls='tile';
 else if(sY>.08&&rN/bN>1.5&&mY>.12)cls='dirt';
 else if(mY<.8*gY)cls='asph';
 return {cls,F};}
function sgTopClass(I,sec,vp,spotsTop,gw){
 const {W,H,R,G,B,Y,mag,gx,gy}=I;let n=0,gr=0,bl=0,e=0,cv=0,mY=0;const th=sgSort(mag)[Math.floor(I.N*.86)];
 for(let y=0;y<H;y++)for(let x=0;x<W;x++){if(sec(x,y)!==2)continue;const i=y*W+x;n++;mY+=Y[i];const r=R[i]/gw[0],g=G[i]/gw[1],b=B[i]/gw[2];if(g>r*1.18&&g>b*1.1&&Y[i]>.03)gr++;if(b>r*1.15&&b>g&&Y[i]>.08)bl++;
  if(mag[i]>th){e++;const m=mag[i],dx=-gy[i]/m,dy=gx[i]/m,vx=vp.x-x,vy=vp.y-y,l=Math.hypot(vx,vy);if(l>8&&Math.abs(dx*vy-dy*vx)/l<.2&&Math.abs(dx*vx+dy*vy)/l>.6)cv++;}}
 n=n||1;mY/=n;const F={n,green:+(gr/n).toFixed(3),blue:+(bl/n).toFixed(3),edge:+(e/n).toFixed(3),conv:+(cv/Math.max(1,e)).toFixed(3),mY:+mY.toFixed(3),spots:spotsTop};
 let cls='sky';
 if(spotsTop>=2||(F.conv>.4&&F.edge>.05&&F.green<.2))cls='ceiling';else if(gr/n>.25)cls='canopy';
 return {cls,F};}
function sgAccents(I,C,vp,sec,spots,gw){
 const {W,H,R,G,B,Y,N}=I,q=new Float32Array(N*3);
 for(let i=0;i<N;i++){const r=R[i]/gw[0],g=G[i]/gw[1],b=B[i]/gw[2],m=(r+g+b)/3||1;q[i*3]=r/m;q[i*3+1]=g/m;q[i*3+2]=b/m;}
 const bg=sgBox(q,W,H,9,3),m=new Uint8Array(N);
 for(let i=0;i<N;i++){if(Y[i]<.06||Y[i]>.8)continue;if(Math.hypot(q[i*3]-bg[i*3],q[i*3+1]-bg[i*3+1],q[i*3+2]-bg[i*3+2])>.55)m[i]=1;}
 for(const s of spots){const r=Math.max(s.w,s.h)+3;for(let y=Math.max(0,Math.floor(s.y-r));y<Math.min(H,Math.ceil(s.y+r));y++)for(let x=Math.max(0,Math.floor(s.x-r));x<Math.min(W,Math.ceil(s.x+r));x++)m[y*W+x]=0;}
 const seen=new Uint8Array(N),out=[],stk=[];
 for(let i0=0;i0<N;i0++){if(!m[i0]||seen[i0])continue;let a=0,x0=1e9,x1=-1,y0=1e9,y1=-1,r=0,g=0,b=0;stk.length=0;stk.push(i0);seen[i0]=1;
  while(stk.length){const i=stk.pop(),x=i%W,y=(i/W)|0;a++;r+=R[i];g+=G[i];b+=B[i];if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y;
   for(const j of[x>0?i-1:-1,x<W-1?i+1:-1,y>0?i-W:-1,y<H-1?i+W:-1])if(j>=0&&m[j]&&!seen[j]){seen[j]=1;stk.push(j);}}
  const bw=x1-x0+1,bh=y1-y0+1;if(a<6||bw<2||bh<2)continue;out.push({a,x0,x1,y0,y1,bw,bh,col:[r/a,g/a,b/a]});}
 out.sort((p,q2)=>q2.a-p.a);const res=[],f=C.f;
 for(const o of out.slice(0,10)){const cx=(o.x0+o.x1)/2,asp=o.bh/o.bw,botY=o.y1;
  const elevated=botY<vp.y+.1*H&&asp>.6&&asp<1.7&&o.bw>=3;
  if(elevated){const Zs=f*.7/SG_H/o.bw,d=C.ray(cx,(o.y0+o.y1)/2),t=Zs/Math.max(.2,d[2]),P=[d[0]*t,d[1]*t,Zs];
   res.push({kind:'sign',x:+(P[0]*SG_H).toFixed(2),y:+((1+P[1])*SG_H).toFixed(2),z:+(P[2]*SG_H).toFixed(2),w:.7,col:o.col.map(v=>+v.toFixed(3))});continue;}
  const P=C.hitY(cx,botY+.5,-1);if(!P||P[2]<1.1||P[2]>30)continue;const Z=P[2],wm=o.bw*Z/f,hm=o.bh*Z/f;
  if(asp>=1.6&&hm<1.1)res.push({kind:'bollard',x:+(P[0]*SG_H).toFixed(2),z:+(Z*SG_H).toFixed(2),w:+Math.max(.1,wm*SG_H).toFixed(2),h:+(hm*SG_H).toFixed(2),col:o.col.map(v=>+v.toFixed(3))});
  else if(wm>.35&&hm>.25&&hm<2.2)res.push({kind:'box',x:+(P[0]*SG_H).toFixed(2),z:+(Z*SG_H).toFixed(2),w:+(wm*SG_H).toFixed(2),h:+(hm*SG_H).toFixed(2),col:o.col.map(v=>+v.toFixed(3))});}
 return res;}
/* ---------- главная: фото -> граф сцены ---------- */
NC.sceneFromImage=function(src,o){
 o=o||{};const T0=(typeof performance!=='undefined'?performance.now():Date.now()),I=sgPix(src),{W,H}=I,f=(o.f||.8)*Math.max(W,H);
 const vpr=sgVP(I),vp0=vpr.conf>=.12?vpr:{x:W*.5,y:H*.44,conf:0,ne:vpr.ne};const vp={x:vp0.x,y:vp0.y};
 const C=sgCam([vp.x,vp.y],f,W,H),RY=sgRays(I,vp),rb=RY.b,ang={CR:rb.CR.ang,FR:rb.FR.ang,FL:rb.FL.ang,CL:rb.CL.ang};
 const Wr=sgSolveW(C,vp,ang.FR,-1,1),Wl=sgSolveW(C,vp,ang.FL,-1,-1),Yr=sgSolveY(C,vp,ang.CR,Wr),Yl=sgSolveY(C,vp,ang.CL,-Wl);
 const sec=sgSector(vp,ang),dep=o.depth||null,planar=sgPlanar(I,dep,sec);
 // глобальные: среднее
 let gR=0,gG=0,gB=0,gY=0;for(let i=0;i<I.N;i++){gR+=I.R[i];gG+=I.G[i];gB+=I.B[i];gY+=I.Y[i];}const gw=[gR/I.N||.1,gG/I.N||.1,gB/I.N||.1];gY/=I.N;
 // пятна света
 const spots=sgSpots(I);const spMax=spots.reduce((m,s)=>Math.max(m,s.a),1),topSpots=spots.filter(s=>sec(s.x,s.y)===2&&s.y<vp.y-2&&s.a>=Math.max(1,.02*spMax));
 const top=sgTopClass(I,sec,vp,topSpots.length,gw);
 // размеры (м)
 const Yc=top.cls==='ceiling'?(Yr+Yl)/2:null;
 let Hc=Yc!==null?(1+Yc)*SG_H:null;
 const sideTop=(Y)=>(1+Y)*SG_H;
 // фича-сторона: ректификация
 const sides={};
 for(const [key,sd,Ws,Ys] of[['right',1,Wr,Yr],['left',-1,Wl,Yl]]){
  const Ytop=Yc!==null?Yc:Ys,zn=Math.max(sgNearZ(I,C,(x,y)=>C.hitX(x,y,sd*Ws)),1.8),Z0=zn,Z1=zn+6,nu=96,nv=48;
  const rect=sgRect(I,C,(u,v)=>[sd*Ws,-1+v*(Ytop+1),Z0+u*(Z1-Z0)],256,96),Zd=Z0+14;
  const rectD=sgRect(I,C,(u,v)=>[sd*Ws,Ytop-v*(Ytop+1),Z0+u*(Zd-Z0)],160,40);
  const sc=sgSideClass(rectD,Z0,Zd,(Ytop+1)*SG_H,gw);sides[key]={sd,W:Ws*SG_H,Ytop,Z0,Z1,rect,sc};
  try{sc.sh=sgShutter(I,C,sd,Ws,Ytop,Z0,Zd);}catch(e){sc.sh=null;}
  if(sc.sh&&sc.sh.r>.33&&sc.sh.cols>.4&&['wall','houses','open','fence'].includes(sc.cls)){sc.cls='shutters';sc.pitch=null;}
  const pi=planar?planar[sd>0?1:3]:null;if(pi)sc.F.r2=pi.r2;
  // глубина: у «открыто»/«стена» уточняем — плоская и ближняя -> стена
  if(pi&&sc.cls==='open'&&pi.r2>.75&&pi.mean>.5)sc.cls='wall';}
 // лампы потолка -> 3D
 let lamps=[],stations=null,rows=[],lampPitch=null;
 if(top.cls==='ceiling'){const Yq=Yc;for(const s of topSpots){const P=C.hitY(s.x,s.y,Yq);if(!P||P[2]<1.2||P[2]>22)continue;lamps.push({X:P[0],Z:P[2],col:s.col,a:s.a,Y:s.Y});}
  if(lamps.length>=2){const xs=lamps.map(l=>l.X).sort((a,b)=>a-b);let cl=[[xs[0]]];for(let i=1;i<xs.length;i++){if(xs[i]-xs[i-1]>.45)cl.push([xs[i]]);else cl[cl.length-1].push(xs[i]);}
   rows=cl.filter(c=>c.length>=2||cl.length<=2).map(c=>c.reduce((a,b)=>a+b,0)/c.length);if(!rows.length)rows=[xs.reduce((a,b)=>a+b,0)/xs.length];}
  const zs=lamps.filter(l=>l.Z<12).map(l=>l.Z);const sp=sgPitch(zs,.35,10);if(sp&&sp.rel<.25)lampPitch={p:+(sp.pitch*SG_H).toFixed(2),z0:+(sp.z0*SG_H).toFixed(2),n:sp.n,rel:+sp.rel.toFixed(2)};stations=sp?sp.stations:null;}
 // пол: текстура из ректификации
 const Xa=-Wl+.12,Xb=Wr-.12,zF=Math.max(sgNearZ(I,C,(x,y)=>C.hitY(x,y,-1)),1.4),ZF1=zF+4,fn=96,fnv=96;
 const rF=sgRect(I,C,(u,v)=>[Xa+u*(Xb-Xa),-1,zF+v*(ZF1-zF)],fn,fnv),floor=sgFloorClass(rF,ZF1-zF,gw,gY),rFt=sgRect(I,C,(u,v)=>[Xa+u*(Xb-Xa),-1,zF+v*(ZF1-zF)],192,192);
 // потолок: текстура без ламп
 let ceilTex=null,ceilRect=null,zC=0;
 if(top.cls==='ceiling'){sgInpaint(I,topSpots);zC=Math.max(1.5,sgNearZ(I,C,(x,y)=>C.hitY(x,y,Yc)));ceilRect=sgRect(I,C,(u,v)=>[-Wl+.12+u*(Wl+Wr-.24),Yc,zC+v*4.5],192,192);ceilTex=sgTexture(ceilRect);}
 const T={floor:sgTexture(rFt),ceil:ceilTex};
 T.floor.size=[(Xb-Xa)*SG_H,(ZF1-zF)*SG_H];T.floor.org=[Xa*SG_H,zF*SG_H];if(T.ceil){T.ceil.size=[(Wl+Wr-.24)*SG_H,4.5*SG_H];T.ceil.org=[(-Wl+.12)*SG_H,zC*SG_H];}
 // стены
 for(const key of['left','right']){const s=sides[key],cl=s.sc.cls;
  if(cl==='wall'||cl==='houses'||cl==='storefront'||cl==='fence'||cl==='shutters'){
   const rr=s.rect,nv=rr.nv,nu=rr.nu;
   if(cl==='storefront'){ // низ (цоколь) — обычная текстура, верх (стекло с интерьером) — как есть (светится)
    const cut=Math.round(nv*.26),sub=(a,b)=>({d:rr.d.slice(a*nu*3,b*nu*3),ok:null,nu,nv:b-a,mean:rr.mean,frac:1}),Hs=(s.Ytop+1)*SG_H,L=(s.Z1-s.Z0)*SG_H;
    const lowR=sub(0,cut);let m=[0,0,0],n=nu*cut;for(let k=0;k<n;k++)for(let c=0;c<3;c++)m[c]+=lowR.d[k*3+c];lowR.mean=m.map(v=>v/n);
    s.texLow=sgTexture(lowR,{w:256,h:32});s.texLow.size=[L,Hs*cut/nv];s.texLow.org=[s.Z0*SG_H,0];
    const hiR=sub(cut,nv);m=[0,0,0];n=nu*(nv-cut);for(let k=0;k<n;k++)for(let c=0;c<3;c++)m[c]+=hiR.d[k*3+c];hiR.mean=m.map(v=>v/n);
    s.texHi=sgTexture(hiR,{real:true,delight:false,w:256,h:128});s.texHi.size=[L,Hs*(nv-cut)/nv];s.texHi.org=[s.Z0*SG_H,Hs*cut/nv];s.baseH=Hs*cut/nv;
   }else{s.tex=sgTexture(rr,{w:256,h:128});s.tex.size=[(s.Z1-s.Z0)*SG_H,(s.Ytop+1)*SG_H];s.tex.org=[s.Z0*SG_H,0];}}
  delete s.rect;}
 // акценты
 let acc=sgAccents(I,C,vp,sec,spots,gw);
 const wallish=k=>['storefront','wall','houses','trees','fence','shutters'].includes(k.sc.cls);
 acc=acc.filter(a=>{const lim=Math.max(Wl,Wr)*SG_H+1.2;if(Math.abs(a.x)>lim||a.z>24)return false;if(a.kind==='sign'&&(a.y<1||a.y>4.2))return false;const s=a.x>0?sides.right:sides.left;if(wallish(s)&&Math.abs(a.x)>s.W-.5)return false;return true;}).slice(0,8);
 // граф
 const refI=NC.refFromImage?NC.refFromImage(src):null;
 const mk=(k)=>{const s=sides[k],sc=s.sc;return {cls:sc.cls,W:+s.W.toFixed(2),H:+sideTop(s.Ytop).toFixed(2),pitch:sc.pitch,items:sc.items,F:sc.F,sh:sc.sh,tex:!!(s.tex||s.texLow),glass:!!s.texHi};};
 const left=mk('left'),right=mk('right');
 const lampsM=lamps.map(l=>({a:l.a,x:+(l.X*SG_H).toFixed(2),z:+(l.Z*SG_H).toFixed(2),col:l.col.map(v=>+v.toFixed(3)),Y:+l.Y.toFixed(2)}));
 const rel=Math.min(rb.CR.s,rb.FR.s)>0?(rb.CR.s+rb.FR.s+rb.FL.s+rb.CL.s)/4:0;
 const conf=clamp(.5*vp0.conf+.3*clamp(rel*1.6,0,1)+.2*(Math.max(left.cls!=='wall'?1:.5,right.cls!=='wall'?1:.5)),0,1);
 const widths=(Wl+Wr)*SG_H,hcl=Hc;
 // (v55) пассаж: рольставни по бокам -> проход с поворотом (S-образный сдвиг), висячие лампы, трубы под потолком
 const shut=left.cls==='shutters'||right.cls==='shutters',okBend=['shutters','wall','open'];
 let bend=null;if(shut&&okBend.includes(left.cls)&&okBend.includes(right.cls)&&top.cls==='ceiling'){const dir=Wr>=Wl?1:-1;bend={dir,dx:+Math.min(3,Math.max(1.8,Math.max(Wl,Wr)*SG_H*.8)).toFixed(2)};}
 const bigL=lampsM.filter(l=>l.a>=.35*spMax),pend=top.cls==='ceiling'&&spMax>=30&&bigL.length>=1&&bigL.length<=2;

 const S={v:1,pm:gw.map(v=>+v.toFixed(4)),ok:conf>=.33&&widths>1.2&&widths<30,conf:+conf.toFixed(3),w:W,h:H,f,vp:{x:+vp.x.toFixed(1),y:+vp.y.toFixed(1),conf:vp0.conf},cam:{th:C.th,ps:C.ps},
  ang,layout:{Wl:+(Wl*SG_H).toFixed(2),Wr:+(Wr*SG_H).toFixed(2),Hc:hcl?+hcl.toFixed(2):null,Hl:+sideTop(Yl).toFixed(2),Hr:+sideTop(Yr).toFixed(2)},
  floor:{cls:floor.cls,F:floor.F,col:T.floor.mean},top:{cls:top.cls,F:top.F,H:hcl?+hcl.toFixed(2):null,col:T.ceil?T.ceil.mean:null},left,right,
  lamps:lampsM,lampRows:rows.map(v=>+(v*SG_H).toFixed(2)),lampPitch,bend,pend,pipes:top.cls==='ceiling'&&(shut||pend),spots:spots.length,accents:acc,planar,
  light:{col:lamps.length?[0,1,2].map(c=>+(lamps.reduce((a,l)=>a+l.col[c],0)/lamps.length).toFixed(3)):[1,.85,.6]},ref:refI,tex:T,texS:{left:sides.left.tex||sides.left.texLow||null,right:sides.right.tex||sides.right.texLow||null,glassL:sides.left.texHi||null,glassR:sides.right.texHi||null}};
 if(shut){S.layout.Wl=Math.max(S.layout.Wl,1.4);S.layout.Wr=Math.max(S.layout.Wr,1.4);}
 S.dbg={vp:vpr,rays:rb,Wr,Wl,Yr,Yl};
 // описание
 const nl=lamps.length,part=[];
 if(top.cls==='ceiling')part.push('навес');else if(top.cls==='canopy')part.push('кроны над головой');
 const sideRu=(k,nm)=>{const c=k.cls;if(c==='open')return null;return SG_RU.side[c]+' '+nm;};
 const pr=[sideRu(right,'справа'),sideRu(left,'слева')].filter(Boolean);part.push(...pr);if(!pr.length&&top.cls!=='ceiling')part.push('открытое пространство');
 part.push(refI?RF_RU[refI.tod]:'');
 if(top.cls==='ceiling'&&nl)part.push('лампы ×'+nl+(lampPitch?', шаг '+String(lampPitch.p).replace('.',',')+' м':''));
 part.push('пол: '+SG_RU.floor[floor.cls]);
 S.desc=part.filter(Boolean).join(', ');
 S.ms=Math.round(((typeof performance!=='undefined'?performance.now():Date.now())-T0)*10)/10;
 return S;};
NC._sg={sgPix,sgVP,sgRays,sgCam,sgSolveW,sgSolveY,sgSector,sgRect,sgSpots,sgPitch};
/* ---------- генератор по графу сцены (тайл ZP, детерминированно от сида) ---------- */
function a3pitch(p,min,z0){ // шаг так, чтобы укладывался целое число раз в тайл
 p=Math.max(min,p||min);const n=Math.max(1,Math.round(ZP/p)),pp=ZP/n;return {p:pp,n,z0:((z0||0)%pp+pp)%pp};}
const a3alb=(c,k)=>{const m=(c[0]+c[1]+c[2])/3||.1;return [0,1,2].map(i=>(m+(c[i]-m)*.45)*k);}; // цвет плоскости: наполовину сняли оттенок освещения фото
function a3photo(K,R,S){
 const sc=S.scene,L=sc.layout,Wl=L.Wl,Wr=L.Wr,top=sc.top.cls,Hc=top==='ceiling'?(L.Hc||3):0,lc=sc.light.col,hz=ZP;
 const ceil=top==='ceiling',Hl=ceil?Hc:L.Hl,Hr=ceil?Hc:L.Hr,jit=(a)=>1+(R()-.5)*a;
 const fcol=a3alb(sc.floor.col,1.5),ccol=sc.top.col?a3alb(sc.top.col,1.5):[.3,.3,.3];
 const bd=sc.bend,jr=bd?bd.dx:0,sm01=(a,b,z)=>{const t=Math.min(1,Math.max(0,(z-a)/(b-a)));return t*t*(3-2*t);},jx=(z)=>a3jog(bd,z); // (v55) S-поворот прохода: сдвиг на dx в z=6..12 и назад в 26..32 (тайл замкнут)
 // свет ламп: точечные источники по ряду(ам) и шагу из фото
 if(ceil&&sc.pend){ // висячие лампы: кабель + купол, первая — там, где она на фото
  const l0=sc.lamps.slice().sort((a,b)=>b.a-a.a)[0],lp=a3pitch(9,6,l0?l0.z:3),x0l=l0?l0.x:0,drop=Math.min(.7,Math.max(.35,Hc*.12));
  for(let k=0;k<lp.n;k++){const zz=(lp.z0+k*lp.p)%hz,xx=(k?x0l*.4*(R()-.5)*2:x0l)+jx(zz),Y=Hc-drop,dd=k>0&&R()<.2;
   K.light(xx,Y-.2,zz,lc,dd?.4:3.2,12,16);K.surf(SF.metal);K.cyl([xx,Y+.2,zz],[xx,Hc,zz],.012,.012,6,[.04,.04,.04],SF.metal,true);K.surf(0);
   K.lathe(xx,Y,zz,[[.2,.05],[.12,.12],[.02,.3],[-.1,.34]],14,[.09,.1,.09],0);
   K.lathe(xx,Y,zz,[[-.1,.34],[-.12,.3],[-.13,.0]],14,dd?[.2,.2,.2]:mul(lc,3),dd?0:4);
   if(!dd)K.lcone(xx,Y-.1,zz,.3,1.7,Hc*.75,mul(lc,.035),14);}}
 else if(ceil){const rows=sc.lampRows.length?sc.lampRows:[0],lp=a3pitch(sc.lampPitch?sc.lampPitch.p:3,1.6,sc.lampPitch?sc.lampPitch.z0:1),zs=[];
  for(let k=0;k<lp.n;k++)zs.push(lp.z0+k*lp.p);
  const dead=Math.floor(R()*zs.length*rows.length);let q=0;
  for(const x of rows)for(const z of zs){const dd=(q++===dead)&&R()<.5,xx=x+(R()-.5)*.08,zz=(z+(R()-.5)*.12*lp.p+hz)%hz,Y=Hc-.04;
   K.light(xx,Hc-.45,zz,lc,dd?.2:2.3,10,17);
   K.surf(0);K.lathe(xx,Y,zz,[[0,.0],[0,.15],[-.045,.14],[-.06,.0]],12,dd?[.2,.2,.2]:mul(lc,2.6),dd?0:4);
   K.lathe(xx,Hc-.055,zz,[[0,.2],[0,.205],[.02,.205],[.02,.2]],14,[.09,.08,.07],0);
   if(!dd)K.lcone(xx,Y,zz,.14,1.3,Hc*.7,mul(lc,.02),12);}}
 // пол
 K.surf(0);K.sub(0);const x0=-Wl,x1=Wr;
 K.grid(x0-jr,x1+jr,0,hz,1.1,1.0,()=>0,(x,z)=>mul(fcol,.9+R()*.2),50);
 const lo=Hl>0&&sc.left.cls!=='open'&&sc.left.cls!=='columns'&&sc.left.cls!=='trees'&&sc.left.cls!=='fence',ro=sc.right.cls!=='open'&&sc.right.cls!=='columns'&&sc.right.cls!=='trees'&&sc.right.cls!=='fence';
 if(!lo)K.grid(x0-14,x0,0,hz,2,2,()=>-.01,(x,z)=>mul(fcol,.55*(.8+R()*.4)),50);
 if(!ro)K.grid(x1,x1+14,0,hz,2,2,()=>-.01,(x,z)=>mul(fcol,.55*(.8+R()*.4)),50);
 if(sc.floor.cls==='grass'){a3tufts(K,R,x0-6,x1+6,0,hz,380,[.12,.2,.08],.55);}
 // потолок
 if(ceil&&sc.pipes){ // трубы/короба/кабели под потолком
  K.surf(SF.metal);const pc=mul(ccol,.55),px=[-Wl*.45,Wr*.2,Wr*.62];
  for(let q=0;q<px.length;q++)for(let z=0;z<hz;z+=3)K.cyl([px[q]+jx(z),Hc-.3-q*.05,z],[px[q]+jx(z+3),Hc-.3-q*.05,z+3.02],.07+.03*q,.07+.03*q,8,mul(pc,.8+q*.15),SF.metal,true);
  for(let z=0;z<hz;z+=8)K.box(-Wl*.1+jx(z+4),Hc-.55,z+4,.5,.4,8,mul(ccol,.5),SF.metal);K.surf(0);
  for(let z=0;z<hz-6;z+=6){const xa=-Wl*.7+R()*(Wl+Wr)*.7;K.cat([xa+jx(z),Hc-.12,z],[xa+.3+jx(z+6),Hc-.12,z+6],.14,5,.022,[.03,.03,.03],0);}}
 if(ceil){K.grid(x0-jr,x1+jr,0,hz,1.1,1.0,()=>Hc,(x,z)=>mul(ccol,.9+R()*.2),51);
  // карнизы/балки по краю навеса
  K.surf(SF.conc);for(const sd of[-1,1]){const xe=sd>0?x1:x0;K.box(xe+sd*.05,Hc-.35,hz/2,.2,.35,hz,mul(ccol,.5),SF.conc);}K.surf(0);}
 // боковые плоскости
 const sideBuild=(sd,spec,W,H)=>{const xw=sd*W,key=sd>0?'R':'L',tex=sd>0?sc.texS.right:sc.texS.left,cl=spec.cls;
  const wallH=Math.max(2.2,Math.min(ceil?Hc:H,14));
  const sx=(z)=>xw+jx(z);
  const wallQ=(h0,h1,k,col)=>{for(let z=0;z<hz;z+=2)for(let y=h0;y<h1-1e-3;y+=1.2){const y2=Math.min(h1,y+1.2);K.quad([sx(z),y,z],[sx(z+2),y,z+2],[sx(z+2),y2,z+2],[sx(z),y2,z],col,k);}};
  if(cl==='open')return;
  if(cl==='columns'){const it=spec.items||{},pp=a3pitch(spec.pitch?spec.pitch.p:4,1.6,spec.pitch?spec.pitch.z0:2),w=Math.max(.3,Math.min(1.1,it.w||.5)),cc=mul(a3alb(it.col||[.3,.1,.08],3.2),1);
   for(let k=0;k<pp.n;k++){const z=(pp.z0+k*pp.p+hz)%hz,c2=mul(cc,jit(.12));K.surf(SF.conc);K.box(xw-sd*w*.5,0,z,w,wallH,w,c2,SF.conc);K.box(xw-sd*w*.5,0,z,w*1.18,.22,w*1.18,mul(c2,.8),SF.conc);K.box(xw-sd*w*.5,wallH-.25,z,w*1.1,.25,w*1.1,mul(c2,.9),SF.conc);}
   K.surf(0);if(ceil)K.box(xw-sd*.25,Hc-.5,hz/2,.5,.5,hz,mul(ccol,.45),SF.conc);return;}
  if(cl==='trees'){const pp=a3pitch(spec.pitch?spec.pitch.p:5,3,0),gc=[.08,.18,.07];for(let k=0;k<pp.n;k++)a3tree(K,R,xw+sd*(.6+R()*.8),(pp.z0+k*pp.p+R()*1.2)%hz,5+R()*3,mul(gc,.8+R()*.5));return;}
  if(cl==='fence'){const pp=a3pitch(spec.pitch?spec.pitch.p:1.2,.7,0);K.surf(SF.metal);for(let k=0;k<pp.n;k++)K.beam([xw,0,(pp.z0+k*pp.p)%hz],[xw,1.7,(pp.z0+k*pp.p)%hz],.07,[.1,.1,.11]);for(const y of[.4,1.6])K.box(xw,y,hz/2,.05,.05,hz,[.12,.12,.13],SF.metal);K.surf(0);return;}
  const wm=tex?tex.mean:[.3,.3,.3],wcol=a3alb(wm,1.9);
  const k=sd>0?53:52;
  if(cl==='shutters'){ // рольставни: полосы-ламели 6 см, стойки по шагу, короб рулона сверху, цоколь; при S-повороте стена идёт наклонно
   const wh=Math.max(2.2,Math.min(Hc||3,3.2))-.4,gm=(wcol[0]+wcol[1]+wcol[2])/3,bc=mul(wcol.map((v,i)=>gm*.55+v*.25+fcol[i]*.2*gm/Math.max(.02,(fcol[0]+fcol[1]+fcol[2])/3)),1.1);K.surf(SF.metal);
   const zq=.5; // шаг по z ≤ .5 м: иначе в карте занятости маршрута остаются «дыры» между вершинами и путь уходит за стену
   for(let z=0;z<hz;z+=zq)for(let y=.12,q=0;y<wh;y+=.08,q++)K.quad([sx(z),y,z],[sx(z+zq),y,z+zq],[sx(z+zq),y+.08,z+zq],[sx(z),y+.08,z],mul(bc,q&1?.58:1.05),SF.metal);
   K.surf(SF.conc);for(let z=0;z<hz;z+=zq){K.quad([sx(z),0,z],[sx(z+zq),0,z+zq],[sx(z+zq),.12,z+zq],[sx(z),.12,z],mul(wcol,.5),SF.conc);K.quad([sx(z),wh,z],[sx(z+zq),wh,z+zq],[sx(z+zq),(Hc||3.2),z+zq],[sx(z),(Hc||3.2),z],mul(wcol,.75),SF.conc);}
   for(let z=0;z<hz;z+=zq){const xb=-sd*.35;K.quad([sx(z)-xb,.5,z],[sx(z+zq)-xb,.5,z+zq],[sx(z+zq)-xb,2.05,z+zq],[sx(z)-xb,2.05,z],[.02,.02,.02],SF.conc);} // тыльная стенка: маршрут не должен уходить «за» здание
   const pp=a3pitch(2.6+R()*.8,2.2,R()*2);
   for(let q=0;q<pp.n;q++){const z=(pp.z0+q*pp.p)%hz;K.box(sx(z)+sd*-.0,0,z,.2,wh+.12,.26,mul(wcol,.8),SF.conc);K.box(sx(z)-sd*.1,wh-.1,z+pp.p*.5,.34,.4,pp.p*.92,mul(wcol,.65),SF.conc);}
   K.surf(0);if(R()<1){const z=(pp.z0+pp.p*(1+Math.floor(R()*(pp.n-1)))+pp.p*.5)%hz;K.light(sx(z)-sd*.4,2.1,z,mul(lc,.9),1.1,6,8);}
   return;}
  if(cl==='storefront'){const gl=sd>0?sc.texS.glassR:sc.texS.glassL,bh=(sd>0?sc.texS.right:sc.texS.left)?(sd>0?sc.texS.right.size[1]:sc.texS.left.size[1]):.9,pm=a3pitch(Math.max(.9,spec.pitch?spec.pitch.p:1.4)*(spec.pitch&&spec.pitch.p<.9?2:1),.9,spec.pitch?spec.pitch.z0:0),gtop=wallH;
   // цоколь с текстурой
   wallQ(0,bh,k,a3alb((sd>0?sc.texS.right:sc.texS.left).mean,1.9));
   // стекло с интерьером (светится), чуть вглубь за рамой
   const xg=xw+sd*.5;for(let z=0;z<hz;z+=3)K.quad([xg,bh,z],[xg,bh,z+3],[xg,gtop,z+3],[xg,gtop,z],mul([1,1,1],1.25),54);
   // рамы: стойки по шагу, ригели, карниз; двери через 3-4 шага
   K.surf(SF.metal);const fc=[.2,.19,.17];
   for(let q=0;q<pm.n;q++){const z=(pm.z0+q*pm.p)%hz;K.box(xw+sd*.14,bh,z,.2,gtop-bh,.06,fc,SF.metal);}
   for(const y of[bh,(bh+gtop)*.55,gtop-.12])K.box(xw+sd*.14,y,hz/2,.2,.06,hz,fc,SF.metal);
   K.surf(0);K.box(xw+sd*.3,gtop,hz/2,.7,.24,hz,mul(ccol,.5),SF.conc);
   // выступы цоколя и подоконник
   K.surf(SF.conc);K.box(xw+sd*.1,bh-.06,hz/2,.35,.1,hz,[.3,.28,.25],SF.conc);K.surf(0);
   // двери (тёмные ниши)
   for(let q=1;q<pm.n;q+=Math.max(3,Math.round(7/pm.p))){const z=(pm.z0+q*pm.p+pm.p/2)%hz;K.box(xw+sd*.2,0,z,.3,2.1,Math.min(1.8,pm.p*1.4),[.08,.08,.09],SF.metal);}
   // свет из витрин на тротуар
   for(let z=1;z<hz;z+=4)K.light(xw-sd*.35,1.5,z,mul(lc,.95),.9,9,10);
   return;}
  wallQ(0,wallH,k,wcol);K.surf(SF.conc);K.box(xw+sd*.08,wallH-.2,hz/2,.35,.25,hz,mul(a3alb(sc.floor.col,1.2),.9),SF.conc);K.surf(0);
  if(cl==='houses'){const pp=a3pitch(spec.pitch?spec.pitch.p:3,1.8,0);a3windows(K,R,xw,-sd,.4,hz-.4,1.2,wallH-.5,{lit:.35,litc:mul(lc,1.7),dark:[.03,.035,.05],sill:[.3,.28,.25],cw:1.0,ch:1.4,sx:pp.p,sy:2.9});}
  };
 sideBuild(-1,sc.left,Wl,Hl);sideBuild(1,sc.right,Wr,Hr);
 // (v55) угловой киоск с рольставней (в пассаже на повороте): коробка с полосатой лицевой стороной, лампа-вывеска над ставней
 if(bd&&(sc.right.cls==='shutters'||sc.left.cls==='shutters')){const sd=bd.dir,xk=sd*Math.max(1.2,(sd>0?Wr:Wl)-.9),zk=4.6+R()*.8,wk=2.2,dk=2.6,hk=Math.min(Hc||3.2,3.2)-.25,kc=mul(a3alb(sc.floor.col,1.6),.9);
  K.surf(SF.conc);K.box(xk,0,zk+dk*.5,wk,hk,dk,mul(kc,.8),SF.conc);K.surf(SF.metal);
  for(let y=.12,q=0;y<hk-.45;y+=.06,q++)K.quad([xk-wk*.45,y,zk-.01],[xk+wk*.45,y,zk-.01],[xk+wk*.45,y+.06,zk-.01],[xk-wk*.45,y+.06,zk-.01],mul(kc,q&1?.6:1.1),SF.metal);
  K.surf(0);K.box(xk,hk-.4,zk-.1,wk*.5,.2,.1,mul(lc,1.15),0,0);K.light(xk,hk-.5,zk-.6,mul(lc,.95),1.4,6,9);}
 // акценты
 for(const a of sc.accents){const z=((a.z%hz)+hz)%hz,c=mul(a3alb(a.col,3.2),1);
  if(a.kind==='sign'){const x=a.x,py=Math.max(1.6,a.y);K.surf(SF.metal);K.cyl([x,0,z],[x,py+.45,z],.035,.035,8,[.28,.28,.3],SF.metal,true);K.surf(SF.conc);K.box(x,0,z,.45,.16,.45,[.5,.46,.4],SF.conc);K.surf(SF.paint);K.cyl([x,py,z-.03],[x,py,z+.03],.42,.42,8,c,SF.paint,true);K.surf(0);}
  else if(a.kind==='bollard'){K.surf(SF.paint);K.cyl([a.x,0,z],[a.x,Math.max(.5,Math.min(1.2,a.h)),z],Math.max(.07,Math.min(.18,a.w/2)),Math.max(.07,Math.min(.18,a.w/2)),8,mul(c,jit(.2)),SF.paint,true);K.surf(0);}
  else{K.surf(SF.metal);K.box(a.x,0,z,Math.min(2.2,a.w),Math.min(1.6,Math.max(.5,a.h)),Math.min(1.6,a.w),mul(c,.9),SF.metal);K.surf(0);}}
 // болларды вдоль колонн, если на фото они были (ряд из разных мест тайла)
 const bol=sc.accents.filter(a=>a.kind==='bollard');if(bol.length&&sc.left.cls==='columns'){const b=bol[0],c=mul(a3alb(b.col,3.2),1);K.surf(SF.paint);for(let k=0;k<4;k++){const z=R()*hz,x=-Wl+.35+R()*.4;K.cyl([x,0,z],[x,.9,z],.09,.09,8,mul(c,jit(.2)),SF.paint,true);}K.surf(0);}
 // мусор на полу — вариативность по сиду
 a3scatter(K,R,70,x0+.2,x1-.2,0,hz,.03,.09,mul(fcol,.6),SF.stone,0);
 for(let i=0;i<5;i++){const z=(bd?5:0)+R()*(hz-(bd?5:0)),sd=R()<.5?-1:1;K.box(sd*(sd>0?Wr:Wl)*.82,0,z,.4+R()*.5,.2+R()*.5,.4+R()*.4,mul(fcol,.55+R()*.4),SF.conc,R()*3);}
}
/* ---------- текстуры в слоты шейдера: F,C,L,R,G ---------- */
function a3texSlots(sc){
 const def=()=>{const cv=document.createElement('canvas');cv.width=cv.height=4;const g=cv.getContext('2d');g.fillStyle='rgb(128,128,128)';g.fillRect(0,0,4,4);return {cv,size:[1,1],org:[0,0]};};
 const T=sc.tex,ts=sc.texS,slot=(t)=>t?{cv:t.cv,size:t.size,off:[-(t.org?t.org[0]:0)/t.size[0],-(t.org?t.org[1]:0)/t.size[1]]}:Object.assign(def(),{off:[0,0]});
 return {F:slot(T.floor),C:slot(T.ceil),L:slot(ts.left),R:slot(ts.right),G:slot(ts.glassR||ts.glassL)};}
function a3ptex(gl,pm,A,S,lp){
 const u=n=>gl.getUniformLocation(pm,n),sc=S.scene;if(!sc||!sc.texA){gl.uniform1f(u('ptex'),0);return;}
 if(!A.texGL){A.texGL={};const ext=gl.getExtension('EXT_texture_filter_anisotropic');
  for(const k of['F','C','L','R','G']){const t=sc.texA[k],tx=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tx);gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,false);
   gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,t.cv);gl.generateMipmap(gl.TEXTURE_2D);
   gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
   gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.MIRRORED_REPEAT);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.MIRRORED_REPEAT);
   if(ext)gl.texParameterf(gl.TEXTURE_2D,ext.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(8,gl.getParameter(ext.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));A.texGL[k]=tx;}}
 ['F','C','L','R','G'].forEach((k,i)=>{gl.activeTexture(gl.TEXTURE0+i);gl.bindTexture(gl.TEXTURE_2D,A.texGL[k]);gl.uniform1i(u('t'+k),i);const t=sc.texA[k];gl.uniform4f(u('ts'+k),t.size[0],t.size[1],t.off[0],t.off[1]);});
 gl.activeTexture(gl.TEXTURE0);gl.uniform1f(u('ptex'),1);gl.uniform1f(u('pulse'),lp);}
function sgStubEv(seed){const kick=[],snare=[],hat=[];for(let i=0;i<60;i++){kick.push([i*.5,1]);if(i%2)snare.push([i*.5,.9]);hat.push([i*.25,.5]);}
 return {dur:40,bpm:120,seed:seed||7,kick,snare,hat,b808:[],fx:[],lead:[],sections:[{name:'verse',t0:0,t1:20},{name:'hook',t0:20,t1:40}],palette:{profile:'experimental'}};}
// кадр «с точки фото»: та же поза/оптика, что у снимка; возвращает 2D-канвас кадра после грейда (без чёрных полей) и план
NC.sceneFrame=function(scene,o){
 o=o||{};const res=o.res||2,ww=Math.round(scene.w*res),hh=Math.round(scene.h*res);
 const ev=o.ev||sgStubEv(o.seed),P=NC.plan({ev,seed:o.seed||'sg',counter:0,L:15,mode:'atmo',style:'low',edit:'long',ov:false,place:'photo',ref:Object.assign({},scene.ref,{scene})});
 const A=P.atmo;A.ww=ww;A.hh=hh;if(o.pose!=='walk'){const C=sgCam([scene.vp.x,scene.vp.y],scene.f,scene.w,scene.h);
  A.camO={at:[o.x||0,SG_H,o.z||0],dir:C.F,right:C.r,up:C.u,fx:scene.f/(scene.w/2),fy:scene.f/(scene.h/2)};}
 NC.frame(P,o.t===undefined?2.5:o.t);return {cv:A.cv,P,w:ww,h:hh};};
// калибровка экспозиции/оттенка по среднему цвету снимка (один раз при разборе): ex и tint грейда
NC.sceneCalibrate=function(scene,o){
 o=o||{};const mean=(cv)=>{const g=cv.getContext('2d',{willReadFrequently:true}),d=g.getImageData(0,0,cv.width,cv.height).data;let r=0,gg=0,b=0,n=cv.width*cv.height;for(let i=0;i<n;i++){r+=d[i*4];gg+=d[i*4+1];b+=d[i*4+2];}return [r/n/255,gg/n/255,b/n/255];};
 const ly=c=>.2126*c[0]+.7152*c[1]+.0722*c[2],pm=scene.pm;let cal={exMul:1,tintMul:[1,1,1],de:undefined};scene.cal=null;
 for(let it=0;it<3;it++){scene.cal=cal;const fr=NC.sceneFrame(scene,{res:1,seed:o.seed||'cal'}),m=mean(fr.cv);
  if(it===0||it===1){const k=clamp(Math.pow(ly(pm)/Math.max(.004,ly(m)),it?.5:.7),.35,3);cal={exMul:cal.exMul*k,tintMul:cal.tintMul,de:cal.de};}
  else{cal={exMul:cal.exMul,tintMul:[0,1,2].map(i=>clamp(cal.tintMul[i]*pm[i]/Math.max(.004,m[i])*(ly(m)/Math.max(.004,ly(pm))>1?1:1),.5,2.2)),de:cal.de};}
  scene.cal=cal;scene.calInfo={ex:+cal.exMul.toFixed(3),tint:cal.tintMul.map(v=>+v.toFixed(3)),mean:m.map(v=>+v.toFixed(3)),photo:pm.map(v=>+v.toFixed(3))};}
 return scene.cal;};
// тестовый рендер готовой локации в портретном кадре «как с телефона»: pose {x,z,yaw,pitch}
NC.locFrame=function(name,o){
 o=o||{};const ww=o.w||288,hh=o.h||512,ev=sgStubEv(o.seed),P=NC.plan({ev,seed:o.seed||'lf',counter:0,L:15,mode:'atmo',style:'low',edit:'long',ov:false,place:name});
 const A=P.atmo;A.ww=ww;A.hh=hh;const f=(o.f||.8)*Math.max(ww,hh),yaw=o.yaw||0,pit=o.pitch||0,cp=Math.cos(pit),dir=[Math.sin(yaw)*cp,Math.sin(pit),Math.cos(yaw)*cp],hl=Math.hypot(dir[0],dir[2]),r=[dir[2]/hl,0,-dir[0]/hl],
  u=[dir[1]*r[2]-dir[2]*r[1],dir[2]*r[0]-dir[0]*r[2],dir[0]*r[1]-dir[1]*r[0]];
 A.camO={at:[o.x||0,o.y||LOCH[name]||1.6,o.z||0],dir,right:r,up:u,fx:f/(ww/2),fy:f/(hh/2)};NC.frame(P,o.t===undefined?2.5:o.t);return {cv:A.cv,P};};
/*SG-END*/
/* ---------- план ---------- */
function atmoPlan(o,ev,W,L,baseSeed,hist){
 const rs0=rng(hash(baseSeed+'@atmo')),recent=(hist||[]).slice(-3).map(h=>String(h).split('|')[0]);
 const ch=soundChar(ev);let name=null,seed=null;
 const pool=ch.aggr?POOL_AGGR:ch.calm?POOL_CALM:Object.fromEntries(ALOCS.map(x=>[x,1])),pk=Object.keys(pool),pw=pk.reduce((q,x)=>q+pool[x],0);
 for(let a=0;a<40;a++){const r=rng(hash(baseSeed+'@loc'+a));let u=r()*pw,pick=pk[pk.length-1];for(const x of pk){u-=pool[x];if(u<0){pick=x;break;}}seed=hash(baseSeed+':'+a);name=pick;if(!recent.includes(pick)||pk.length<=2)break;}
 if(o.place&&(ALOCS.includes(o.place)||o.place==='photo'))name=o.place;else if(o.ref&&o.ref.scene&&o.ref.scene.ok&&o.scene!==false)name='photo';else if(o.ref&&o.ref.loc&&ALOCS.includes(o.ref.loc))name=o.ref.loc;
 if(name==='photo'&&!(o.ref&&o.ref.scene&&o.ref.scene.ok))name='street';
 const rs=rng(hash(baseSeed+'@scene'+name)),tods=LOCTOD[name],tgt=clamp(.78-.6*ch.dark-.2*ch.en+.25*ch.bright*(1-ch.dark)+(rs()-.5)*.25,0,1);
 const tgt2=ch.aggr?tgt*.45:tgt,todName=tods.slice().sort((x,y)=>Math.abs(TODB[x]-tgt2)-Math.abs(TODB[y]-tgt2))[0],asp=o.sq?'11':'169';
 const S={name,seed,tod:TOD[todName],todName,gr:LOCGR[name],sunX:(rs()-.5)*.5,sunH:.0+rs()*.1,rv:rs(),
  hook:'none',ext:name==='dock'?Math.max(0,(L-15))*1.9:0};
 if(o.ref&&o.ref.tods){const Rf=o.ref;S.tod=Object.assign({},TOD[Rf.tod],Rf.tods);S.todName=Rf.tod;S.gr=Rf.grade;S.fogMul=Rf.fogMul;S.ref=Rf;}
 if(name==='photo'){S.scene=o.ref.scene;S.scene.texA=S.scene.texA||a3texSlots(S.scene);if(S.scene.cal)S.gr=Object.assign({},S.gr,{ex:S.gr.ex*S.scene.cal.exMul,tint:S.gr.tint.map((v,i)=>v*S.scene.cal.tintMul[i]),de:S.scene.cal.de!==undefined?S.scene.cal.de:S.gr.de});}
 const rz=o.res>1?Math.min(3,o.res):1,ww=Math.round(360*rz),hh=asp==='43'?Math.round(270*rz):asp==='169'?Math.round(203*rz):ww; // res/sq — только для обложки из кадра (v47)
 const L_=L,hookT=W.h0-W.w0,mode=o.edit==='beat'?'beat':'long';
 const kick=(ev.kick||[]).map(x=>[x[0]-W.w0,x[1]]).filter(x=>x[0]>0&&x[0]<L_),snare=(ev.snare||[]).map(x=>[x[0]-W.w0,x[1]]).filter(x=>x[0]>0&&x[0]<L_);
 const endT=L_>=12?L_-2.2:L_,cuts=[0];
 const rc=rng(hash(baseSeed+'@cuts'));
 if(mode==='beat'){const hits=kick.concat(snare).sort((a,b)=>a[0]-b[0]);let last=0;for(const h of hits){if(h[0]<.8||h[0]>endT-.3)continue;const inHook=h[0]>=hookT&&h[0]<hookT+5,gap=inHook?.32:(ch.aggr?.45:.58);if(h[0]-last>=gap&&rc()<(inHook?.8:.6)){cuts.push(h[0]);last=h[0];}}
  }
 else{ // один план: 1–2 мотивированные смены, обязательно на хук
  /* один непрерывный проход: без склеек */}
 const shots=[];for(let i=0;i<cuts.length;i++){const a=cuts[i],b=i+1<cuts.length?cuts[i+1]:L_,r=rng(hash(baseSeed+'@shot'+i));
  shots.push({a,b,zoff:i?r()*ZP:0,z0:0,vk:(.7+r()*.6)*(mode==='beat'?.8:1),x0:name==='street'?(r()<.5?-1:1)*(3.7+r()*.7):name==='yard'?(r()-.5)*5:name==='bus'?.45:name==='rails'||name==='dock'?0:(r()-.5)*(name==='field'?1.2:1),yaw:name==='rails'?(r()<.5?-1:1)*(1.0+r()*.45):name==='bus'?(r()<.5?-1:1)*(1.15+r()*.3):(r()-.5)*(i===0?.14:.5),ph:r()*6.28,hy:.6+r()*.1,h:LOCH[name],zoom:1});}
 const wr=rng(hash(baseSeed+'@walk')),bpmW=ev.bpm||120;
 const walk={v0:1.3+.5*ch.en+(wr()-.5)*.1,stepHz:bpmW/60/(bpmW>105?2:1),zs:name==='dock'?2:wr()*ZP,yph:wr()*6.28,yph2:wr()*6.28,lper:7+wr()*4};
 const fpsOn=o.cam==='fps'&&!(name==='bus'),er=rng(hash(baseSeed+'@eye'));
 return {S,ww,hh,asp,mode,cuts,shots,kick,snare,hookT,endT,hist:name,ch,spd:ch.speed,walk,fov:fpsOn?1.0:.84,fpsCfg:fpsOn?{seed:baseSeed,hand:o.hand==='phone'?'phone':o.hand==='none'?'none':'torch',xh:!!o.xhair,nolight:!!o.noLight,eye:+(1.6+.1*er()).toFixed(3)}:null};
}
const SC_K=9,SC_M=.30,SC_0=1/(1+Math.exp(SC_K*SC_M)),SC_1=1/(1+Math.exp(-SC_K*(1-SC_M)));
function SC(x,gk){x=(x-.02)/.98;if(x<=0)return 0;x*=gk||1.12;const q=1/(1+Math.exp(-SC_K*(x-SC_M)));return clamp((q-SC_0)/(SC_1-SC_0),0,1);} // крутая S-кривая: глубокий чёрный, яркие источники
function atmoFrame(P,t){
 const A=P.atmo,W=A.ww,H=A.hh,pix=P.pixel,sw=pix?W/2:W,sh2=pix?H/2:H;
 if(!A.cv){A.cv=document.createElement('canvas');A.cv.width=sw;A.cv.height=sh2;A.g=A.cv.getContext('2d',{willReadFrequently:true});A.cv2=document.createElement('canvas');A.cv2.width=sw;A.cv2.height=sh2;A.g2=A.cv2.getContext('2d');A.bl=document.createElement('canvas');A.bl.width=45;A.bl.height=Math.round(45*H/W);A.blg=A.bl.getContext('2d');}
 const g=A.g,w=sw,h=sh2,k=envHits(P.kick,t,.09,.3),b=bassGate(P.b808,t);
 // нарезка: найти шот; фаза внутри
 let sh=A.shots[0];for(const s of A.shots)if(t>=s.a)sh=s;
 const Sy={k:clamp(k,0,1.2),lampK:1,dark:0};{const dh=t-P.hookT;if(dh>=0&&dh<1.2)Sy.lampK=1+.2*Math.exp(-dh/.8);}
 // свет мигает на fx tape/gate (мягко, без глитчей): короткое «подмаргивание» ламп
 for(const f of P.fxList){const dt=t-f.t;if(dt>=0&&dt<.35&&(f.type==='tape'||f.type==='tapestop'||FXG.has(f.type))){Sy.lampK=1-.5*Math.sin(Math.PI*dt/.35);}}
 atmoScene(P,sh,t,g,w,h,Sy);
 // блум
 
 // грейд: экспозиция, филмик, десатурация, тинт, виньетка, зерно
 const id=g.getImageData(0,0,w,h),d=id.data,G=A.S.gr,dk=1-Math.exp(-(t-sh.a)/.25*0),flash=0;
 const sgk=.98+.55*(1-(TODB[A.S.todName]??.5)),fi=Math.floor(t*24),BLa=blendAt(P,t).amt,ex=G.ex*(1+flash)*(1-(A.S.name==='photo'?.04:.12)*b)*(1+.25*BLa),de=G.de*(1-.9*BLa),tn=BLa>0?G.tint.map(v=>1+(v-1)*(1-BLa)):G.tint;
 for(let y=0;y<h;y++){const vy=(y/h-.5);for(let x=0;x<w;x++){const i=(y*w+x)*4,vx=(x/w-.5),vg=1-.55*(vx*vx*1.1+vy*vy*1.3);
  let r=d[i]/255*ex,gg=d[i+1]/255*ex,bb=d[i+2]/255*ex;
  r=SC(r*(1+r/2.8)/(1+r),sgk);gg=SC(gg*(1+gg/2.8)/(1+gg),sgk);bb=SC(bb*(1+bb/2.8)/(1+bb),sgk);
  const l=.3*r+.59*gg+.11*bb;r=l+(r-l)*(1-de);gg=l+(gg-l)*(1-de);bb=l+(bb-l)*(1-de);
  const n=(((Math.imul(x,73856093)^Math.imul(y,19349663)^Math.imul(fi,83492791))>>>8)&255)/255-.5;
  const gn=0*n;d[i]=clamp((r*tn[0]*vg+gn)*255,0,255);d[i+1]=clamp((gg*tn[1]*vg+gn)*255,0,255);d[i+2]=clamp((bb*tn[2]*vg+gn)*255,0,255);}}
 g.putImageData(id,0,0);
 if(A.fpsCfg&&A.fpsCfg.xh){g.fillStyle='rgba(235,235,235,.75)';const cx0=Math.round(w/2),cy0=Math.round(h/2);g.fillRect(cx0-4,cy0,3,1);g.fillRect(cx0+2,cy0,3,1);g.fillRect(cx0,cy0-4,1,3);g.fillRect(cx0,cy0+2,1,3);}
 // в вертикальный кадр: чёрные поля, окно по центру; камера «дышит» ±1 px
 fx.fillStyle='#000';fx.fillRect(0,0,FW,FH);const WH=Math.round(FW*H/W),y0=Math.round((FH-WH)/2),fade=1-sstep(P.atmo.endT-.3,P.atmo.endT+.2,t);
 fx.imageSmoothingEnabled=!pix?true:false;fx.globalAlpha=fade;fx.drawImage(A.cv,0,y0,FW,WH);fx.globalAlpha=1;
 const fi2=1-sstep(0,.3,t);if(fi2>0){fx.fillStyle='rgba(0,0,0,'+fi2+')';fx.fillRect(0,y0,FW,WH);}
 // титульная карточка: мелкий серифом на чёрном в конце
 if(P.ov&&P.ov.on&&P.title&&t>=P.atmo.endT&&P.atmo.endT<P.L){const a=sstep(P.atmo.endT+.2,P.atmo.endT+.8,t)*(1-sstep(P.L-.35,P.L,t));pxText(P.title.toUpperCase(),'bold 9px Georgia,"Times New Roman",serif',9,3,0,FH/2,a*.85,3);}
 return F;
}


function atmoTop(o){
 const ev=o.ev||{},Lreq=[15,30,60].includes(o.L)?o.L:15,W=pickWindow(ev,Lreq),L=Math.round(W.L*FPS)/FPS;
 const baseSeed=String(o.seed??ev.seed??'x')+'#'+(o.counter|0),hist=(o.hist||[]).slice(-24);
 const A=atmoPlan(o,ev,W,L,baseSeed,hist);
 const sh=(x)=>(x||[]).map(y=>{const z=y.slice();z[0]-=W.w0;return z;}).filter(y=>y[0]>-2.5&&y[0]<L+.5);
 const fxList=(ev.fx||[]).map(f=>({t:f.t-W.w0,type:f.type})).filter(f=>f.t>-1&&f.t<L).sort((x,y)=>x.t-y.t);
 const S=A.S,pal=[S.tod.top,S.tod.hor,S.tod.ground,S.tod.lamp].map(c=>c.map(v=>v|0));
 A.blend=blendPlan(o,A.hookT,L,fxList,ev.bpm||120,baseSeed);
 const P={mode:'atmo',atmo:A,baseSeed,L,w0:W.w0,hookT:A.hookT,PI:0,pixel:o.style==='pix'?1:0,style:o.style==='pix'?'pix':'low',shots:A.shots,acts:[],light:pal[3],
  bpm:ev.bpm||120,title:(o.title||'').slice(0,40),photo:null,fxList,tries:1,sig:S.name+'|'+S.seed,
  kick:sh(ev.kick),snare:sh(ev.snare),hat:sh(ev.hat),b808:sh(ev.b808),noEv:!(ev.kick&&ev.kick.length),
  ov:{on:o.ov!==false},
  info:{mode:'atmo',world:ALOC_RU[S.name],loc:ALOC_ID[S.name],place:S.name,tod:S.todName,aspect:A.asp==='43'?'4:3':A.asp==='169'?'16:9':'1:1',fov:+(2*Math.atan(1/A.fov)*180/Math.PI).toFixed(1),edit:A.mode,cuts:A.cuts.length,hook:S.hook,
   palette:pal,ref:S.ref?{loc:S.ref.loc,conf:S.ref.conf,tod:S.ref.tod,fog:S.ref.fog,desc:S.ref.desc,h:S.ref.h}:null,scene:S.scene?{desc:S.scene.desc,conf:S.scene.conf,floor:S.scene.floor.cls,top:S.scene.top.cls,left:S.scene.left.cls,right:S.scene.right.cls,lamps:S.scene.lamps.length,lampPitch:S.scene.lampPitch?S.scene.lampPitch.p:null}:null,style:o.style==='pix'?'pixel':'soft',shots:A.shots.length,tries:1,w0:W.w0,hookT:A.hookT,title:!!(o.title)}};
 P.info.cam=A.fpsCfg?'fps':'smooth';if(A.fpsCfg){P.info.hand=A.fpsCfg.hand;P.info.eye=A.fpsCfg.eye;}
 window.NC_LAST={pal,world:P.info.world,loc:ALOC_COVER[S.name],seed:baseSeed};
 return P;
}

/* ---------- (v55) «Живое фото → проход»: 2–3 с живое фото (глубина DAV2), затем кроссфейд по глубине в процедурный мир по той же картинке; дальше игрок идёт вглубь ---------- */
const P2W={T0:2.6,T:1.0};
function p2wPlan(o){
 const lv=o.live;if(!lv||!NC.live)throw new Error('нужен prepare()');
 const sc=o.ref&&o.ref.scene&&o.ref.scene.ok?o.ref.scene:null;
 const Pa=atmoTop(Object.assign({},o,{mode:'atmo',edit:'long',cam:'fps',hand:o.hand||'none',ov:false,place:sc?'photo':o.place,style:o.style==='pix'?'pix':'low'}));
 const Pl=NC.live.plan(Object.assign({},o,{mode:'live'}));
 const A=Pa.atmo;A.ww=450;A.hh=800;
 const T0=Math.min(P2W.T0,Pa.L*.25),T=Math.min(P2W.T,Pa.L*.1),bt=60/(Pa.bpm||120),lag=Math.max(1,Math.round(.6/bt))*bt;
 Pa.p2w={live:Pl,lv,sc,T0,T,lag,fb:!sc,dm:null};
 if(sc){const H0=sc.h,Wc=H0*9/16,dx=(sc.w-Wc)/2;Pa.p2w.cam0=sgCam([sc.vp.x-dx,sc.vp.y],sc.f,Wc,H0);Pa.p2w.fx0=sc.f/(Wc/2);Pa.p2w.fy0=sc.f/(H0/2);}
 Pa.info.p2w={T0:+T0.toFixed(2),T:+T.toFixed(2),scene:!!sc,world:sc?'photo':ALOC_ID[A.S.name]};Pa.info.world=sc?'Проход по фото':ALOC_RU[A.S.name];
 return Pa;}
function p2wTf(P,t){const W=P.p2w,u=t-W.T0;if(u<=0)return W.T0;const l=W.lag;return W.T0+(u<2*l?u*u/(4*l):u-l);} // мягкий разгон: производная 0 -> 1 за 2·lag, потом сдвиг на lag (кратно доле — шаги остаются на сетке)
function p2wPose(P,t){
 const A=P.atmo,W=P.p2w,F=a3fpsSim(P),tf=p2wTf(P,t),zb=-a3fpsS(F,W.T0)[0],ps=a3fpsPoseAt(P,tf,zb),r=sstep(W.T0,W.T0+W.T+1.2,t),w2=sstep(W.T0+W.T,W.T0+W.T+3,t);
 if(W.fb)return {at:ps.at,dir:ps.dir,right:ps.right,up:ps.up,fx:1.7,fy:1.7*A.ww/A.hh,st:ps.st};
 const c=W.cam0,at0=[0,SG_H,0],lerp=(a,b,k)=>a+(b-a)*k,at=[lerp(at0[0],ps.at[0],r),lerp(at0[1],ps.at[1],r),lerp(at0[2],ps.at[2],r)];
 let d=[lerp(c.F[0],ps.dir[0],r),lerp(c.F[1],ps.dir[1],r),lerp(c.F[2],ps.dir[2],r)];const dl=Math.hypot(d[0],d[1],d[2])||1;d=d.map(v=>v/dl);
 const hl=Math.hypot(d[0],d[2])||1,r0=[d[2]/hl,0,-d[0]/hl],u0=[d[1]*r0[2]-d[2]*r0[1],d[2]*r0[0]-d[0]*r0[2],d[0]*r0[1]-d[1]*r0[0]],roll=(ps.st?ps.st.roll:0)*r,cr=Math.cos(roll),sr=Math.sin(roll);
 const right=[r0[0]*cr+u0[0]*sr,r0[1]*cr+u0[1]*sr,r0[2]*cr+u0[2]*sr],up=[u0[0]*cr-r0[0]*sr,u0[1]*cr-r0[1]*sr,u0[2]*cr-r0[2]*sr],k=1-.22*w2;
 return {at,dir:d,right,up,fx:W.fx0*k,fy:W.fy0*k,st:ps.st};}
function p2wDepthMap(W){ // глубина (0 дальнее .. 1 ближнее) на сетке кадра FWxFH, считается один раз
 if(W.dm)return W.dm;const lv=W.lv,gw=lv.gw,gh=lv.gh,o=new Float32Array(FW*FH);
 for(let y=0;y<FH;y++){const v=y/(FH-1)*(gh-1),y0=Math.floor(v),y1=Math.min(gh-1,y0+1),fy=v-y0;for(let x=0;x<FW;x++){const u=x/(FW-1)*(gw-1),x0=Math.floor(u),x1=Math.min(gw-1,x0+1),fx_=u-x0;
  o[y*FW+x]=(lv.grid[y0*gw+x0]*(1-fx_)+lv.grid[y0*gw+x1]*fx_)*(1-fy)+(lv.grid[y1*gw+x0]*(1-fx_)+lv.grid[y1*gw+x1]*fx_)*fy;}}
 return W.dm=o;}
let P2C=null;function p2wMean(){if(!P2C){P2C=document.createElement('canvas');P2C.width=45;P2C.height=80;}const g=P2C.getContext('2d',{willReadFrequently:true});g.drawImage(F,0,0,45,80);const d=g.getImageData(0,0,45,80).data,m=[0,0,0],n=45*80;for(let i=0;i<n;i++){m[0]+=d[i*4];m[1]+=d[i*4+1];m[2]+=d[i*4+2];}return m.map(v=>v/n/255);}
function p2wCal(P){ // яркость/оттенок мира подгоняем под живой кадр в момент перехода (кроссфейд без скачка экспозиции); результат кэшируется
 const A=P.atmo,W=P.p2w;if(W.cal)return;W.cal={ex:1};NC.live.frame(W.live,W.T0);const ml=p2wMean(),g0=A.S.gr,ly=c=>.2126*c[0]+.7152*c[1]+.0722*c[2];let ex=1,tn=[1,1,1];
 A.camO=p2wPose(P,W.T0);for(let it=0;it<4;it++){A.S.gr=Object.assign({},g0,{ex:g0.ex*ex,tint:g0.tint.map((v,i)=>v*tn[i])});atmoFrame(P,W.T0);const mw=p2wMean();
  if(it<2)ex*=clamp(Math.pow(ly(ml)/Math.max(.004,ly(mw)),.8),.3,5);else tn=tn.map((v,i)=>clamp(v*Math.pow(ml[i]/Math.max(.004,mw[i])*(ly(mw)/Math.max(.004,ly(ml))),.6),.6,1.8));}
 A.S.gr=Object.assign({},g0,{ex:g0.ex*ex,tint:g0.tint.map((v,i)=>v*tn[i])});W.cal={ex:+ex.toFixed(3),tint:tn.map(v=>+v.toFixed(3))};}
function p2wFrame(P,t){
 const A=P.atmo,W=P.p2w;t=clamp(t,0,P.L);
 if(t<W.T0-.02){NC.live.frame(W.live,t);return F;}
 // мир: поза камеры = поза фото, затем ходьба
 if(!A.mesh){A.camO=sc0Pose(P);atmoFrame(P,0);}
 p2wCal(P);A.camO=p2wPose(P,t);
 if(t>=W.T0+W.T){atmoFrame(P,t);return F;}
 if(!W.cvA){W.cvA=document.createElement('canvas');W.cvA.width=FW;W.cvA.height=FH;}
 NC.live.frame(W.live,t);const ga=W.cvA.getContext('2d',{willReadFrequently:true});ga.drawImage(F,0,0);
 atmoFrame(P,t);const A0=ga.getImageData(0,0,FW,FH),F0=fx.getImageData(0,0,FW,FH),a=A0.data,b=F0.data,dm=p2wDepthMap(W),T=W.T;
 for(let i=0,n=FW*FH;i<n;i++){const ts=W.T0+.55*T*dm[i],q=clamp((t-ts)/(.45*T),0,1),al=q*q*(3-2*q),j=i*4,ia=1-al;b[j]=a[j]*ia+b[j]*al;b[j+1]=a[j+1]*ia+b[j+1]*al;b[j+2]=a[j+2]*ia+b[j+2]*al;}
 fx.putImageData(F0,0,0);return F;}
function sc0Pose(P){const W=P.p2w;if(W.fb)return {at:[0,1.65,0],dir:[0,0,1],right:[1,0,0],up:[0,1,0],fx:1.7,fy:1.7*P.atmo.ww/P.atmo.hh};const c=W.cam0;return {at:[0,SG_H,0],dir:c.F,right:c.r,up:c.u,fx:W.fx0,fy:W.fy0};}
NC.p2wPose=(P,t)=>{const A=P.atmo;if(!A.mesh){A.camO=sc0Pose(P);atmoFrame(P,0);}return p2wPose(P,t);};
/* ---------- кадр клипа ---------- */
NC.frame=function(P,t){
 t=clamp(t,0,P.L);if(P.mode==='pw')return NC.pw.frame(P,t);if(P.mode==='live')return NC.live.frame(P,t);if(P.mode==='atmo')return P.p2w?p2wFrame(P,t):atmoFrame(P,t); HBL=blendAt(P,t);const S0=sync(P,t);HK=S0.k||0;
 const act=actAt(P,t);P._cutAge=(act&&t>=P.PI&&act.a>0)?t-act.a:undefined;
 let base;
 if(t<P.PI&&P.photo){photoFrame(P,t,t);base=WK;}
 else{const sh=shotAt(P,t);const tau=tauOf(sh,Math.max(t,sh.a));base=worldFrame(P,t,tau,sh);
  if(t-sh.a<.14&&sh.a>0){P._cutAge=Math.min(P._cutAge??9,t-sh.a);}
  if(P.photo&&t>=P.PI&&t<P.PI+.14)P._cutAge=t-P.PI;}
 const o=compose(P,t,base,S0);
 fx.imageSmoothingEnabled=P.pixel?false:true;fx.imageSmoothingQuality='low';
 fx.drawImage(o,0,0,FW,FH);
 overlay(P,t);
 const fi=1-sstep(0,.25,t),fo=sstep(P.L-.3,P.L,t);const fd=Math.max(fi,fo*.9);if(fd>0){fx.fillStyle='rgba(2,2,4,'+fd+')';fx.fillRect(0,0,FW,FH);}
 return F;
};
NC.metrics=function(P,t){if(P.mode==='pw')return NC.pw.metrics(P,t);if(P.mode==='live')return NC.live.metrics(P,t);if(P.mode==='atmo'){const sh=P.shots.filter(x=>t>=x.a).length-1;return {k:envHits(P.kick,t,.09,.3),s:envHits(P.snare,t,.09,.3),b:bassGate(P.b808,t),dark:0,sil:0,act:sh,hook:t>=P.hookT&&t<P.hookT+4};}const S=sync(P,t),A=atmos(P,t);return {k:S.k,s:S.s,b:S.b,dark:A.dark,sil:A.sil,act:P.acts.indexOf(actAt(P,t)),hook:actAt(P,t).hook};};
NC.canvas=F;
NC._h={F,FW,FH,FPS,pickWindow,envHits,bassGate,hash,rng,clamp,sstep}; // для livephoto.js (v52)
NC.route=(P)=>{const A=P.atmo;if(!A.mesh)NC.frame(P,.5);return a3route(P);};NC.near=(P,x,z)=>a3near(a3route(P).O,x,z);
NC.matStat=(P)=>{const A=P.atmo;if(!A.mesh)NC.frame(P,.5);const a=A.mesh.main,h={};for(let i=0;i+29<a.length;i+=30){const ys=[a[i+1],a[i+11],a[i+21]];if(Math.max(...ys)<.6||Math.min(...ys)>1.9)continue;const m=a[i+9],w=Math.max(Math.abs(a[i]-a[i+10]),Math.abs(a[i]-a[i+20]),Math.abs(a[i+2]-a[i+12]),Math.abs(a[i+2]-a[i+22]));const k=m+(w<.2?'s':w<1?'m':'L');h[k]=(h[k]||0)+1;}return h;};
NC.cam=(P,t)=>{if(P.mode==='pw')return NC.pw.poseAt(P,t);if(P.mode!=='atmo')return null;if(P.p2w)return NC.p2wPose(P,t);const A=P.atmo;if(!A.mesh)NC.frame(P,.5);return a3cam(P,A.shots[0],t,A.ww,A.hh,A.fov,A.fov*A.ww/A.hh);};
NC.fps=(P)=>{if(P.mode!=='atmo'||!P.atmo.fpsCfg)return null;const A=P.atmo;if(!A.mesh)NC.frame(P,.5);const F=a3fpsSim(P);return {F,gaze:a3fpsGaze(P,A.walk.zs+A.shots[0].zoff),zb:A.walk.zs+A.shots[0].zoff,pose:(t)=>a3fpsPoseAt(P,t,A.walk.zs+A.shots[0].zoff),head:(t)=>a3fpsHead(P,t,A.walk.zs+A.shots[0].zoff)};};
NC.pathHits=(P,r=.35)=>{if(P.mode==='pw')return NC.pw.pathHits(P,r);if(P.mode!=='atmo')return null;const A=P.atmo;if(P.p2w&&!A.mesh)NC.p2wPose(P,0);if(!A.mesh)NC.frame(P,.5);const R=a3route(P);if(R.flat)return {hits:0,n:0,minD:99,flat:true};let hits=0,n=0,mn=99,first=null;for(let t=0;t<=P.L;t+=1/30){const c=NC.cam(P,t),z=c.at[2]-A.shots[0].zoff,d=a3near(R.O,c.at[0],z);n++;if(d<r){hits++;if(!first)first={t:+t.toFixed(2),x:+c.at[0].toFixed(2),z:+z.toFixed(2)};}if(d<mn)mn=d;}return {hits,n,minD:mn,ok:R.ok,first};};
NC.stats=P=>P.mode==='atmo'?a3stats(P.atmo):null;
NC.hTris=(seed,loc)=>{const t=loc===13?buildMix(seed,1,0,null,'auto',{}):buildFrontier(seed,loc,1,0,null,'auto');return meshesFrontier(t).length/30;};
NC.aTris=(P)=>{const m=P.atmo.mesh||a3build(P.atmo.S);return {tris:(m.main.length+m.mainA.length)/30+(m.int.length+m.intA.length)/30,objs:m.objs,tile:m.per?3:1};};

/* ======================= экспорт: WebCodecs + свой мукс (MP4 H.264/AAC, WebM VP/Opus) ======================= */
const be32=(n)=>new Uint8Array([n>>>24&255,n>>>16&255,n>>>8&255,n&255]);
function cat(parts){let n=0;for(const p of parts)n+=p.length;const o=new Uint8Array(n);let q=0;for(const p of parts){o.set(p,q);q+=p.length;}return o;}
function u16(n){return new Uint8Array([n>>8&255,n&255]);}
const ascii=s=>new Uint8Array([...s].map(c=>c.charCodeAt(0)));
function box(type,...kids){const b=cat(kids.map(k=>k instanceof Uint8Array?k:cat(k)));return cat([be32(b.length+8),ascii(type),b]);}
function fbox(type,ver,flags,...kids){return box(type,new Uint8Array([ver,flags>>16&255,flags>>8&255,flags&255]),...kids);}
function muxMp4(V,A,w,h,durSec){ // V/A: {chunks:[{data,ts(мкс),key,dur(мкс)}], desc:Uint8Array, sr}
 const TSV=90000,vts=V.chunks.map(c=>Math.round(c.ts*TSV/1e6)),vdur=[];
 for(let i=0;i<V.chunks.length;i++)vdur.push(i<V.chunks.length-1?vts[i+1]-vts[i]:Math.round(V.chunks[i].dur*TSV/1e6)||3000);
 const mat=cat([be32(65536),be32(0),be32(0),be32(0),be32(65536),be32(0),be32(0),be32(0),be32(0x40000000)]);
 const tracks=[],mdat=[],all=[];let off=0;
 const addTrack=(id,kind,chunks,durs,ts,desc,samples)=>{
  const sizes=chunks.map(c=>c.data.length),offs=[];
  for(const c of chunks){offs.push(off);mdat.push(c.data);off+=c.data.length;}
  return {id,kind,sizes,offs,durs,ts,desc,samples,chunks};
 };
 const vt=addTrack(1,'vide',V.chunks,vdur,TSV,V.desc),at=A?addTrack(2,'soun',A.chunks,A.chunks.map(()=>1024),A.sr,A.desc):null;
 const trk=[vt].concat(at?[at]:[]);
 const build=(base)=>{
  const trs=trk.map(t=>{
   const runs=[];for(const d of t.durs){if(runs.length&&runs[runs.length-1][1]===d)runs[runs.length-1][0]++;else runs.push([1,d]);}
   const stts=fbox('stts',0,0,be32(runs.length),...runs.map(r=>cat([be32(r[0]),be32(r[1])])));
   const stsc=fbox('stsc',0,0,be32(1),be32(1),be32(1),be32(1));
   const stsz=fbox('stsz',0,0,be32(0),be32(t.sizes.length),...t.sizes.map(be32));
   const stco=fbox('stco',0,0,be32(t.offs.length),...t.offs.map(o=>be32(o+base)));
   let stbl;
   if(t.kind==='vide'){
    const avc1=box('avc1',new Uint8Array(6),u16(1),new Uint8Array(16),u16(w),u16(h),be32(0x480000),be32(0x480000),be32(0),u16(1),new Uint8Array(32),u16(24),u16(0xffff),box('avcC',t.desc));
    const keys=[];t.chunks.forEach((c,i)=>{if(c.key)keys.push(i+1);});
    const stss=fbox('stss',0,0,be32(keys.length),...keys.map(be32));
    stbl=box('stbl',fbox('stsd',0,0,be32(1),avc1),stts,stss,stsc,stsz,stco);
   }else{
    const dsi=cat([new Uint8Array([5,t.desc.length]),t.desc]);
    const dcd0=cat([new Uint8Array([0x40,0x15,0,0x20,0]),be32(128000),be32(128000),dsi]);
    const dcd=cat([new Uint8Array([4,dcd0.length]),dcd0]);
    const es0=cat([u16(2),new Uint8Array([0]),dcd,new Uint8Array([6,1,2])]);
    const esds=fbox('esds',0,0,new Uint8Array([3,es0.length]),es0);
    const mp4a=box('mp4a',new Uint8Array(6),u16(1),new Uint8Array(8),u16(2),u16(16),u16(0),u16(0),be32(t.ts*65536>>>0),esds);
    stbl=box('stbl',fbox('stsd',0,0,be32(1),mp4a),stts,stsc,stsz,stco);
   }
   const total=t.durs.reduce((a,b)=>a+b,0);
   const tkhd=fbox('tkhd',0,t.kind==='vide'?3:7,be32(0),be32(0),be32(t.id),be32(0),be32(Math.round(total/t.ts*1000)),new Uint8Array(8),u16(0),u16(0),u16(t.kind==='vide'?0:256),u16(0),mat,be32(t.kind==='vide'?w*65536:0),be32(t.kind==='vide'?h*65536:0));
   const mdhd=fbox('mdhd',0,0,be32(0),be32(0),be32(t.ts),be32(total),u16(0x55c4),u16(0));
   const hdlr=fbox('hdlr',0,0,be32(0),ascii(t.kind),new Uint8Array(12),new Uint8Array([0]));
   const mhd=t.kind==='vide'?fbox('vmhd',0,1,new Uint8Array(8)):fbox('smhd',0,0,new Uint8Array(4));
   const dinf=box('dinf',fbox('dref',0,0,be32(1),fbox('url ',0,1)));
   return box('trak',tkhd,box('mdia',mdhd,hdlr,box('minf',mhd,dinf,stbl)));
  });
  const mvhd=fbox('mvhd',0,0,be32(0),be32(0),be32(1000),be32(Math.round(durSec*1000)),be32(65536),u16(256),new Uint8Array(10),mat,new Uint8Array(24),be32(trk.length+1));
  return box('moov',mvhd,...trs);
 };
 const ftyp=box('ftyp',ascii('isom'),be32(512),ascii('isom'),ascii('iso2'),ascii('avc1'),ascii('mp41'));
 const m0=build(0),base=ftyp.length+m0.length+8,moov=build(base);
 return new Blob([ftyp,moov,be32(off+8),ascii('mdat'),...mdat],{type:'video/mp4'});
}
/* ---- WebM ---- */
function vint(n){if(n<127)return new Uint8Array([128|n]);if(n<16383)return new Uint8Array([64|n>>8,n&255]);if(n<2097151)return new Uint8Array([32|n>>16,n>>8&255,n&255]);return new Uint8Array([16|n>>24,n>>16&255,n>>8&255,n&255]);}
function eid(id){const b=[];while(id>0){b.unshift(id&255);id=Math.floor(id/256);}return new Uint8Array(b);}
function el(id,...kids){const b=cat(kids.map(k=>k instanceof Uint8Array?k:Array.isArray(k)?cat(k):k));return cat([eid(id),vint(b.length),b]);}
function eint(id,n){const b=[];let v=n;do{b.unshift(v%256);v=Math.floor(v/256);}while(v>0);return el(id,new Uint8Array(b));}
function ef(id,x,len=8){const b=new Uint8Array(len),d=new DataView(b.buffer);if(len===8)d.setFloat64(0,x);else d.setFloat32(0,x);return el(id,b);}
function estr(id,s){return el(id,ascii(s));}
function muxWebm(V,A,w,h,durSec,vcodec){
 const info=el(0x1549A966,eint(0x2AD7B1,1000000),ef(0x4489,durSec*1000),estr(0x4D80,'TrackStudio'),estr(0x5741,'TrackStudio'));
 const vtr=el(0xAE,eint(0xD7,1),eint(0x83,1),estr(0x86,vcodec==='vp8'?'V_VP8':'V_VP9'),el(0xE0,eint(0xB0,w),eint(0xBA,h)));
 const ahead=A?(()=>{ // OpusHead
  const d=A.desc&&A.desc.length?A.desc:(()=>{const b=new Uint8Array(19),dv=new DataView(b.buffer);b.set(ascii('OpusHead'));b[8]=1;b[9]=2;dv.setUint16(10,312,true);dv.setUint32(12,48000,true);return b;})();return d;})():null;
 const atr=A?el(0xAE,eint(0xD7,2),eint(0x83,2),estr(0x86,'A_OPUS'),el(0x63A2,ahead),eint(0x56AA,6500000),eint(0x56BB,80000000),el(0xE1,ef(0xB5,48000),eint(0x9F,2))):null;
 const tracks=el(0x1654AE6B,vtr,...(atr?[atr]:[]));
 const items=[];for(const c of V.chunks)items.push({tr:1,ts:Math.round(c.ts/1000),data:c.data,key:c.key});
 if(A)for(const c of A.chunks)items.push({tr:2,ts:Math.round(c.ts/1000),data:c.data,key:true});
 items.sort((a,b)=>a.ts-b.ts||a.tr-b.tr);
 const clusters=[];let cur=null,base=0;
 for(const it of items){if(!cur||it.ts-base>=1000&&it.key&&it.tr===1||it.ts-base>30000){if(cur)clusters.push(el(0x1F43B675,eint(0xE7,base),...cur));base=it.ts;cur=[];}
  const rel=it.ts-base,hd=new Uint8Array([128|it.tr,rel>>8&255,rel&255,it.key?128:0]);cur.push(el(0xA3,hd,it.data));}
 if(cur)clusters.push(el(0x1F43B675,eint(0xE7,base),...cur));
 const seg=el(0x18538067,info,tracks,...clusters);
 const head=el(0x1A45DFA3,eint(0x4286,1),eint(0x42F7,1),eint(0x42F2,4),eint(0x42F3,8),estr(0x4282,'webm'),eint(0x4287,4),eint(0x4285,2));
 return new Blob([head,seg],{type:'video/webm'});
}

/* ---- аудио: окно трека с фейдами 30/200 мс ---- */
NC.audioWindow=function(buf,P){ // buf: AudioBuffer → {l,r,sr}
 const sr=buf.sampleRate,n=Math.round(P.L*sr),s0=Math.round(P.w0*sr),l=new Float32Array(n),r=new Float32Array(n);
 const c0=buf.getChannelData(0),c1=buf.numberOfChannels>1?buf.getChannelData(1):c0;
 for(let i=0;i<n;i++){const j=s0+i;l[i]=j<c0.length?c0[j]:0;r[i]=j<c1.length?c1[j]:0;}
 const fi=Math.round(.03*sr),fo=Math.round(.2*sr);
 for(let i=0;i<fi;i++){const g=i/fi;l[i]*=g;r[i]*=g;}
 for(let i=0;i<fo;i++){const g=i/fo,j=n-1-i;l[j]*=g;r[j]*=g;}
 return {l,r,sr};
};
function resample(a,from,to){if(from===to)return a;const n=Math.round(a.length*to/from),o=new Float32Array(n),k=from/to;for(let i=0;i<n;i++){const x=i*k,j=Math.floor(x),f=x-j;o[i]=a[j]*(1-f)+(a[Math.min(a.length-1,j+1)]||0)*f;}return o;}

const sleep0=()=>new Promise(r=>setTimeout(r,0));
async function pickCodecs(w,h){
 const out={};
 const vsup=async c=>{try{return (await VideoEncoder.isConfigSupported({codec:c,width:w,height:h,bitrate:3500000,framerate:FPS,...(c.startsWith('avc1')?{avc:{format:'avc'}}:{})})).supported;}catch(e){return false;}};
 const asup=async c=>{try{return (await AudioEncoder.isConfigSupported({codec:c,sampleRate:48000,numberOfChannels:2,bitrate:128000})).supported;}catch(e){return false;}};
 if(typeof VideoEncoder==='undefined'||typeof AudioEncoder==='undefined')return null;
 const avc=['avc1.42001f','avc1.42E01F','avc1.4d001f'];let vc=null;for(const c of avc)if(await vsup(c)){vc=c;break;}
 if(vc&&await asup('mp4a.40.2'))return {kind:'mp4',v:vc,a:'mp4a.40.2'};
 const opus=await asup('opus');
 if(opus){for(const c of ['vp09.00.31.08','vp8'])if(await vsup(c))return {kind:'webm',v:c,a:'opus'};}
 return null;
}
NC.canExport=async function(){const c=await pickCodecs(FW,FH);return c?c.kind:(window.MediaRecorder&&F.captureStream?'recorder':'');};
function probeVideo(blob,exp){return new Promise((ok,no)=>{const v=document.createElement('video');v.preload='metadata';v.muted=true;const u=URL.createObjectURL(blob);
 const done=()=>{clearTimeout(c);v.onloadedmetadata=v.onerror=null;v.removeAttribute('src');URL.revokeObjectURL(u);};
 const c=setTimeout(()=>{done();no(Error('заголовок видео не открылся'));},9000);
 v.onloadedmetadata=()=>{const d=v.duration,w=v.videoWidth,h=v.videoHeight;done();if(Number.isFinite(d)&&Math.abs(d-exp)<=.5&&w>0&&h>0)ok({d,w,h});else no(Error('длина '+d+' с вместо '+exp));};
 v.onerror=()=>{done();no(Error('видео не читается'));};v.src=u;});}

NC.export=async function(P,aud,o){
 o=o||{};const prog=o.onProgress||(()=>{}),t0=performance.now(),N=Math.round(P.L*FPS);
 const codec=await pickCodecs(FW,FH);
 if(!codec)return exportRecorder(P,aud,o);
 const V={chunks:[],desc:null},A={chunks:[],desc:null,sr:48000};let err=null;
 const ve=new VideoEncoder({output:(c,m)=>{const d=new Uint8Array(c.byteLength);c.copyTo(d);if(m&&m.decoderConfig&&m.decoderConfig.description&&!V.desc)V.desc=new Uint8Array(m.decoderConfig.description.buffer||m.decoderConfig.description);V.chunks.push({data:d,ts:c.timestamp,key:c.type==='key',dur:c.duration||33333});},error:e=>{err=e;}});
 ve.configure({codec:codec.v,width:FW,height:FH,bitrate:codec.kind==='mp4'?3800000:3200000,framerate:FPS,latencyMode:'quality',...(codec.kind==='mp4'?{avc:{format:'avc'}}:{})});
 const ae=new AudioEncoder({output:(c,m)=>{const d=new Uint8Array(c.byteLength);c.copyTo(d);if(m&&m.decoderConfig&&m.decoderConfig.description&&!A.desc)A.desc=new Uint8Array(m.decoderConfig.description.buffer||m.decoderConfig.description);A.chunks.push({data:d,ts:c.timestamp,dur:c.duration});},error:e=>{err=e;}});
 ae.configure({codec:codec.a,sampleRate:48000,numberOfChannels:2,bitrate:128000});
 // аудио → 48 кГц, планарный f32, блоками
 const l=resample(aud.l,aud.sr,48000),r=resample(aud.r,aud.sr,48000),CH=4096;
 for(let i=0;i<l.length;i+=CH){const n=Math.min(CH,l.length-i),d=new Float32Array(n*2);d.set(l.subarray(i,i+n),0);d.set(r.subarray(i,i+n),n);
  const ad=new AudioData({format:'f32-planar',sampleRate:48000,numberOfFrames:n,numberOfChannels:2,timestamp:Math.round(i/48000*1e6),data:d});ae.encode(ad);ad.close();if(ae.encodeQueueSize>40)await sleep0();}
 let rt=0;
 for(let i=0;i<N;i++){
  if(err)throw err;if(o.cancel&&o.cancel())throw Error('отменено');
  NC.frame(P,i/FPS);
  const fr=new VideoFrame(F,{timestamp:Math.round(i*1e6/FPS),duration:Math.round(1e6/FPS)});
  ve.encode(fr,{keyFrame:i%FPS===0});fr.close();
  while(ve.encodeQueueSize>6){await sleep0();}
  if(i%6===0){prog(i/N);await sleep0();}
 }
 await ve.flush();await ae.flush();if(err)throw err;ve.close();ae.close();
 const durSec=P.L;let blob,ext;
 if(codec.kind==='mp4'){
  if(!V.desc||!A.desc)throw Error('нет параметров кодека');
  blob=muxMp4(V,A,FW,FH,durSec);ext='mp4';
 }else{blob=muxWebm(V,A,FW,FH,durSec,codec.v.startsWith('vp8')?'vp8':'vp9');ext='webm';}
 prog(1);
 const chk=await probeVideo(blob,durSec);
 return {blob,ext,mime:blob.type,dur:chk.d,w:chk.w,h:chk.h,codec:codec.v+'+'+codec.a,renderMs:Math.round(performance.now()-t0),frames:N,realtime:false};
};
/* резерв: MediaRecorder, запись в реальном времени (если нет WebCodecs) */
async function exportRecorder(P,aud,o){
 const M=window.MediaRecorder;if(!M||!F.captureStream)throw Error('в этом WebView нет ни WebCodecs, ни MediaRecorder');
 const mimes=['video/mp4;codecs=avc1.42E01E,mp4a.40.2','video/webm;codecs=vp9,opus','video/webm;codecs=vp8,opus','video/webm'],mime=mimes.find(m=>M.isTypeSupported(m));if(!mime)throw Error('нет формата записи');
 const AC=window.AudioContext||window.webkitAudioContext,ac=new AC();await ac.resume();
 const ab=ac.createBuffer(2,aud.l.length,aud.sr);ab.copyToChannel(aud.l,0);ab.copyToChannel(aud.r,1);
 const dest=ac.createMediaStreamDestination(),src=ac.createBufferSource();src.buffer=ab;src.connect(dest);
 const stream=new MediaStream([...F.captureStream(FPS).getVideoTracks(),...dest.stream.getAudioTracks()]);
 const rec=new M(stream,{mimeType:mime,videoBitsPerSecond:3500000,audioBitsPerSecond:128000}),chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
 const done=new Promise(r=>{rec.onstop=r;});NC.frame(P,0);rec.start(500);src.start();const t0=performance.now();let last=-1;
 await new Promise(res=>{const tick=()=>{const t=(performance.now()-t0)/1000;if(t>=P.L){res();return;}const i=Math.floor(t*FPS);if(i!==last){last=i;NC.frame(P,i/FPS);}(o.onProgress||(()=>{}))(t/P.L);requestAnimationFrame(tick);};requestAnimationFrame(tick);});
 rec.stop();await done;try{ac.close();}catch(e){}
 const type=rec.mimeType.split(';')[0],blob=new Blob(chunks,{type});
 return {blob,ext:type==='video/mp4'?'mp4':'webm',mime:type,dur:P.L,w:FW,h:FH,codec:mime,renderMs:Math.round(performance.now()-t0),frames:Math.round(P.L*FPS),realtime:true,unchecked:true};
}

/* события из чужого аудио (серверный трек / внешний mp3): оффлайн-анализ потока энергии, без AnalyserNode, детерминированно */
NC.eventsFromBuffer=function(buf){
 const sr=buf.sampleRate,a=buf.getChannelData(0),b=buf.numberOfChannels>1?buf.getChannelData(1):a,hop=Math.round(sr*.0116),n=Math.floor(a.length/hop),dur=a.length/sr;
 const lo=new Float32Array(n),hi=new Float32Array(n),en=new Float32Array(n);let lp=0,lp2=0;
 for(let i=0;i<n;i++){let e=0,h=0,l=0;for(let j=i*hop;j<(i+1)*hop;j++){const x=(a[j]+b[j])*.5;lp+=.03*(x-lp);lp2+=.03*(lp-lp2);const hx=x-lp;l+=lp2*lp2;h+=hx*hx;e+=x*x;}lo[i]=Math.sqrt(l/hop);hi[i]=Math.sqrt(h/hop);en[i]=Math.sqrt(e/hop);}
 const peaks=(x,minGap,k)=>{const o=[],w=40;let last=-1e9;for(let i=2;i<n-1;i++){let m=0;for(let j=Math.max(0,i-w);j<i;j++)m+=x[j];m/=Math.min(w,i);const d=x[i]-x[i-1];if(x[i]>m*k+1e-4&&d>0&&x[i]>=x[i+1]&&i-last>minGap){o.push([+(i*hop/sr).toFixed(3),Math.min(1.2,x[i]/(m*k+1e-4)*.6)]);last=i;}}return o;};
 const kick=peaks(lo,Math.round(.2*sr/hop),1.7),snare=peaks(hi,Math.round(.22*sr/hop),1.9);
 const b808=[];for(let i=0;i<n;i+=4){const t=i*hop/sr;if(lo[i]>.02)b808.push([+t.toFixed(3),.05,36,Math.min(1,lo[i]*6)]);}
 // хук ≈ 12-секундное окно с максимальной средней энергией
 const wl=Math.round(12*sr/hop);let best=0,bi=0,acc=0;for(let i=0;i<n;i++){acc+=en[i];if(i>=wl)acc-=en[i-wl];if(acc>best){best=acc;bi=i-wl+1;}}
 const hs=Math.max(0,bi*hop/sr);
 const secs=hs>4?[{name:'intro',t0:0,t1:hs},{name:'hook',t0:hs,t1:dur}]:[{name:'hook',t0:0,t1:dur}];
 return {seed:'ext',bpm:120,dur,sections:secs,kick,snare,hat:[],b808,fx:[],lead:[],palette:{hue:0,profile:''}};
};
NC.muxTest={muxMp4,muxWebm};
async function photoFrom(f){
 const image=await createImageBitmap(f),cn=document.createElement('canvas'),s=Math.min(1,420/Math.max(image.width,image.height));
 cn.width=Math.max(1,Math.round(image.width*s));cn.height=Math.max(1,Math.round(image.height*s));
 const c=cn.getContext('2d',{willReadFrequently:true});c.drawImage(image,0,0,cn.width,cn.height);image.close();
 const p=c.getImageData(0,0,cn.width,cn.height), tone=[0,0,0];let nn=0;
 for(let k=0;k<p.data.length;k+=4){
  if(p.data[k+3]>16){for(let j=0;j<3;j++)tone[j]+=p.data[k+j];nn++}
  for(let j=0;j<3;j++)p.data[k+j]=clamp(Math.round((p.data[k+j]*(j===0?.81:j===1?.71:.89)+6)/17)*17,0,255);
 }
 c.putImageData(p,0,0);return {canvas:cn,tone:tone.map(v=>v/Math.max(1,nn))};
}
NC.photoFrom=photoFrom;
NC.build=build;NC.drawTape=draw;
window.NightCutTS=NC;

})();
