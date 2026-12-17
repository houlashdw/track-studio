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
 uniform float env,tm,gradeLift,gradeContrast,gradeSat,skyk;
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
 const pm=prog(`
 attribute vec3 p,n,base;
 attribute float mat;
 uniform vec3 eye,dir,right,up,pivot;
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
  vec3 q=vertex-eye;d=dot(q,dir);wp=vertex;wn=normal;paint=base;mt=mat;
  gl_Position=vec4(dot(q,right)*projection.x,dot(q,up)*projection.y,d*1.003-.236,d);
 }`,`
 precision highp float;
 varying vec3 wp,wn,paint;
 varying float mt,d;
 uniform vec3 eye,dir,haze,fill,spot,local,localColor;
 uniform float density,env,tm,finish,act,gradeLift,gradeContrast,gradeSat,release,addk;
 uniform vec3 gradeTone;
 float rnd(vec3 p){return fract(sin(dot(mod(p,128.),vec3(12.9898,71.517,35.765)))*4375.85);}
 void main(){
  vec3 n=normalize(wn);float z=length(wp-eye),world=0.;
  if(mt>19.5){gl_FragColor=vec4(paint*exp(-z*density*.8)*addk,1.);return;}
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
  if(mt>4.5)pix*=.86+sin(wp.y*2.+wp.z*.27)*.11;
  vec3 col=pix*(fill*(.61+re*.46)+torch*spot*1.57)+pix*localColor*localGlow*1.77;
  if(env>.5&&env<1.5){
   float caustic=pow(max(0.,sin(wp.x*1.75+sin(wp.z*.83)+tm*.60)*sin(wp.z*1.77+wp.y*.45+tm*.88)),2.8);
   col+=col*(caustic*.22+.030)*min(1.,.50+re*.66);
  }
  if(mt>3.5&&mt<4.5)col=paint*(.91+.056*sin(tm*6.7+wp.x*.86));
  if(mt>5.5&&mt<6.5){if(finish<.015)discard;col=mix(col,paint*(.76+.21*fine),finish);}
  if((mt>6.5&&mt<7.5)||(mt>10.5&&mt<11.5)){float water=sin(wp.x*3.1+wp.z*2.7+tm*2.4)*sin(wp.z*1.9-tm*1.31);col=mix(col,haze*.6+vec3(.024,.12,.14),.44)+max(0.,water)*vec3(.022,.058,.071)*pow(1.-abs(n.y*beam.y),2.);col+=localColor*localGlow*.18;}
  if(mt>15.5&&release>.98)discard;
  if((mt>11.5&&mt<12.5)||(mt>14.5&&mt<15.5))col=paint*(1.04-act*.42)*(0.88+.12*sin(tm*5.4));
  float fog=1.-exp(-z*density);
  col=mix(col,haze,fog);
  float v=dot(col,vec3(.2126,.7152,.0722));
  col=mix(vec3(v),col,gradeSat)*gradeTone;
  col=max(vec3(.006),(col-.17)*gradeContrast+.17+gradeLift);
  gl_FragColor=vec4(col,1.);
 }`);
 const v=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,v);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,-1,1,1,-1,1]),gl.STATIC_DRAW);
 return {screen,gl,ps,pm,skyBuf:v,mesh:null,tape:null,meshLen:0};
}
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
 const fx=(s.format?(env===2?1.27:1.40):(env===2?1.09:1.13))*(camera.lens??1), fy=fx*W/H;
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
 gl.disable(gl.DEPTH_TEST);gl.disable(gl.BLEND);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 base(ps);setGrade(ps);vec(ps,'sky',clear);vec(ps,'lamp',hue);gl.bindBuffer(gl.ARRAY_BUFFER,skyBuf);const a0=attr(ps,'p',2,0,0);gl.drawArrays(gl.TRIANGLES,0,6);gl.disableVertexAttribArray(a0);
 gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);base(pm);
 vec(pm,'eye',at);vec(pm,'fill',[[.71,.76,.76],[.60,.83,.83],[.64,.72,.89]][env].map(v=>(v+flash)*(wrap?.82:1)*(1-.73*loss)));
 vec(pm,'spot',hue.map(v=>v*(wrap?.63:1.0)*(1-.96*loss)));vec(pm,'local',activeLight);
 vec(pm,'localColor',lampColor.map((x,k)=>x*(wrap?.52:1)*(env===2?.8:1.0)*(1-.95*loss)));num(pm,'density',density);num(pm,'finish',spill);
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

 setGrade(pm);
 gl.bindBuffer(gl.ARRAY_BUFFER,fwCache.mesh);
 const attrs=[attr(pm,'p',3,40,0),attr(pm,'n',3,40,12),attr(pm,'base',3,40,24),attr(pm,'mat',1,40,36)];
 gl.drawArrays(gl.TRIANGLES,0,fwCache.meshLen);attrs.forEach(a=>gl.disableVertexAttribArray(a));
 ctx.imageSmoothingEnabled=false;ctx.drawImage(screen,0,0,w,h);
 // Small moving particles, fog, and soft lens bloom. Motion characteristics
 // differ: rain falls, underwater silt rises, forest drizzle drifts laterally.
 const nearEnd=t>=11.4&&!wrap, light=nearEnd&&spill>.2&&env===2?s.focus:activeLight,q=fSub(light,at),dd=fDot(q,dir);
 if(dd>1.25){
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
 const count=env===0?37:env===1?98:77;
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
 if(!s.pixel){ctx.fillStyle='#06101b18';for(let j=2;j<h;j+=4)ctx.fillRect(0,j,w,1);}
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
 if(s.loc>=10){drawFront(s,t);return;}
 if(!s.pics.length)texGen(s);const b=buffer(s),{W,H,img,depth,zbuf}=b, pix=img.data,g=s.g;
 const cam=path(s,t), [x,y,an]=cam, cx=W*.5, ev=t-s.evTime, phase=sm(ev/3.3), hit=ev>0;
 const looped=s.ending==='loop'&&t>=s.breakAt, exit=s.ending==='exit'?sm((t-11.52)/1.82):0,profile=s.texture;
 const arc=s.g.sky?.038:0, glint=(s.evt==='storm'&&hit)?(.48*Math.exp(-52*(ev-.1)**2)+.32*Math.exp(-35*(ev-1.6)**2)):0;
 const cy=H*(.49+(s.loc===4?.037:0)+arc+.012*Math.sin(t*7.9)*sm(t)+.019*Math.sin(t*1.8)-(s.evt==='surge'?.05*phase:0));
 const dx=Math.cos(an),dy=Math.sin(an),fy=W*(s.format?.89:.78), px=-dy*cx/fy,py=dx*cx/fy;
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
   const grain=(noise(i+((t*33)|0),j,s.loc)-.5)*(s.pixel?6:11)*profile.grit, vign=Math.max(.56,1-(.24*(i/cx-1)**2+.13*(j/(H*.5)-1)**2));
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
 const rainPower=rain+(s.loc===2?.22:0)+(s.evt==='dust'?.38*phase:0);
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
 if((o.mode||'atmo')!=='horror')return atmoTop(o);
 const ev=o.ev||{},Lreq=[15,30,60].includes(o.L)?o.L:15,W=pickWindow(ev,Lreq),L=Math.round(W.L*FPS)/FPS;
 const baseSeed=String(o.seed??ev.seed??'x')+'#'+(o.counter|0),hist=(o.hist||[]).slice(-24);
 const ph=o.photo||null,PI=ph?2.5:0,secs=W.secs;
 const rs=rng(hash(baseSeed+'@clip'));
 const pixel=o.style==='low'?0:o.style==='pix'?1:(rs()<.45?1:0);
 let t0=null,sig='',tries=0,lastLocs=hist.slice(-3).map(h=>+String(h).split('/')[0]);
 const worldFor=o.world??-2;
 for(let a=0;a<40;a++){
  const seed=(hash(baseSeed+':'+a)>>>0).toString(36).toUpperCase().padStart(7,'0')+'-'+a;
  const tp=build(seed,worldFor,1,pixel,ph?o.photoSrc:null,'auto',{});
  const s=sigOf(tp);tries=a+1;t0=tp;sig=s;
  if(!hist.includes(s)&&!lastLocs.includes(tp.loc)&&!hist.slice(-8).some(h=>String(h).split('|')[0].split('/').slice(0,2).join('/')===tp.unique.split('/').slice(0,2).join('/')))break;
 }
  // кадры по шотам
 const N=Math.max(1,Math.round((L-PI)/15)),span=L-PI,cuts=[0];
 const bounds=[...secs.map(s=>s.t0-W.w0),...W.hooks.map(h=>h-W.w0)].filter(x=>x>PI+2&&x<L-2);
 for(let k=1;k<N;k++){const ideal=PI+span*k/N;let b=ideal,bd=2.5;for(const x of bounds){const d=Math.abs(x-ideal);if(d<bd){bd=d;b=x;}}cuts.push(b);}
 cuts.push(L);cuts[0]=PI;
 const shots=[];
 for(let k=0;k<N;k++){
  const a=cuts[k],b=cuts[k+1],len=b-a,last=k===N-1;
  let tp=k===0?t0:build((hash(baseSeed+':s'+k)>>>0).toString(36).toUpperCase().padStart(7,'0')+'-'+k,t0.loc,1,pixel,null,'auto',{});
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
  acts.push({a:Math.max(0,a),b:Math.min(L,b),hook:hk,zoom:hk?1.14+r()*.14:1+r()*.07,px:(r()-.5)*.1,py:(r()-.5)*.06,mir:r()<.4,tint:[[.92,1,1.08],[1.1,.98,.9],[1.02,1.06,.92],[1,.9,1.1]][Math.floor(r()*4)],heat:hk?1:0});}
 if(!acts.length)acts.push({a:0,b:L,hook:false,zoom:1,px:0,py:0,mir:false,tint:[1,1,1],heat:0});
 const FPAL={10:[[40,64,44],[22,34,26],[170,215,150],[225,190,120]],11:[[20,70,80],[10,36,48],[110,225,215],[210,250,240]],12:[[60,60,84],[34,34,50],[205,185,255],[255,140,110]],13:[[110,100,96],[62,58,56],[235,205,150],[245,120,90]]};
 const pal=[t0.g.wall,t0.g.floor,t0.g.light,t0.g.haz||t0.g.light],fp=FPAL[t0.loc]||FPAL[13],palette=pal.map((c,i)=>Array.isArray(c)?c:fp[i]),light=palette[2],fxList=(ev.fx||[]).map(f=>({t:f.t-W.w0,type:f.type})).filter(f=>f.t>-1&&f.t<L).sort((x,y)=>x.t-y.t);
 const sh=(a)=>(a||[]).map(x=>{const y=x.slice();y[0]-=W.w0;return y;}).filter(x=>x[0]>-2.5&&x[0]<L+.5);
 const P={baseSeed,L,w0:W.w0,hookT:W.h0-W.w0,PI,pixel,style:pixel?'pix':'low',shots,acts,light,
  bpm:ev.bpm||120,title:(o.title||'').slice(0,40),photo:ph,fxList,tries,sig,
  kick:sh(ev.kick),snare:sh(ev.snare),hat:sh(ev.hat),b808:sh(ev.b808),
  noEv:!(ev.kick&&ev.kick.length),
  info:{world:t0.title||t0.g.name||frontiers[t0.loc-10]?.name||'',loc:t0.loc,plot:t0.plot,evt:t0.evt,unique:t0.unique,palette,style:pixel?'pixel':'lowpoly',shots:N,tries,w0:W.w0,hookT:W.h0-W.w0,ending:t0.ending}};
 // атмосфера и оверлей «катсцены хоррор-игры» — от сида и профиля трека
 {const ra=rng(hash(baseSeed+'@atm')),pr=(ev.palette&&ev.palette.profile)||'',dk=/darkphonk|rage|drill/.test(pr),soft=/lofi|ambient|cinematic|plugg/.test(pr),hookT=W.h0-W.w0;
  const lc=t0.loc,atm={tape:ra()<(dk?.65:soft?.25:.45)?'blackout':'dying',gate:ra()<(dk?.5:.4)?'blackout':'turn',rev:ra()<(soft?.7:.45)?'fog':'burn',hook:ra()<.5?'burn':'fog',rays:ra()<.75,part:lc===10?(ra()<.5?'ash':'snow'):lc===11?'bubbles':lc===12?'drops':'dust',nPart:40+Math.floor(ra()*50),sil:false,silT:0,silDur:1.35};
  atm.sil=ra()<.55&&hookT>=1&&hookT<L-3.5;if(atm.sil)atm.silT=hookT+.15;
  const PATS=[[.1,.9,0,0,.6,0],[0,.5,0,0,0,.8],[.8,0,.3,0,0,0]],evs=[],lastT={};
  for(const f of fxList){const c=f.type==='tape'||f.type==='tapestop'?'tape':FXG.has(f.type)?'gate':(f.type==='revtail'||f.type==='rev'||f.type==='freeze')?'rev':null;if(!c)continue;if(f.t-(lastT[c]??-9)<1.3)continue;lastT[c]=f.t;
   evs.push({t:f.t,r:atm[c],n:1+Math.floor(ra()*3),pat:PATS[Math.floor(ra()*3)],dir:ra()<.5?-1:1,x:ra()});}
  evs.push({t:hookT,r:atm.hook,n:1,pat:PATS[0],dir:1,x:.2+ra()*.6});
  if(atm.sil)evs.push({t:atm.silT+1.0,r:'blackout',n:3,pat:[0,0,.5,0,0,0],dir:1,x:.5});
  evs.sort((a,b)=>a.t-b.t);P.atm=atm;P.atmEvents=evs;
  const LABELS=['CHAPTER IV','PART 2','CHAPTER I','ACT III','EPISODE 7','CHAPTER IX','PART 1'],OBJ=['find the key','don\'t look back','it\'s still here','keep walking','turn the lights on','she is listening','almost there','don\'t stop'];
  const on=o.ov!==false,ch=ra()<.7?{label:LABELS[Math.floor(ra()*LABELS.length)],title:P.title||'',t0:.4,t1:3.3}:null,letter=ra()<.5?[[0,3.6],[Math.max(4,L-2.4),L]]:[];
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
 wk.fillStyle='rgba(0,0,0,.18)';for(let y=(Math.floor(t*30)%3);y<AH;y+=3)wk.fillRect(0,y,AW,1);
 return WK;
}

/* ---------- кадр мира ---------- */
function worldFrame(P,t,tau,shot){
 const s=shot.tape;if(s.loc>=10&&fwCache===false){wk.fillStyle='#111';wk.fillRect(0,0,AW,AH);return WK;}
 draw(s,clamp(tau,0,15.5));wk.drawImage(out,0,0);return WK;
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
function silhouette(g,x,y,h,a,k){ // простая тёмная фигура: без деталей
 g.save();g.fillStyle='rgba(2,2,4,'+(.94*a)+')';g.translate(x,y);g.scale(1+.18*k,1+.18*k);
 g.beginPath();g.arc(0,-h*.9,h*.075,0,7);g.fill();
 g.beginPath();g.moveTo(-h*.1,-h*.8);g.lineTo(h*.1,-h*.8);g.lineTo(h*.085,-h*.42);g.lineTo(-h*.085,-h*.42);g.closePath();g.fill();
 g.lineWidth=h*.05;g.lineCap='round';g.strokeStyle=g.fillStyle;g.beginPath();g.moveTo(-h*.09,-h*.76);g.lineTo(-h*.12,-h*.44);g.moveTo(h*.09,-h*.76);g.lineTo(h*.12,-h*.44);g.moveTo(-h*.035,-h*.42);g.lineTo(-h*.05,0);g.moveTo(h*.035,-h*.42);g.lineTo(h*.05,0);g.stroke();
 g.restore();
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
function compose(P,t,base,S){
 const a=actAt(P,t),k=S.k,sn=S.s,b=S.b,L=P.light,A=atmos(P,t),ki=hitIndex(P.kick,t,.3),r=rng(hash('sh'+(ki<0?0:Math.round(P.kick[ki][0]*100)+':'+P.baseSeed)));
 const ph=t*(P.bpm||120)/60*Math.PI,bob=-Math.abs(Math.sin(ph))*2.1,roll=Math.sin(ph)*.0035+Math.sin(t*.7)*.002,breath=1+.007*Math.sin(t*1.1);
 const sh=k*(1.5+1.2*b),shx=(r()-.5)*2*sh+A.turn*A.turnDir*AW*.07,shy=(r()-.5)*2*sh+bob,zz=a.zoom*(1+.015*k)*breath*(1+.09*A.turn);
 w2.save();w2.globalCompositeOperation='source-over';w2.fillStyle='#000';w2.fillRect(0,0,AW,AH);
 w2.translate(AW/2+shx+a.px*AW*(zz-1)*2,AH/2+shy+a.py*AH*(zz-1)*2);w2.rotate(roll);if(a.mir&&t>=P.PI)w2.scale(-1,1);w2.scale(zz,zz);w2.drawImage(base,-AW/2,-AH/2);w2.restore();
 // силуэт в конце коридора (один раз за клип)
 if(A.sil>.01)silhouette(w2,AW/2+shx*.3,AH*.53+shy*.3,AH*(.15+.01),A.sil,A.silK);
 // тон акта
 const tn=a.tint;w2.globalCompositeOperation='multiply';w2.fillStyle='rgb('+clamp(tn[0]*255,0,255)+','+clamp(tn[1]*255,0,255)+','+clamp(tn[2]*255,0,255)+')';w2.fillRect(0,0,AW,AH);
 w2.globalCompositeOperation='source-over';
 if(P.atm.rays)rays(P,t,S,A.dark);
 particles(P,t);
 // туман волной
 if(A.fog>.01){const y=clamp(A.fogY,-.2,1.2)*AH,q=w2.createLinearGradient(0,y-AH*.5,0,y+AH*.45);q.addColorStop(0,'rgba(185,195,200,0)');q.addColorStop(.55,'rgba(185,195,200,'+(.5*A.fog)+')');q.addColorStop(1,'rgba(185,195,200,'+(.62*A.fog)+')');w2.fillStyle=q;w2.fillRect(0,0,AW,AH);}
 // кик → лампа, снейр → свет, 808 → гул
 w2.globalCompositeOperation='lighter';
 const fl=k*(a.hook?.20:.13);
 if(fl>.01){const g=w2.createRadialGradient(AW/2,AH*.28,10,AW/2,AH*.28,AH*.75);g.addColorStop(0,'rgba('+L[0]+','+L[1]+','+L[2]+','+fl+')');g.addColorStop(1,'rgba('+L[0]+','+L[1]+','+L[2]+',0)');w2.fillStyle=g;w2.fillRect(0,0,AW,AH);}
 if(sn>.02){const g=w2.createLinearGradient(0,0,0,AH*.6);g.addColorStop(0,'rgba(255,245,230,'+(sn*.27)+')');g.addColorStop(1,'rgba(255,245,230,0)');w2.fillStyle=g;w2.fillRect(0,0,AW,AH*.6);}
 // плёночный прожиг: тёплое пятно от края, рваный край
 if(A.burn>.01){const bx=A.burnX*AW,g=w2.createRadialGradient(bx,AH*.2,6,bx,AH*.2,AH*.8);g.addColorStop(0,'rgba(255,214,150,'+(.75*A.burn)+')');g.addColorStop(.35,'rgba(255,120,40,'+(.45*A.burn)+')');g.addColorStop(1,'rgba(120,20,0,0)');w2.fillStyle=g;w2.fillRect(0,0,AW,AH);}
 w2.globalCompositeOperation='multiply';
 if(b>.02){w2.fillStyle='rgba(0,0,0,'+(b*.18)+')';w2.fillRect(0,0,AW,AH);}
 // блэкаут и «фонарик садится»
 if(A.dark>.01){w2.fillStyle='rgba(0,0,0,'+(.93*A.dark)+')';w2.fillRect(0,0,AW,AH);}
 if(A.spot>.01){const rad=AH*(.62-.34*A.spot),g=w2.createRadialGradient(AW/2,AH*.5,rad*.15,AW/2,AH*.5,rad);g.addColorStop(0,'rgba(255,255,255,1)');g.addColorStop(1,'rgba(0,0,0,'+(1-.04*A.spot)+')');w2.fillStyle=g;w2.fillRect(0,0,AW,AH);}
 w2.globalCompositeOperation='source-over';
 const vg=w2.createRadialGradient(AW/2,AH/2,AH*.2,AW/2,AH/2,AH*.74);vg.addColorStop(0,'rgba(0,0,0,0)');vg.addColorStop(1,'rgba(0,0,0,'+(.26+b*.4)+')');w2.fillStyle=vg;w2.fillRect(0,0,AW,AH);
 // зерно плёнки (мягко)
 w2.globalCompositeOperation='overlay';w2.globalAlpha=.09;const nz=noiseTex(),ox=(hash('n'+Math.floor(t*24))%128);w2.drawImage(nz,-ox,-((ox*7)%128),AW+128,AH+128);w2.globalAlpha=1;w2.globalCompositeOperation='source-over';
 // склейка акта: короткое затемнение + тёплая вспышка экспозиции
 const cutAge=P._cutAge;if(cutAge!==undefined&&cutAge<.14){const q=1-cutAge/.14;w2.fillStyle='rgba(0,0,0,'+(.75*q)+')';w2.fillRect(0,0,AW,AH);}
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
const ALOC_ID={street:20,yard:21,field:22,rails:23,grave:24,forest:25,dock:26,bus:27};
const ALOC_RU={street:'Ночная улица',yard:'Двор с фонарём',field:'Поле в синий час',rails:'Рельсы из окна поезда',grave:'Часовня и кресты',forest:'Лес на солнце',dock:'Мостки у воды',bus:'Салон ночного автобуса'};
const ALOC_COVER={street:12,yard:12,field:10,rails:10,grave:10,forest:10,dock:11,bus:1};
const TOD={
 blue:{top:[16,30,64],hor:[132,160,196],glow:[224,206,190],fog:[96,118,150],ground:[26,34,44],sil:[10,14,24],lamp:[255,176,96]},
 night:{top:[4,7,16],hor:[44,50,76],glow:[255,170,90],fog:[30,36,56],ground:[12,14,18],sil:[3,4,8],lamp:[255,160,80]},
 dusk:{top:[40,36,74],hor:[240,152,100],glow:[255,204,130],fog:[124,92,104],ground:[32,26,32],sil:[12,9,16],lamp:[255,180,100]},
 over:{top:[170,178,180],hor:[238,242,240],glow:[255,255,250],fog:[196,206,204],ground:[46,54,50],sil:[14,18,16],lamp:[255,230,190]},
 day:{top:[92,136,176],hor:[222,234,238],glow:[255,250,230],fog:[176,204,194],ground:[44,74,38],sil:[12,26,12],lamp:[255,240,200]},
 sun:{top:[52,86,140],hor:[238,200,156],glow:[255,240,206],fog:[190,160,130],ground:[42,52,62],sil:[6,6,8],lamp:[255,240,200]}};
const LOCTOD={street:['night','dusk','blue'],yard:['night','blue'],field:['blue','dusk'],rails:['over','day','dusk'],grave:['over'],forest:['day','sun'],dock:['sun','dusk'],bus:['night']};
const LOCGR={street:{ex:1.05,de:.3,tint:[1,1,1.05],bl:.4},yard:{ex:1.05,de:.28,tint:[1.03,1,.98],bl:.45},field:{ex:1.1,de:.38,tint:[.97,1,1.06],bl:.3},rails:{ex:1.12,de:.35,tint:[.9,1.04,1.04],bl:.4},grave:{ex:1.1,de:1,tint:[1,1,1],bl:.3},forest:{ex:1.12,de:.2,tint:[.99,1.03,.95],bl:.5},dock:{ex:1.08,de:.3,tint:[1.05,1,.95],bl:.55},bus:{ex:1.1,de:.3,tint:[1.02,.98,1],bl:.45}};
const LOCV={street:1.5,yard:.35,field:1.2,rails:16,grave:.7,forest:.9,dock:.55,bus:9};
const LOCH={street:1.65,yard:1.6,field:1.55,rails:2.3,grave:1.5,forest:1.5,dock:1.7,bus:1.25};
const ZP=48;
const rgbs=(c,a)=>a===undefined?'rgb('+(c[0]|0)+','+(c[1]|0)+','+(c[2]|0)+')':'rgba('+(c[0]|0)+','+(c[1]|0)+','+(c[2]|0)+','+a+')';
const v3c=c=>[c[0]/255,c[1]/255,c[2]/255];
const mixc=(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t];

/* ---------- набор примитивов (как tri/quad/box/beam/lathe в meshesFrontier) + запечённый свет ---------- */
function a3kit(R,lightsRef){
 const sets={main:{s:[],a:[]},int:{s:[],a:[]},train:{s:[],a:[]}};let cur=sets.main,bake=true;const lights=lightsRef,tris={n:0,objs:0};
 const sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],cr=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],un=a=>{const h=Math.hypot(a[0],a[1],a[2])||1;return [a[0]/h,a[1]/h,a[2]/h];},pr=(c,k)=>[c[0]*k,c[1]*k,c[2]*k];
 function lightAt(p,n){let m0=0,m1=0,m2=0;for(let i=0;i<lights.length;i++){const L=lights[i];for(let q=-1;q<=1;q++){const dx=L.p[0]-p[0],dy=L.p[1]-p[1],dz=L.p[2]+q*ZP-p[2],d2=dx*dx+dy*dy+dz*dz;if(d2>L.r2)continue;const d=Math.sqrt(d2)||1,nl=Math.max(.2,Math.abs(n[0]*dx+n[1]*dy+n[2]*dz)/d),f=L.I*nl/(1+d2/L.k);m0+=f*L.c[0];m1+=f*L.c[1];m2+=f*L.c[2];}}return [Math.min(m0,3.5),Math.min(m1,3.5),Math.min(m2,3.5)];}
 function put(a,b,c,col,k,n){tris.n++;const tgt=k===20?cur.a:cur.s;for(const p of [a,b,c]){let r=col[0],g=col[1],bl=col[2];if(bake&&k!==20&&k!==4&&lights.length){const m=lightAt(p,n);r*=1+m[0];g*=1+m[1];bl*=1+m[2];}tgt.push(p[0],p[1],p[2],n[0],n[1],n[2],r,g,bl,k);}}
 function tri(a,b,c,col,k=0){const n=cr(sub(b,a),sub(c,a));if(Math.hypot(n[0],n[1],n[2])<1e-9)return;put(a,b,c,col,k,un(n));}
 function quad(a,b,c,d,col,k=0){let n1=cr(sub(b,a),sub(c,a)),n2=cr(sub(c,a),sub(d,a));const l1=Math.hypot(n1[0],n1[1],n1[2]),l2=Math.hypot(n2[0],n2[1],n2[2]);if(l1<1e-9&&l2<1e-9)return;const n=un(l1>=l2?n1:n2);put(a,b,c,col,k,n);put(a,c,d,col,k,n);}
 function box(x,y0,z,w,h,d,col,k=0,yaw=0){tris.objs++;const cs=Math.cos(yaw),sn=Math.sin(yaw);const a=[[-1,0,-1],[1,0,-1],[1,1,-1],[-1,1,-1],[-1,0,1],[1,0,1],[1,1,1],[-1,1,1]].map(([u,v,q])=>[x+u*w*.5*cs-q*d*.5*sn,y0+v*h,z+u*w*.5*sn+q*d*.5*cs]);
  for(const [p,s] of [[[0,1,2,3],.9],[[7,6,5,4],.81],[[0,3,7,4],.71],[[1,5,6,2],.8],[[3,2,6,7],1.11],[[0,4,5,1],.6]]){const f=p.map(i=>a[i]);quad(f[0],f[1],f[2],f[3],pr(col,s),k);}}
 function beam(a,b,w,col,k=0){const d=un(sub(b,a)),u=un(cr(d,Math.abs(d[1])>.9?[0,0,1]:[0,1,0])),v=cr(d,u);const pts=p=>[[-1,-1],[1,-1],[1,1],[-1,1]].map(([i,j])=>[p[0]+w*.5*(i*u[0]+j*v[0]),p[1]+w*.5*(i*u[1]+j*v[1]),p[2]+w*.5*(i*u[2]+j*v[2])]);const x=pts(a),y=pts(b);for(let i=0;i<4;i++){const n=(i+1)%4;quad(x[i],x[n],y[n],y[i],pr(col,.8+i*.075),k);}}
 function lathe(x,y,z,rings,n,col,k=0,tilt=0,jit=0,sz=1){tris.objs++;const pts=rings.map(([hy,rad,dx=0])=>Array.from({length:n},(_,i)=>{const p=i/n*Math.PI*2+tilt;const j=1+(jit?(R()-.5)*jit:0);return [x+rad*Math.sin(p)*j+dx,y+hy,z+rad*Math.cos(p)*j*sz];}));for(let j=0;j<pts.length-1;j++)for(let i=0;i<n;i++){const q=(i+1)%n;quad(pts[j][i],pts[j][q],pts[j+1][q],pts[j+1][i],pr(col,.84+R()*.26),k);}}
 function blob(x,y,z,rx,ry,rz,col,n=6,jit=.35){return lathe(x,y,z,[[-ry,0],[-ry*.55,rx*.82],[ry*.1,rx],[ry*.65,rx*.7],[ry,0]],n,col,0,R()*6,jit,rz/rx);}
 function cone(x,y,z,r,h,col,n=5,k=0){return lathe(x,y,z,[[0,r],[h,0]],n,col,k,R()*6,.15);}
 function cat(a,b,sag,segs,w,col,k=0){let p=a;for(let i=1;i<=segs;i++){const t=i/segs,q=[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t-sag*4*t*(1-t),a[2]+(b[2]-a[2])*t];beam(p,q,w,col,k);p=q;}}
 function grid(x0,x1,z0,z1,dx,dz,fy,cf,k=0){for(let z=z0;z<z1-1e-6;z+=dz)for(let x=x0;x<x1-1e-6;x+=dx){const V=(a,b)=>[a,fy(a,b),b];quad(V(x,z),V(x+dx,z),V(x+dx,z+dz),V(x,z+dz),cf(x+dx/2,z+dz/2),k);}}
 // аддитивные детали: конус света, блик-крест, полоса отражения
 function addQuad(a,b,c,d,col){put(a,b,c,col,20,[0,1,0]);put(a,c,d,col,20,[0,1,0]);}
 function glow(x,y,z,s,col){tris.objs++;const t=cur.a,push=(p,c)=>t.push(p[0],p[1],p[2],0,1,0,c[0],c[1],c[2],20),z0=[0,0,0],N=8;for(let pl=0;pl<3;pl++){const pt=(i,rr)=>{const a=i/N*Math.PI*2,u=Math.cos(a)*rr,v=Math.sin(a)*rr;return pl===0?[x+u,y+v,z]:pl===1?[x,y+v,z+u]:[x+u,y,z+v];};const cc=pl===2?[col[0]*.5,col[1]*.5,col[2]*.5]:col;for(let i=0;i<N;i++){push([x,y,z],cc);push(pt(i,s),z0);push(pt(i+1,s),z0);tris.n++;}}}
 function lcone(x,y,z,rt,rb,h,col,n=8){tris.objs++;const t=cur.a;const P=(j,i)=>{const p=i/n*Math.PI*2,rr=j?rb:rt;return [x+rr*Math.sin(p),y-(j?h:0),z+rr*Math.cos(p)];};const push=(p,c)=>t.push(p[0],p[1],p[2],0,1,0,c[0],c[1],c[2],20),z0=[0,0,0];for(let i=0;i<n;i++){const q=(i+1)%n;push(P(0,i),col);push(P(0,q),col);push(P(1,q),z0);push(P(0,i),col);push(P(1,q),z0);push(P(1,i),z0);tris.n+=2;}}
 function strip(a,b,w0,w1,c0,c1){tris.objs++;const d=un(sub(b,a)),s=un(cr(d,[0,1,0]));const A=[a[0]-s[0]*w0,a[1],a[2]-s[2]*w0],B=[a[0]+s[0]*w0,a[1],a[2]+s[2]*w0],C=[b[0]+s[0]*w1,b[1],b[2]+s[2]*w1],D=[b[0]-s[0]*w1,b[1],b[2]-s[2]*w1];const t=cur.a;const push=(p,c)=>t.push(p[0],p[1],p[2],0,1,0,c[0],c[1],c[2],20);push(A,c0);push(B,c0);push(C,c1);push(A,c0);push(C,c1);push(D,c1);tris.n+=2;}
 function ray(a,b,w0,w1,c0,c1){tris.objs++;const t=cur.a,d=un(sub(b,a));for(let k=0;k<2;k++){const s=k?[0,0,1]:[1,0,0];const A=[a[0]-s[0]*w0,a[1]-s[1]*w0,a[2]-s[2]*w0],B=[a[0]+s[0]*w0,a[1]+s[1]*w0,a[2]+s[2]*w0],C=[b[0]+s[0]*w1,b[1]+s[1]*w1,b[2]+s[2]*w1],D=[b[0]-s[0]*w1,b[1]-s[1]*w1,b[2]-s[2]*w1];const push=(p,c)=>t.push(p[0],p[1],p[2],0,1,0,c[0],c[1],c[2],20);push(A,c0);push(B,c0);push(C,c1);push(A,c0);push(C,c1);push(D,c1);tris.n+=2;}}
 function light(x,y,z,c,I,k,r){lights.push({p:[x,y,z],c,I,k,r2:r*r});}
 return {tri,quad,box,beam,lathe,blob,cone,cat,grid,addQuad,glow,lcone,strip,ray,light,lights,tris,set:n=>{cur=sets[n];},bakeOn:v=>{bake=v;},sets,R};
}

/* ---------- общие детали ---------- */
const mul=(c,k)=>[c[0]*k,c[1]*k,c[2]*k];
function a3windows(K,R,xw,nx,z0,z1,y0,y1,o){const cw=o.cw||1.1,ch=o.ch||1.5,sx=o.sx||2.2,sy=o.sy||3,x=xw+nx*.03;
 for(let y=y0;y+ch<y1;y+=sy)for(let z=z0+.8;z+cw<z1-.4;z+=sx){const lit=R()<o.lit,col=lit?mul(o.litc,.65+R()*.8):mul(o.dark,.7+R()*.6),k=lit?4:0;
  K.quad([x,y,z],[x,y,z+cw],[x,y+ch,z+cw],[x,y+ch,z],col,k);
  K.box(xw+nx*.12,y-.09,z+cw/2,.26,.09,cw+.3,o.sill||[.3,.3,.32]);
  if(!lit&&R()<.25)K.quad([x+nx*.01,y,z],[x+nx*.01,y,z+cw*.5],[x+nx*.01,y+ch,z+cw*.5],[x+nx*.01,y+ch,z],mul(o.curt||[.35,.3,.3],.5+R()*.5),0);
  if(o.frame!==false){K.box(xw+nx*.06,y,z+cw/2,.08,.05,cw+.1,[.15,.15,.16]);K.box(xw+nx*.06,y+ch,z+cw/2,.08,.05,cw+.1,[.15,.15,.16]);K.box(xw+nx*.06,y,z+cw/2,.08,ch,.05,[.15,.15,.16]);}}}
function a3car(K,R,x,z,yaw,col,o={}){const c=Math.cos(yaw),s=Math.sin(yaw),P=(lx,y,lz)=>[x+lx*c+lz*s,y,z-lx*s+lz*c];
 K.box(x,.35,z,1.85,.7,4.3,col,0,yaw);K.box(x+(-.3)*s*0,.98,z,1.6,.62,2.2,mul(col,.85),0,yaw);
 const gl=[.04,.06,.09];K.box(x,1.0,z,1.62,.5,2.25,gl,0,yaw);
 for(const sx of[-.8,.8])for(const sz of[-1.4,1.4]){const p=P(sx,.0,sz);K.lathe(p[0],.0,p[2],[[-.0,.0],[.0,.34],[.2,.34],[.2,.0]],8,[.04,.04,.045],0,0,0);K.box(p[0],.0,p[2],.22,.62,.62,[.03,.03,.03],0,yaw);}
 const hl=P(0,.55,2.15),tl=P(0,.55,-2.15);
 for(const sx of[-.65,.65]){const a=P(sx,.55,-2.16);K.box(a[0],.5,a[2],.4,.14,.06,o.tail||[1.6,.1,.08],4,yaw);if(o.head){const b=P(sx,.55,2.16);K.box(b[0],.5,b[2],.4,.16,.06,[1.7,1.6,1.3],4,yaw);K.glow(b[0],.55,b[2],.9,[.5,.5,.4]);K.lcone(b[0],.6,b[2]+Math.cos(yaw)*.3,.1,1.2,9,[.45,.44,.34],8);}else K.glow(a[0],.55,a[2],.5,[.25,.03,.02]);}
 K.box(x,.74,z,1.9,.05,4.4,mul(col,1.15),0,yaw);}
function a3tree(K,R,x,z,h,col,o={}){const trunk=o.trunk||[.24,.18,.13];
 if(o.pine){K.lathe(x,0,z,[[0,.26],[h*.3,.16],[h*.6,.1]],6,trunk,1,R()*6,.2);for(let k=0;k<5;k++)K.cone(x,h*(.22+k*.15),z,1.9-k*.33,h*.3,mul(col,2.6),6);return;}
 K.lathe(x,0,z,[[0,.32],[h*.3,.2],[h*.7,.13],[h*.88,.08]],6,trunk,1,R()*6,.2);
 const n=3+Math.floor(R()*3),cr=1.4+h*.1;for(let k=0;k<n;k++){const a=R()*6.28,rr=R()*cr*.7;K.beam([x,h*.5,z],[x+Math.cos(a)*rr,h*.75,z+Math.sin(a)*rr],.12,trunk);K.blob(x+Math.cos(a)*rr,h*.78+R()*.8,z+Math.sin(a)*rr,cr*(.8+R()*.5),cr*(.9+R()*.5),cr*(.8+R()*.5),mul(col,2.6*(.8+R()*.4)),7,.4);}}
function a3lamp(K,R,x,z,side,o={}){const hgt=o.h||5.6,lc=o.c,I=o.I===undefined?1.6:o.I;const bx=x-side*.95,by=hgt;
 K.light(bx,by-.2,z,lc,I,o.k||14,o.r||26);
 K.lathe(x,0,z,[[0,.2],[.3,.12],[hgt,.07]],6,[.07,.07,.075],0);K.beam([x,hgt,z],[bx,hgt+.12,z],.09,[.07,.07,.075]);K.box(bx,hgt-.1,z,.5,.14,.28,[.1,.1,.11]);K.box(bx,hgt-.18,z,.38,.05,.2,mul(lc,2.2),4);
 K.glow(bx,hgt-.2,z,1.2,mul(lc,.55));K.lcone(bx,hgt-.2,z,.22,2.6,hgt-.2,mul(lc,.16),10);
 K.strip([x-side*(o.rx??.9)*0+(-side)*.6,.03,z-7],[x-side*.6,.03,z+1.5],.18,.5,[0,0,0],mul(lc,.35));K.strip([x-side*.6,.03,z+1.5],[x-side*.6,.03,z+5],.5,.2,mul(lc,.35),[0,0,0]);}
function a3shrubs(K,R,x0,x1,z0,z1,n,col){for(let i=0;i<n;i++)K.blob(x0+R()*(x1-x0),.3+R()*.2,z0+R()*(z1-z0),.5+R()*.6,.45+R()*.4,.5+R()*.6,mul(col,.7+R()*.6),6,.4);}
function a3tufts(K,R,x0,x1,z0,z1,n,col,hh){for(let i=0;i<n;i++){const x=x0+R()*(x1-x0),z=z0+R()*(z1-z0),h=hh*(.5+R()*.8),c=mul(col,.7+R()*.7);for(let k=0;k<3;k++){const a=k*2.1+R(),w=.05+R()*.05;K.tri([x-Math.cos(a)*w,0,z-Math.sin(a)*w],[x+Math.cos(a)*w,0,z+Math.sin(a)*w],[x+Math.sin(a)*h*.3,h,z-Math.cos(a)*h*.3],c,1);}}}
function a3pylon(K,x,z,H,col,o={}){const b=2.6,t=.8,lv=[0,.34,.62,.82,1];const L=[[-1,-1],[1,-1],[1,1],[-1,1]];const at=(k,f)=>[x+L[k][0]*(b+(t-b)*f)*.5,H*f,z+L[k][1]*(b+(t-b)*f)*.5];
 for(let k=0;k<4;k++)K.beam(at(k,0),at(k,1),.16,col);
 for(let i=0;i<lv.length-1;i++){for(let k=0;k<4;k++){const n=(k+1)%4;K.beam(at(k,lv[i]),at(n,lv[i+1]),.08,col);K.beam(at(n,lv[i]),at(k,lv[i+1]),.08,col);K.beam(at(k,lv[i+1]),at(n,lv[i+1]),.08,col);}}
 const arms=o.arms||[.62,.82],ends=[];for(const f of arms){const y=H*f,len=(o.len||4.2)*(1-f*.2);for(const s of[-1,1]){K.beam([x,y,z],[x+s*len,y,z],.14,col);K.beam([x,y+1.1,z],[x+s*len,y,z],.07,col);K.box(x+s*len,y-.55,z,.16,.55,.16,[.5,.55,.5]);ends.push([x+s*len,y-.6,z]);}}return ends;}
function a3train(K,R,len,xt){K.set('train');K.bakeOn(false);const cars=Math.ceil(len/22);for(let c=0;c<cars;c++){const z0=c*22;K.box(xt,.9,z0+10.5,3.1,3.2,21,[.2,.22,.26]);K.box(xt,.4,z0+10.5,3.0,.7,20.8,[.1,.1,.11]);K.box(xt,4.1,z0+10.5,2.6,.25,20.5,[.55,.57,.6]);
  for(let w=0;w<8;w++){const zz=z0+1.4+w*2.5;for(const sx of[-1,1]){const lit=R()<.85;K.quad([xt+sx*1.56,2.0,zz],[xt+sx*1.56,2.0,zz+1.7],[xt+sx*1.56,3.3,zz+1.7],[xt+sx*1.56,3.3,zz],lit?[1.5,1.2,.7]:[.05,.07,.1],lit?4:0);}}
  for(const bz of[3,18]){for(const sz of[-.9,.9])K.box(xt,.1,z0+bz+sz,2.6,.7,.5,[.05,.05,.06]);}}
 K.box(xt,.6,len+2.5,3.0,3.4,5,[.25,.1,.1]);K.glow(xt-1.1,1.6,len+5.2,1.3,[.8,.75,.55]);K.glow(xt+1.1,1.6,len+5.2,1.3,[.8,.75,.55]);K.bakeOn(true);K.set('main');}

/* ---------- 1. ночная улица (и внешний мир автобуса) ---------- */
function a3street(K,R,S,o={}){const lc=v3c(S.tod.lamp),side=[1,-1],neon=!!o.neon,sp=neon?8:12;
 const bpal=[[.3,.2,.17],[.34,.3,.26],[.22,.25,.3],[.36,.28,.22]];
 for(let i=0;i<ZP/sp;i++)for(const sd of side){const z=2+i*sp+(sd>0?0:sp/2);a3lamp(K,R,sd*4.15,z%ZP,sd,{c:lc,I:1.0,k:20,h:5.4+R()*.5});}
 K.grid(-3.6,3.6,0,ZP,1.2,1.2,()=>0,(x,z)=>mul([.06,.065,.075],.8+R()*.45),3);
 for(const sd of side){K.grid(sd*3.6-(sd>0?0:3),sd*3.6+(sd>0?3:0),0,ZP,1.5,1.5,()=>.14,(x,z)=>mul([.23,.22,.21],.85+R()*.3),2);
  for(let z=0;z<ZP;z+=4)K.box(sd*3.6,0,z+2,.2,.16,4,[.4,.39,.38],0);
  K.grid(sd*6.6-(sd>0?0:5),sd*6.6+(sd>0?5:0),0,ZP,2.5,2.5,()=>.1,(x,z)=>mul([.05,.08,.05],.6+R()*.7),1);}
 for(let z=1;z<ZP;z+=6)K.box(0,0,z,.14,.03,2.2,[.7,.66,.45]);
 for(const sd of side){let z=-2;while(z<ZP){const len=9+R()*6,h=10+R()*14,col=bpal[Math.floor(R()*bpal.length)],x=sd*(10.5+R()*1.6),w=7+R()*3,z1=Math.min(ZP+4,z+len);
   K.box(x+sd*w*.5,0,(z+z1)/2,w,h,z1-z,col);K.box(x-sd*.25,h-.5,(z+z1)/2,.9,.5,z1-z+.4,mul(col,1.2));K.box(x+sd*w*.5,h,(z+z1)/2,w*.7,1.2,(z1-z)*.8,mul(col,.7));
   const xw=x-sd*0,nx=-sd;a3windows(K,R,xw,nx,z+.3,z1-.3,3.6,h-.6,{lit:neon?.55:.3,litc:[1.5,1.05,.6],dark:[.035,.05,.08],sill:[.35,.33,.3]});
   // первый этаж: витрины, двери, козырьки
   for(let q=z+1;q<z1-2.5;q+=3.4+R()*1.5){const lit=R()<.6;K.quad([xw+nx*.04,.35,q],[xw+nx*.04,.35,q+2.3],[xw+nx*.04,2.7,q+2.3],[xw+nx*.04,2.7,q],lit?mul(neon?[R()<.5?1.2:.3,.5,R()<.5?1.3:.4]:[1.5,1.1,.6],.8+R()*.5):[.04,.05,.07],lit?4:0);if(lit&&R()<.8)K.light(xw+nx*.5,1.6,q+1.1,neon?[.9,.4,1]:[.8,.6,.35],.5,6,9);K.box(xw+nx*.5,2.9,q+1.15,1.0,.12,2.8,mul(col,.5));}
   if(R()<.7)for(let q=z+2;q<z1-2;q+=4.5)K.box(xw+nx*.5,h*.5+R()*3,q,1.1,.07,1.8,[.1,.1,.1]);
   z=z1+R()*.8;}}
 for(const sd of side)for(let z=1.5;z<ZP;z+=7.5+R()*3){a3tree(K,R,sd*5.7,z,4.2+R()*1.5,mul([.08,.16,.07],.8+R()*.5));}
 for(const sd of side){let z=R()*8;while(z<ZP-5){a3car(K,R,sd*2.45,z,sd>0?0:Math.PI,mul([[.3,.05,.05],[.05,.1,.22],[.18,.18,.2],[.04,.08,.06],[.4,.4,.38]][Math.floor(R()*5)],.8+R()*.4),{head:R()<.1&&sd<0});z+=6+R()*9;}}
 for(const sd of side)for(let z=3;z<ZP;z+=9){K.lathe(sd*3.5,.14,z,[[0,.1],[.7,.1]],6,[.5,.45,.15],0);K.box(sd*5,.14,z+3,.6,.9,.6,[.1,.14,.1]);}
 for(let i=0;i<ZP/sp;i++){const z=(2+i*sp)%ZP;K.cat([-4.2,7.2,z],[4.2,7.3,z],.5,6,.04,[.03,.03,.03]);}
 if(neon)for(const sd of side)for(let z=3;z<ZP;z+=9+R()*5){const c=[[1.6,.2,.9],[.2,1.2,1.6],[1.6,1.1,.2]][Math.floor(R()*3)];K.box(sd*9.4,4+R()*3,z,.15,.8,2.6,c,4);K.glow(sd*9.2,4.5,z,1.8,mul(c,.35));K.light(sd*8.8,4.5,z,mul(c,.6),.9,10,16);}
 if(neon)for(let z=6;z<ZP;z+=24){K.lathe(-2.2,0,z,[[0,.1],[4.8,.1]],5,[.1,.1,.1]);K.box(-2.2,4.4,z,.3,1.2,.3,[.06,.06,.06]);K.box(-2.2,5.1,z,.18,.18,.12,[.2,1.8,.4],4);K.box(-2.2,4.7,z,.18,.18,.12,[.1,.1,.1],0);K.glow(-2.2,5.1,z,.9,[.05,.4,.1]);}
 // мусор, урны, люки, плакаты
 for(let i=0;i<22;i++){const sd=side[i%2];K.box(sd*(3.8+R()*2),.14,R()*ZP,.25+R()*.2,.2+R()*.5,.25+R()*.3,[.2,.2,.18],0,R()*3);}
 for(let z=0;z<ZP;z+=8)K.lathe(R()*2.4-1.2,0,z+R()*6,[[0,.5],[.03,.5]],10,[.03,.03,.035],0);}

/* ---------- 2. двор с фонарём ---------- */
function a3yard(K,R,S){const lc=v3c(S.tod.lamp),pan=[[.5,.48,.43],[.42,.44,.47],[.5,.4,.33]];
 K.light(1.5,6.4,10,mul(lc,1),2.4,22,24);K.light(-6,4.8,30,lc,1.3,14,22);K.light(7,4.8,40,lc,1.2,14,22);
 a3lamp(K,R,2.45,10,1,{c:lc,I:0,h:6.6,k:1,r:1});a3lamp(K,R,-5,30,1,{c:lc,I:0,h:5.0});a3lamp(K,R,8,40,-1,{c:lc,I:0,h:5.0});
 K.glow(1.5,6.4,10,3.2,mul(lc,.7));
 K.grid(-14,14,0,ZP,2,2,(x,z)=>.03*Math.sin(x*.5+z*.4),(x,z)=>Math.abs(x)<9?mul([.07,.07,.075],.8+R()*.4):mul([.06,.09,.05],.7+R()*.5),3);
 K.grid(-14,-9,0,ZP,2.5,2.5,()=>.12,()=>mul([.06,.1,.05],.7+R()*.5),1);K.grid(9,14,0,ZP,2.5,2.5,()=>.12,()=>mul([.06,.1,.05],.7+R()*.5),1);
 for(const sd of[-1,1]){const x=sd*17,w=14,col=mul(pan[Math.floor(R()*3)],.9);let z=-3;while(z<ZP){const len=22,h=16;const z1=Math.min(ZP+6,z+len);
   K.box(x,0,(z+z1)/2,w,h,z1-z,col);K.box(x-sd*7.1,h,(z+z1)/2,.5,.5,z1-z,mul(col,1.2));
   for(let q=z+2;q<z1-2;q+=2.9){K.box(x-sd*6.9,0,q,.06,h,.08,mul(col,.6));}
   a3windows(K,R,x-sd*7,-sd,z+.3,z1-.3,2.6,h-.4,{cw:1.25,ch:1.3,sx:2.9,sy:3.0,lit:.32,litc:[1.5,1.1,.65],dark:[.04,.05,.08],sill:[.42,.4,.38]});
   for(let q=z+3;q<z1-3;q+=2.9*2)for(let y=4.5;y<h-1;y+=3){if(R()<.7)K.box(x-sd*7.4,y,q+1,.9,.9,2.4,[.2,.2,.22]);}
   const dz=z+6+R()*5;K.box(x-sd*7.4,0,dz,.7,2.4,1.6,[.12,.1,.09]);K.quad([x-sd*7.08,0,dz-.7],[x-sd*7.08,0,dz+.7],[x-sd*7.08,2.2,dz+.7],[x-sd*7.08,2.2,dz-.7],[1.4,1.0,.55],4);K.box(x-sd*7.9,2.5,dz,1.6,.15,2.6,[.14,.14,.15]);K.light(x-sd*7.4,2.2,dz,[1,.75,.4],.9,6,10);K.glow(x-sd*7.3,2.4,dz,1.3,[.35,.25,.12]);
   z=z1;}}
 for(const sd of[-1,1])for(let z=2;z<ZP-3;z+=2.7+R()*.4){if(R()<.72)a3car(K,R,sd*5.6,z,Math.PI/2*(R()<.5?1:-1)*.0+ (sd>0?0:Math.PI),mul([[.3,.05,.05],[.05,.1,.22],[.2,.2,.22],[.35,.35,.3],[.04,.12,.08]][Math.floor(R()*5)],.8+R()*.4),{head:R()<.12});}
 for(let k=0;k<3;k++){const z=14+k*1.3,x=-6.6;K.box(x,0,z,.9,1.05,.8,[.06,.2,.08]);K.box(x,1.05,z,.95,.07,.85,[.05,.14,.06]);}
 K.box(-6.7,0,24,1.6,1.4,3,[.12,.22,.12]);K.box(-6.7,1.4,24,1.7,.1,3.1,[.1,.1,.1]);
 // детская площадка: качели, песочница, горка
 const sx=4.8,sz=20;for(const dx of[-1.2,1.2]){K.beam([sx+dx,0,sz-.8],[sx+dx*.6,2.4,sz],.1,[.6,.15,.1]);K.beam([sx+dx,0,sz+.8],[sx+dx*.6,2.4,sz],.1,[.6,.15,.1]);}K.beam([sx-.8,2.4,sz],[sx+.8,2.4,sz],.1,[.6,.15,.1]);
 for(const dx of[-.4,.4]){K.beam([sx+dx,2.4,sz],[sx+dx,.55,sz],.02,[.05,.05,.05]);K.box(sx+dx,.5,sz,.4,.06,.2,[.3,.2,.1]);}
 K.box(3,0,26,2.4,.25,2.4,[.3,.25,.15]);K.box(3,0.01,26,2.1,.28,2.1,[.35,.32,.22]);
 K.box(-3,.45,14,1.8,.08,.5,[.3,.2,.1]);K.box(-3.7,0,14,.1,.45,.4,[.1,.1,.1]);K.box(-2.3,0,14,.1,.45,.4,[.1,.1,.1]);
 for(let i=0;i<14;i++)a3tree(K,R,(R()<.5?-1:1)*(8.5+R()*3),R()*ZP,5+R()*4,mul([.08,.15,.06],.7+R()*.7),{pine:R()<.15});
 for(const x of[-9,9])for(let z=0;z<ZP;z+=1.6)K.beam([x,0,z],[x,.9,z],.05,[.1,.1,.1]);K.beam([-9,.9,0],[-9,.9,ZP],.04,[.1,.1,.1]);K.beam([9,.9,0],[9,.9,ZP],.04,[.1,.1,.1]);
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
 for(let i=0;i<ZP/16;i++){const z=i*16+5;const x=tx(z)-2.2;K.lathe(x,0,z,[[0,.14],[5.4,.1]],6,[.14,.1,.07]);K.beam([x-.9,5.1,z],[x+.9,5.1,z],.08,[.14,.1,.07]);}
 for(let i=0;i<ZP/16-1;i++)K.cat([tx(i*16+5)-3.1,5.1,i*16+5],[tx(i*16+21)-3.1,5.1,i*16+21],.5,6,.03,[.03,.03,.03]);
 // вышка вдали
 {const x=9,z=ZP-2,H=44,bb=3;const at=(k,f)=>[x+[-1,1,0][k]*(bb*(1-f)+.4)*.5*(k===2?0:1),H*f,z+(k===2?1:-.5)*(bb*(1-f)+.4)*.6];for(let k=0;k<3;k++)K.beam(at(k,0),at(k,1),.28,[.05,.05,.06]);
  for(let i=0;i<14;i++){const f=i/14,f2=(i+1)/14;for(let k=0;k<3;k++){const n=(k+1)%3;K.beam(at(k,f),at(n,f2),.1,[.05,.05,.06]);K.beam(at(n,f),at(k,f2),.1,[.05,.05,.06]);}}
  for(const f of[.5,.8,1]){K.box(x,H*f,z+.1,.3,.3,.3,[1.8,.12,.08],4);K.glow(x,H*f,z+.1,2.2,[.7,.05,.03]);}}
 for(let i=0;i<18;i++){const x=(R()<.5?-1:1)*(18+R()*18),z=R()*ZP;a3tree(K,R,x,z,6+R()*6,mul([.06,.1,.06],.7+R()*.6),{pine:R()<.45});}
 for(let i=0;i<30;i++)a3tree(K,R,(R()<.5?-1:1)*(34+R()*8),R()*ZP,8+R()*6,[.04,.07,.05],{pine:R()<.5});
 for(let z=0;z<ZP;z+=2.4){K.beam([6,0,z],[6,.9,z],.08,[.12,.09,.06]);}K.beam([6,.85,0],[6,.85,ZP],.03,[.1,.1,.1]);K.beam([6,.5,0],[6,.5,ZP],.03,[.1,.1,.1]);
 K.box(-8,0,10,3,2.2,3.6,[.2,.12,.1]);K.tri([-9.7,2.2,8],[-6.3,2.2,8],[-8,3.4,8],[.14,.09,.08]);K.tri([-9.7,2.2,12],[-6.3,2.2,12],[-8,3.4,12],[.14,.09,.08]);K.quad([-9.7,2.2,8],[-9.7,2.2,12],[-8,3.4,12],[-8,3.4,8],[.12,.08,.07]);K.quad([-6.3,2.2,8],[-6.3,2.2,12],[-8,3.4,12],[-8,3.4,8],[.1,.07,.06]);
 K.quad([-6.48,.8,9.2],[-6.48,.8,10.8],[-6.48,1.8,10.8],[-6.48,1.8,9.2],[1.6,1.1,.5],4);K.light(-6,1.4,10,[1,.7,.35],1.0,8,12);K.glow(-6.3,1.3,10,1.8,[.4,.25,.12]);
 for(let i=0;i<5;i++){const x=R()*20-6,z=R()*ZP;K.lathe(x,0,z,[[0,.0],[0,.9],[.9,.9],[.9,0]],8,[.22,.2,.1],0,R(),0,.5);}}

/* ---------- 4. рельсы из окна поезда ---------- */
function a3rails(K,R,S){const bal=[.16,.15,.14],ss=v3c(S.tod.glow);
 K.grid(-60,60,0,ZP,3,2.4,(x,z)=>x>-2&&x<9?-.012*Math.abs(x-3)+(Math.abs(x-3)>4.5?-.5*(Math.abs(x-3)-4.5):0):-0.5+.35*Math.sin(x*.08+z*.12),(x,z)=>mul(x>-3&&x<10?[.15,.14,.13]:[.12,.17,.08],.7+R()*.6),1);
 for(const x0 of[4.5,0]){K.grid(x0-2.2,x0+2.2,0,ZP,1.1,1.2,()=>.1,()=>mul(bal,.7+R()*.7),2);for(const s of[-.72,.72])K.beam([x0+s,.22,0],[x0+s,.22,ZP],.1,[.38,.36,.34]);
  for(const s of[-.72,.72])K.beam([x0+s,.17,0],[x0+s,.17,ZP],.16,[.12,.1,.09]);
  for(let z=.3;z<ZP;z+=.62)K.box(x0,.08,z,2.5,.14,.24,[.1,.07,.05]);}
 for(let z=0;z<ZP;z+=12){const x=2.6;K.beam([x,0,z],[x,6.2,z],.22,[.14,.15,.16]);K.beam([x,5.4,z],[x+4.6,5.9,z],.1,[.14,.15,.16]);K.beam([x,6.0,z],[x+4.6,5.9,z],.08,[.14,.15,.16]);K.box(x+4.5,5.5,z,.3,.3,.3,[.5,.5,.45]);K.cat([x+4.5,5.8,z],[x+4.5,5.8,z+12],.25,6,.03,[.03,.03,.03]);K.cat([x+4.5,5.3,z],[x+4.5,5.3,z+12],.5,6,.03,[.03,.03,.03]);
  K.box(x,0,z,.7,.5,.7,[.2,.2,.2]);}
 for(let z=0;z<ZP;z+=24){K.beam([8,0,z+3],[8,7,z+3],.2,[.1,.08,.06]);K.beam([7,6.3,z+3],[9,6.3,z+3],.1,[.1,.08,.06]);K.beam([7.2,6.9,z+3],[8.8,6.9,z+3],.1,[.1,.08,.06]);}
 K.cat([8,6.3,3],[8,6.3,27],.7,8,.03,[.03,.03,.03]);K.cat([8,6.3,27],[8,6.3,51],.7,8,.03,[.03,.03,.03]);
 K.box(9,0,10,.3,2.6,.3,[.1,.1,.1]);K.box(9,2.4,10,.4,.9,.3,[.1,.1,.1]);K.box(9.01,2.8,10,.14,.14,.1,[1.7,.15,.1],4);K.glow(9.2,2.9,10,1.4,[.5,.04,.03]);
 a3shrubs(K,R,6,11,0,ZP,34,[.08,.14,.06]);a3shrubs(K,R,-3,-1,0,ZP,16,[.08,.14,.06]);
 a3tufts(K,R,-3,12,0,ZP,420,[.16,.2,.1],.8);
 for(let i=0;i<26;i++)a3tree(K,R,(R()<.5?-1:1)*(13+R()*5)+4,R()*ZP,8+R()*7,mul([.07,.13,.06],.7+R()*.6),{pine:R()<.35});
 for(let i=0;i<ZP/24;i++){const z=10+i*24,e=a3pylon(K,24,z,26,[.05,.05,.055],{arms:[.6,.8],len:4}),e2=a3pylon(K,24,z+24,26,[.05,.05,.055],{arms:[.6,.8],len:4});for(let k=0;k<e.length;k++)K.cat(e[k],e2[k],1.5,8,.05,[.03,.03,.03]);}
 K.box(26,0,30,6,3.5,8,[.25,.18,.14]);K.box(26,3.5,30,6.4,.4,8.4,[.1,.08,.07]);K.quad([22.98,.8,28],[22.98,.8,29.6],[22.98,2.4,29.6],[22.98,2.4,28],[1.5,1.1,.55],4);K.light(22.6,1.5,29,[1,.7,.35],1,8,12);
 for(let z=0;z<ZP;z+=3)K.beam([-5,0,z],[-5,1.1,z],.07,[.1,.1,.1]);K.beam([-5,1,0],[-5,1,ZP],.03,[.1,.1,.1]);}

/* ---------- 5. часовня и кресты (ч/б) ---------- */
function a3grave(K,R,S){const st=[[.36,.35,.34],[.3,.3,.3],[.4,.39,.37]],px=z=>.9*Math.sin(z/ZP*6.2832+.7);
 K.grid(-30,30,0,ZP,2.5,2,(x,z)=>.06*Math.sin(x*.4+z*.5)+.1*Math.sin(x*.12),(x,z)=>mul(Math.abs(x-px(z))<1.2?[.19,.17,.15]:[.08,.1,.07],.7+R()*.7),1);
 for(let z=0;z<ZP;z+=1.5){const a=px(z),b=px(z+1.5);K.quad([a-1.1,.07,z],[a+1.1,.07,z],[b+1.1,.07,z+1.5],[b-1.1,.07,z+1.5],mul([.22,.2,.18],.7+R()*.5),2);}
 a3tufts(K,R,-14,14,0,ZP,900,[.1,.13,.08],.55);
 for(const sd of[-1,1])for(let z=1;z<ZP;z+=1.9+R()*1.6){const x=sd*(2.1+R()*4.5)+px(z)*.3,c=mul(st[Math.floor(R()*3)],.7+R()*.6),ty=Math.floor(R()*5),h=1.0+R()*1.4,tw=(R()-.5)*.14;
  K.box(x,0,z,.6,.12,1.9,mul(c,.8),0,tw);K.blob(x,.1,z+.3,.35,.14,.9,[.08,.1,.07],6,.3);
  if(ty===0||ty===1){K.box(x,0,z-.7,.28,h,.22,c,0,tw);K.box(x,h*.68,z-.7,.85,.2,.22,c,0,tw);}
  else if(ty===2){K.box(x,0,z-.7,.6,h*.8,.2,c,0,tw);K.lathe(x,h*.8,z-.7,[[0,.3],[.12,.22],[.2,0]],7,c,0,0,0,.5);}
  else if(ty===3){K.box(x,0,z-.7,.35,h*.7,.3,c,0,tw);K.box(x,h*.7,z-.7,.5,.1,.4,mul(c,.8));K.box(x,h*.78,z-.7,.2,.5,.2,c,0,tw);K.box(x,h*.92,z-.7,.55,.16,.2,c,0,tw);}
  else {K.box(x,0,z-.7,.3,h*.55,.3,c,0,tw);K.box(x,h*.55,z-.7,.2,.9,.2,c,0,tw);K.box(x,h*.55+.55,z-.7,.7,.16,.2,c,0,tw);for(let a=0;a<8;a++){const t=a/8*6.28;K.beam([x+Math.cos(t)*.22,h*.55+.62+Math.sin(t)*.22,z-.8],[x+Math.cos(t+.8)*.22,h*.55+.62+Math.sin(t+.8)*.22,z-.8],.05,c);}}
  if(R()<.35)K.box(x+.3,0,z+.9,.28,.35,.2,[.2,.17,.15]);
  if(R()<.3)K.lathe(x+.55,0,z+.4,[[0,.12],[.22,.14],[.3,.09]],6,[.3,.28,.25]);}
 // хапель
 {const x=-9,z=30,col=[.42,.4,.38];K.box(x,0,z,6,5.2,8,col);K.box(x,5.2,z,6.4,.25,8.4,mul(col,.7));
  for(const sd of[-1,1]){K.quad([x+sd*3.1,5.2,z-4.2],[x+sd*3.1,5.2,z+4.2],[x,8,z+4.2],[x,8,z-4.2],[.09,.09,.1]);}K.tri([x-3.1,5.2,z-4.25],[x+3.1,5.2,z-4.25],[x,8,z-4.25],[.35,.34,.33]);K.tri([x-3.1,5.2,z+4.25],[x+3.1,5.2,z+4.25],[x,8,z+4.25],[.35,.34,.33]);
  K.box(x+3.4,0,z+4,1.2,5.2,1.0,col);K.box(x+3.4,0,z-4,1.2,5.2,1.0,col);K.box(x,5.0,z+4.5,2.2,2.4,2.2,col);K.lathe(x,7.2,z+4.5,[[0,1.7],[2.2,.05]],4,[.08,.08,.09],0,.78);K.box(x,9.2,z+4.5,.12,1.2,.12,[.1,.1,.1]);K.box(x,10.0,z+4.5,.6,.12,.12,[.1,.1,.1]);
  for(let i=0;i<3;i++){const zz=z-2.5+i*2.5;K.quad([x+3.12,1.3,zz-.5],[x+3.12,1.3,zz+.5],[x+3.12,3.4,zz+.5],[x+3.12,3.4,zz-.5],i===1?[1.2,1,.7]:[.04,.04,.05],i===1?4:0);K.lathe(x+3.12,3.4,zz,[[0,.5],[.4,.3],[.7,.0]],6,[.05,.05,.06],0,0,0,.1);}
  K.light(x+3.8,1.8,z,[1,.8,.5],.7,6,10);K.glow(x+3.6,2.2,z,2,[.3,.22,.12]);K.box(x+3.15,0,z+4.2,.1,2.6,1.2,[.1,.08,.07]);}
 // забор, ворота
 for(const sd of[-1,1]){for(let z=0;z<ZP;z+=1.1){K.beam([sd*9,0,z],[sd*9,1.5,z],.06,[.05,.05,.06]);K.tri([sd*9-.06,1.5,z],[sd*9+.06,1.5,z],[sd*9,1.72,z],[.05,.05,.06]);}K.beam([sd*9,1.3,0],[sd*9,1.3,ZP],.05,[.05,.05,.06]);K.beam([sd*9,.3,0],[sd*9,.3,ZP],.05,[.05,.05,.06]);}
 for(let i=0;i<7;i++){const x=(R()<.5?-1:1)*(8+R()*7),z=R()*ZP;const h=5+R()*3;K.lathe(x,0,z,[[0,.3],[h*.3,.2],[h,.08]],6,[.05,.045,.04],1,0,.3);const br=n=>{let p=[x,h*.5,z];for(let k=0;k<n;k++){const a=R()*6.28,l=1+R()*1.8,q=[p[0]+Math.cos(a)*l,p[1]+1+R(),p[2]+Math.sin(a)*l];K.beam(p,q,.14-k*.02,[.05,.045,.04]);const q2=[q[0]+Math.cos(a+1)*l*.6,q[1]+.8,q[2]+Math.sin(a+1)*l*.6];K.beam(q,q2,.07,[.05,.045,.04]);p=[x,h*(.5+k*.08),z];}};br(6);}
 K.lathe(3.5,0,16,[[0,.2],[.2,.2]],6,[.3,.28,.25]);{const x=3.5,z=16;K.box(x,0,z,1.6,.4,1.2,[.32,.3,.28]);K.box(x,.4,z,.25,3.6,.25,[.36,.34,.32]);K.box(x,2.9,z,1.4,.22,.25,[.36,.34,.32]);K.blob(x,3.3,z,.2,.25,.2,[.35,.33,.3],5,.1);}
 for(let i=0;i<10;i++)K.lathe((R()<.5?-1:1)*(1.8+R()*3),0,R()*ZP,[[0,.12],[.28,.07]],5,[.9,.9,.85],0);}

/* ---------- 6. лес на солнце ---------- */
function a3forest(K,R,S){const bark=[.2,.15,.1],px=z=>1.6*Math.sin(z/ZP*6.2832+.3),sun=v3c(S.tod.glow);
 K.grid(-26,26,0,ZP,2.4,2,(x,z)=>.35*Math.sin(x*.21+z*.27)+.25*Math.sin(z/ZP*6.2832*2+x*.1),(x,z)=>mul(Math.abs(x-px(z))<1?[.2,.16,.1]:[.09,.16,.06],.7+R()*.8),1);
 for(let z=0;z<ZP;z+=1.2){const a=px(z),b=px(z+1.2);K.quad([a-.9,.15,z],[a+.9,.15,z],[b+.9,.15,z+1.2],[b-.9,.15,z+1.2],mul([.26,.2,.12],.7+R()*.6),3);}
 a3tufts(K,R,-18,18,0,ZP,900,[.1,.22,.08],.9);
 for(let i=0;i<52;i++){let x=(R()<.5?-1:1)*(1.8+R()*14),z=R()*ZP;if(Math.abs(x-px(z))<1.4)x+=3.2*(x>0?1:-1);const h=13+R()*8,rr=.3+R()*.3,l=(R()-.5)*.08;
  K.lathe(x,0,z,[[0,rr*1.8],[.5,rr*1.2],[h*.4,rr],[h*.8,rr*.7],[h,rr*.5,h*l]],7,mul(bark,.7+R()*.7),1,R()*6,.15);
  for(let k=0;k<3;k++){const a=R()*6.28,y=h*(.55+R()*.3);K.beam([x+h*l*y/h,y,z],[x+Math.cos(a)*2.2,y+1.4,z+Math.sin(a)*2.2],.14,mul(bark,.8));}
  const cx=x+h*l;for(let k=0;k<3;k++)K.blob(cx+(R()-.5)*3,h+R()*2.5,z+(R()-.5)*3,2.2+R()*1.6,1.6+R()*1.2,2.2+R()*1.6,mul([.2,.42,.14],.8+R()*.9),7,.45);}
 for(let i=0;i<46;i++){const x=(R()<.5?-1:1)*(1+R()*13),z=R()*ZP;if(Math.abs(x-px(z))<1.2)continue;const n=5+Math.floor(R()*3),c=mul([.08,.22,.07],.6+R()*.8);for(let k=0;k<n;k++){const a=k/n*6.28+R()*.4,l=.7+R()*.5;K.tri([x,0,z],[x+Math.cos(a+.25)*.14,.05,z+Math.sin(a+.25)*.14],[x+Math.cos(a)*l,.6+R()*.3,z+Math.sin(a)*l],c,1);}}
 for(let i=0;i<8;i++){const x=(R()<.5?-1:1)*(2+R()*10),z=R()*ZP,a=R()*3;K.beam([x,.25,z],[x+Math.cos(a)*4,.3,z+Math.sin(a)*4],.5,mul(bark,.8));K.lathe(x,0,z,[[0,.0],[.2,.24],[.4,.0]],6,[.09,.2,.07],1);}
 for(let i=0;i<24;i++)K.blob((R()<.5?-1:1)*(1.5+R()*12),.2,R()*ZP,.4+R()*.8,.3+R()*.4,.4+R()*.8,mul([.22,.22,.2],.6+R()*.6),6,.5);
 for(let i=0;i<9;i++){const x=(R()-.5)*24,z=R()*ZP;const a=[x+6,24,z+9],b=[x,0,z];K.ray(a,b,.5+R()*.5,2.4+R()*1.6,[0,0,0],mul(sun,.09+R()*.07));}
 for(let i=0;i<140;i++){const x=(R()-.5)*30,z=R()*ZP;K.glow(x,.4+R()*4,z,.1+R()*.08,mul(sun,.9));}}

/* ---------- 7. мостки у воды ---------- */
function a3dock(K,R,S){const sun=v3c(S.tod.glow),sx=(S.sunX||0);
 K.set('main');K.bakeOn(false);
 K.grid(-70,70,-8,96,3.5,3.5,()=>0,(x,z)=>mul([.1,.19,.22],.8+R()*.4),7);
 K.grid(-70,70,84,110,5,4,(x,z)=>3.5*Math.max(0,Math.sin(x*.07+1)*.5+.5)*(1-Math.abs(z-95)/16)+.4*Math.sin(x*.4),(x,z)=>mul([.04,.07,.05],.7+R()*.7),0);
 for(let i=0;i<70;i++)a3tree(K,R,(R()-.5)*120,86+R()*20,5+R()*5,[.03,.06,.04],{pine:R()<.6});
 K.bakeOn(true);
 for(let z=0;z<42;z+=.26){K.box(0,.38,z+.13,2.3,.06,.23,mul([.34,.24,.15],.7+R()*.6));}
 for(const s of[-1,1]){K.box(s*1.05,.1,21,.14,.28,42,[.25,.17,.1]);K.box(s*1.05,.0,21,.14,.12,42,[.2,.14,.09]);}
 for(let z=0;z<42;z+=3){for(const s of[-1,1]){K.lathe(s*1.05,-1.6,z,[[0,.17],[1.9,.15],[2.1,.12]],6,[.15,.1,.07],1,R()*6,.2);K.beam([s*1.05,.95,z],[s*1.05,.4,z],.05,[.2,.14,.1]);}}
 for(const s of[-1,1])for(let z=0;z<42;z+=3){K.beam([s*1.05,.95,z],[s*1.05,.95,z+3],.04,[.5,.45,.35]);K.beam([s*1.05,.95,z],[s*1.05,.7,z+1.5],.02,[.4,.35,.3]);}
 for(const z of[6,18,28]){K.lathe(1.2,.4,z,[[0,.12],[.35,.1],[.38,.16],[.42,.12]],6,[.12,.1,.08]);}
 // лодка
 {const x=3.3,z=14;K.box(x,-.1,z,1.3,.1,3.2,[.3,.22,.14],0,.1);K.beam([x-.65,.3,z-1.6],[x-.7,-.05,z],.06,[.3,.22,.14]);K.beam([x+.65,.3,z-1.6],[x+.7,-.05,z],.06,[.3,.22,.14]);K.box(x-.65,0,z,.08,.4,3,[.32,.24,.15],0,.1);K.box(x+.65,0,z,.08,.4,3,[.32,.24,.15],0,.1);K.beam([x,.2,z+1.5],[1.1,.8,z+2],.03,[.5,.45,.35]);}
 // фигура на краю
 {const x=0,z=37;const c=[.01,.01,.012];K.blob(x,1.62,z,.12,.14,.12,c,6,.2);K.box(x,.8,z,.42,.7,.22,c);K.box(x-.12,0,z,.14,.82,.16,c);K.box(x+.12,0,z,.14,.82,.16,c);K.beam([x-.28,1.45,z],[x-.3,.82,z],.09,c);K.beam([x+.28,1.45,z],[x+.3,.82,z],.09,c);}
 for(let i=0;i<46;i++){const x=(R()<.5?-1:1)*(4+R()*10),z=R()*36;for(let k=0;k<4;k++)K.beam([x+k*.12,-.2,z],[x+k*.12+(R()-.5)*.3,1.5+R()*.7,z+(R()-.5)*.2],.03,[.09,.12,.05],1);K.lathe(x,1.5,z,[[0,.05],[.3,.05],[.35,0]],5,[.2,.12,.07]);}
 // солнечная дорожка
 K.bakeOn(false);for(let i=0;i<220;i++){const z=6+R()*70,x=sx*z*2.2+(R()-.5)*(3+z*.12);K.addQuad([x-.5,.02,z],[x+.5,.02,z],[x+.5,.02,z+.14],[x-.5,.02,z+.14],mul(sun,.25+R()*.6));}
 K.strip([sx*6*2.2,.03,5],[sx*80*2.2,.03,80],.8,9,mul(sun,.35),[0,0,0]);K.bakeOn(true);}

/* ---------- 8. салон ночного автобуса ---------- */
function a3bus(K,R,S){a3street(K,R,S,{neon:true});
 K.set('int');K.bakeOn(false);const lc=[1.4,1.25,1.05];
 K.box(0,-.05,0,2.7,.05,24,[.06,.06,.065]);K.box(0,2.45,0,2.7,.06,24,[.2,.2,.21]);
 for(const sd of[-1,1]){K.box(sd*1.33,0,0,.1,.95,24,[.14,.14,.16]);K.box(sd*1.33,2.05,0,.1,.5,24,[.14,.14,.16]);for(let z=-11;z<=11;z+=1.3)K.box(sd*1.3,.9,z,.14,1.2,.12,[.1,.1,.11]);K.box(sd*1.28,.9,0,.08,.05,24,[.04,.04,.04]);K.box(sd*1.28,2.0,0,.08,.05,24,[.04,.04,.04]);}
 for(const z of[-8,-4,0,4,8])K.box(0,2.38,z,.5,.04,2.2,lc,4);
 for(let z=-11;z<=11;z+=2){const sd=R()<.5?-1:1;K.beam([sd*.5,2.1,z],[sd*.5,.55,z],.04,[.55,.55,.58]);}
 K.beam([.0,2.2,-12],[.0,2.2,12],.05,[.5,.5,.55]);
 for(let z=-10.5;z<=11;z+=1.2){for(const sd of[-1,1]){const x=sd*.85,col=R()<.5?[.07,.1,.2]:[.2,.06,.06];K.box(x,.0,z,.5,.45,.5,col);K.box(x,.45,z+(.2),.5,.7,.1,col);K.box(x,1.05,z+.2,.32,.2,.08,mul(col,1.2));K.box(x+sd*.22,0,z,.06,.5,.4,[.05,.05,.05]);}}
 K.bakeOn(true);K.set('main');
 for(let k=0;k<4;k++)K.glow(0,2.3,-8+k*4,.9,[.2,.17,.12]);}

/* ---------- сборка мира, камера, рендер ---------- */
const A3SKY={street:null,yard:null,field:null,rails:null,grave:null,forest:null,dock:null,bus:null};
function a3cfg(S){const T=S.tod,n=S.todName,fillMap={night:[.34,.38,.54],blue:[.5,.58,.78],dusk:[.74,.56,.52],over:[.9,.95,.95],day:[.95,.98,.95],sun:[.95,.86,.72]};
 const fill=fillMap[n].slice();if(S.name==='bus'){fill[0]*=.8;fill[1]*=.8;fill[2]*=.85;}
 const dens={night:.036,blue:.03,dusk:.026,over:.026,day:.02,sun:.018}[n]*(S.name==='grave'?1.15:S.name==='forest'?1.2:1)*(S.name==='dock'?.6:1);
 const hz=mixc(v3c(T.fog),v3c(T.hor),.7);
 return {haze:hz,sky:v3c(T.top),hor:v3c(T.hor),sunCol:v3c(T.glow),sunI:{night:.0,blue:.3,dusk:1,over:.35,day:.55,sun:1.2}[n]*((S.name==='dock'||S.name==='forest')?1.1:1),fill,dens,sunD:[S.sunX*2.4,.14+S.sunH,.97],
  env:2};}
function a3build(S){const R=rng(hash(S.seed+'@3d')),lights=[],K=a3kit(R,lights);
 ({street:a3street,yard:a3yard,field:a3field,rails:a3rails,grave:a3grave,forest:a3forest,dock:a3dock,bus:a3bus})[S.name](K,R,S);
 if(S.hook==='train')a3train(K,rng(hash(S.seed+'@train')),72,S.name==='rails'?4.5:16);
 const F=a=>new Float32Array(a);
 return {main:F(K.sets.main.s),mainA:F(K.sets.main.a),int:F(K.sets.int.s),intA:F(K.sets.int.a),train:F(K.sets.train.s),trainA:F(K.sets.train.a),lights,tris:K.tris.n,objs:K.tris.objs,per:S.name!=='dock'};}
function a3stats(A){const m=A.mesh;return m?{tris:Math.round((m.main.length+m.mainA.length)/30*(m.per?3:1)+(m.int.length+m.intA.length)/30),objs:m.objs}:null;}
function a3cam(P,sh,t,W,H,fx,fy){const A=P.atmo,S=A.S,u=t-sh.a,h=LOCH[S.name],ph=sh.ph;
 const walk=['street','field','grave','forest','yard','dock'].includes(S.name),bpmS=(P.bpm||120)/60;
 const bob=walk?Math.abs(Math.sin(u*Math.PI*1.8+ph))*.035:Math.sin(u*40+ph)*.004,br=Math.sin(u*bpmS*Math.PI+ph)*.004;
 const z=sh.z0+LOCV[S.name]*sh.vk*u;
 const x=sh.x0+Math.sin(u*.21+ph)*.25+(walk?Math.sin(u*Math.PI*.9+ph)*.04:0);
 const yaw=sh.yaw+Math.sin(u*.33+ph)*.03+Math.sin(u*1.7+ph*2)*.006+(walk?Math.sin(u*Math.PI*.9)*.01:0);
 const pitch=Math.atan((2*sh.hy-1)/fy)+Math.sin(u*.45+ph*3)*.012+br+(S.name==='rails'?Math.sin(u*23)*.002:0);
 const at=[x,h+bob+(S.name==='bus'?Math.sin(u*31)*.003:0),z];
 const cp=Math.cos(pitch),dir=[Math.sin(yaw)*cp,Math.sin(pitch),Math.cos(yaw)*cp];
 const hl=Math.hypot(dir[0],dir[2])||1,right=[dir[2]/hl,0,-dir[0]/hl],up=[dir[1]*right[2]*0-(dir[2]*right[1]-dir[1]*right[2])*0,0,0];
 const r=right,d=dir,u2=[d[1]*r[2]-d[2]*r[1],d[2]*r[0]-d[0]*r[2],d[0]*r[1]-d[1]*r[0]];
 return {at,dir,right:r,up:u2};}
const A3=document.createElement('canvas');
function a3glInit(){if(fwCache===null){try{fwCache=setupFront()||false;}catch(e){console.error('World renderer:',e.message);fwCache=false;}}return fwCache;}
function atmoScene(P,sh,t,g,W,H,Sy){
 const A=P.atmo,S=A.S,C=A.cfg||(A.cfg=a3cfg(S)),fc=a3glInit();
 if(!fc){const q=g.createLinearGradient(0,0,0,H);q.addColorStop(0,rgbs(S.tod.top));q.addColorStop(.65,rgbs(S.tod.hor));q.addColorStop(1,rgbs(S.tod.ground));g.fillStyle=q;g.fillRect(0,0,W,H);return;}
 const {screen,gl,ps,pm,skyBuf}=fc;if(screen.width!==W||screen.height!==H){screen.width=W;screen.height=H;}gl.viewport(0,0,W,H);
 if(!A.mesh){A.mesh=a3build(S);A.bufs={};for(const k of['main','mainA','int','intA','train','trainA']){const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,A.mesh[k],gl.STATIC_DRAW);A.bufs[k]=b;}A.gl=gl;}
 const fx=1.0*sh.zoom,fy=fx*W/H,cam=a3cam(P,sh,t,W,H,fx,fy),{at,dir,right,up}=cam;
 const vec=(prog,id,v)=>{const a=gl.getUniformLocation(prog,id);if(a!==null)gl.uniform3fv(a,v)},num=(prog,id,v)=>{const a=gl.getUniformLocation(prog,id);if(a!==null)gl.uniform1f(a,v)};
 const base=prog=>{gl.useProgram(prog);vec(prog,'dir',dir);vec(prog,'right',right);vec(prog,'up',up);vec(prog,'haze',C.haze);num(prog,'env',C.env);num(prog,'tm',t);gl.uniform2f(gl.getUniformLocation(prog,'projection'),fx,fy);vec(prog,'gradeTone',[1,1,1]);num(prog,'gradeLift',0);num(prog,'gradeContrast',1.03);num(prog,'gradeSat',1);};
 const attr=(prog,id,n,step,off)=>{const i=gl.getAttribLocation(prog,id);gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,gl.FLOAT,false,step,off);return i;};
 gl.disable(gl.DEPTH_TEST);gl.disable(gl.BLEND);gl.depthMask(true);gl.clearColor(C.haze[0],C.haze[1],C.haze[2],1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 base(ps);vec(ps,'sky',C.sky);vec(ps,'lamp',C.sunCol);{const a=gl.getUniformLocation(ps,'sunv');if(a!==null)gl.uniform4f(a,C.sunD[0]+Math.sin(t*.1)*0,C.sunD[1],C.sunD[2],C.sunI);}vec(ps,'suncol',C.sunCol);num(ps,'skyk',1);
 gl.bindBuffer(gl.ARRAY_BUFFER,skyBuf);const a0=attr(ps,'p',2,0,0);gl.drawArrays(gl.TRIANGLES,0,6);gl.disableVertexAttribArray(a0);
 gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);base(pm);vec(pm,'eye',at);vec(pm,'fill',C.fill);vec(pm,'spot',[0,0,0]);vec(pm,'local',[0,-999,0]);vec(pm,'localColor',[0,0,0]);num(pm,'density',C.dens);num(pm,'finish',0);num(pm,'act',0);vec(pm,'pivot',[0,0,0]);num(pm,'gate',0);num(pm,'pendulum',0);num(pm,'release',0);
 const zsU=gl.getUniformLocation(pm,'zs'),addk=gl.getUniformLocation(pm,'addk');
 const drawSet=(key,zs,n)=>{gl.bindBuffer(gl.ARRAY_BUFFER,A.bufs[key]);const at_=[attr(pm,'p',3,40,0),attr(pm,'n',3,40,12),attr(pm,'base',3,40,24),attr(pm,'mat',1,40,36)];if(zsU)gl.uniform1f(zsU,zs);gl.drawArrays(gl.TRIANGLES,0,n);at_.forEach(i=>gl.disableVertexAttribArray(i));};
 const m=A.mesh,i0=m.per?Math.floor((at[2]-4)/ZP):0,tiles=m.per?[i0,i0+1,i0+2]:[0];
 if(addk)gl.uniform1f(addk,0);
 for(const i of tiles)drawSet('main',i*ZP,m.main.length/10);
 if(m.int.length){const zi=at[2];for(const k of[0]){drawSet('int',zi,m.int.length/10);}}
 const hookDt=t-P.hookT,trainOn=S.hook==='train'&&hookDt>-.2&&hookDt<3.4&&m.train.length;
 const tz=at[2]+90-(hookDt+.2)*(S.name==='rails'?45:38);
 if(trainOn)drawSet('train',tz,m.train.length/10);
 // аддитивный проход: конусы света, блики, лучи, отражения
 gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);gl.depthMask(false);if(addk)gl.uniform1f(addk,Sy.lampK*(1+.25*Sy.k));
 for(const i of tiles)drawSet('mainA',i*ZP,m.mainA.length/10);
 if(m.intA.length)drawSet('intA',at[2],m.intA.length/10);
 if(trainOn&&m.trainA.length)drawSet('trainA',tz,m.trainA.length/10);
 gl.depthMask(true);gl.disable(gl.BLEND);
 g.imageSmoothingEnabled=false;g.drawImage(screen,0,0,W,H);
 // экранные эффекты: блики ламп (проекция), пыль/снег/капли, рама окна поезда
 const pj=p=>{const q=[p[0]-at[0],p[1]-at[1],p[2]-at[2]],dz=q[0]*dir[0]+q[1]*dir[1]+q[2]*dir[2];if(dz<.6)return null;return [(.5+.5*fx*(q[0]*right[0]+q[1]*right[1]+q[2]*right[2])/dz)*W,(.5-.5*fy*(q[0]*up[0]+q[1]*up[1]+q[2]*up[2])/dz)*H,dz];};
 g.globalCompositeOperation='lighter';
 const near=[];for(const L of m.lights){for(const i of tiles){const p=pj([L.p[0],L.p[1],L.p[2]+i*ZP]);if(p&&p[2]<46&&p[0]>-40&&p[0]<W+40&&p[1]>-40&&p[1]<H+40)near.push([p,L]);}}
 near.sort((a,b)=>a[0][2]-b[0][2]);
 for(const [p,L] of near.slice(0,18)){if(L.I<.8)continue;const r=Math.min(W*.35,H*.9/(p[2]*.35+1.6))*(1+.3*Sy.k)*Math.min(1.4,L.I*.7),a=Math.min(.55,.4*L.I)*Sy.lampK*Math.max(0,1-p[2]/60);const gr=g.createRadialGradient(p[0],p[1],0,p[0],p[1],r);gr.addColorStop(0,rgbs(mul(L.c,255),a));gr.addColorStop(.3,rgbs(mul(L.c,255),a*.3));gr.addColorStop(1,rgbs(mul(L.c,255),0));g.fillStyle=gr;g.fillRect(p[0]-r,p[1]-r,r*2,r*2);}
 const sunP=pj([at[0]+C.sunD[0]*500,at[1]+C.sunD[1]*500,at[2]+C.sunD[2]*500]);
 if(sunP&&C.sunI>.5&&S.name!=='bus'){const r=H*.5,gr=g.createRadialGradient(sunP[0],sunP[1],0,sunP[0],sunP[1],r);gr.addColorStop(0,rgbs(mul(C.sunCol,255),.35*C.sunI));gr.addColorStop(.25,rgbs(mul(C.sunCol,255),.1*C.sunI));gr.addColorStop(1,rgbs(mul(C.sunCol,255),0));g.fillStyle=gr;g.fillRect(0,0,W,H);}
 g.globalCompositeOperation='source-over';
 // частицы
 const pr=A.pk||(A.pk=({street:['drop',60],yard:['dust',50],field:['dust',40],rails:['dust',12],grave:['mist',22],forest:['pollen',70],dock:['pollen',34],bus:['drop',24]})[S.name]);
 const hh=hash(S.seed+'@pk');for(let i=0;i<pr[1];i++){const f=(a,b)=>(((Math.imul(i+a,2654435761)^hh)>>>0)%1000)/1000;const x=((f(1)+(pr[0]==='drop'?0:t*.01*(f(3)-.3)))%1+1)%1,y=((f(2)+t*(pr[0]==='drop'?.5+f(4)*.6:.02+f(4)*.03))%1+1)%1,z=f(5);const sz=1+z*2;
  if(pr[0]==='drop'){g.strokeStyle='rgba(190,205,225,'+(.1+z*.2)+')';g.beginPath();g.moveTo(x*W,y*H);g.lineTo(x*W-1,y*H+5+z*8);g.stroke();}
  else{g.fillStyle=pr[0]==='pollen'?'rgba(255,240,190,'+(.2+z*.4)+')':pr[0]==='mist'?'rgba(200,205,205,'+(.05+z*.09)+')':'rgba(230,220,200,'+(.08+z*.2)+')';g.beginPath();g.arc(x*W,y*H,pr[0]==='mist'?sz*3:sz*.7,0,7);g.fill();}}
 const dH=t-P.hookT;if(dH>=0&&dH<1.6&&S.hook!=='train'){const a=Math.exp(-dH/.6);g.globalCompositeOperation='lighter';g.fillStyle='rgba(255,236,200,'+.42*a+')';g.fillRect(0,0,W,H);if(S.hook==='cars'){const x=W*(1.15-dH*.9),yy=H*(.55),gr=g.createRadialGradient(x,yy,0,x,yy,H*.7);gr.addColorStop(0,'rgba(255,245,220,'+a+')');gr.addColorStop(1,'rgba(255,245,220,0)');g.fillStyle=gr;g.fillRect(0,0,W,H);}g.globalCompositeOperation='source-over';}
 if(S.name==='rails'){const e=Math.max(6,W*.05);g.fillStyle='#050608';g.fillRect(0,0,e,H);g.fillRect(W-e,0,e,H);g.fillRect(0,0,W,H*.07);g.fillRect(0,H*.93,W,H*.07);const gl2=g.createLinearGradient(0,0,W,H);gl2.addColorStop(0,'rgba(255,255,255,.05)');gl2.addColorStop(.35,'rgba(255,255,255,0)');gl2.addColorStop(.6,'rgba(255,255,255,.04)');gl2.addColorStop(1,'rgba(255,255,255,0)');g.fillStyle=gl2;g.fillRect(0,0,W,H);}
}
/* ---------- план ---------- */
function atmoPlan(o,ev,W,L,baseSeed,hist){
 const rs0=rng(hash(baseSeed+'@atmo')),recent=(hist||[]).slice(-3).map(h=>String(h).split('|')[0]);
 let name=null,seed=null;
 for(let a=0;a<40;a++){const r=rng(hash(baseSeed+'@loc'+a));const pick=ALOCS[Math.floor(r()*ALOCS.length)];seed=hash(baseSeed+':'+a);name=pick;if(!recent.includes(pick))break;}
 const rs=rng(hash(baseSeed+'@scene'+name)),tods=LOCTOD[name],todName=tods[Math.floor(rs()*tods.length)],asp=rs()<.58?'43':rs()<.85?'169':'11';
 const S={name,seed,tod:TOD[todName],todName,gr:LOCGR[name],sunX:(rs()-.5)*.5,sunH:.0+rs()*.1,rv:rs(),
  hook:name==='field'||name==='rails'?'train':name==='street'||name==='yard'||name==='bus'?'cars':'flare'};
 const ww=360,hh=asp==='43'?270:asp==='169'?203:360;
 const L_=L,hookT=W.h0-W.w0,mode=o.edit==='beat'||o.edit==='long'?o.edit:(rs0()<.6?'long':'beat');
 const kick=(ev.kick||[]).map(x=>[x[0]-W.w0,x[1]]).filter(x=>x[0]>0&&x[0]<L_),snare=(ev.snare||[]).map(x=>[x[0]-W.w0,x[1]]).filter(x=>x[0]>0&&x[0]<L_);
 const endT=L_>=12?L_-2.2:L_,cuts=[0];
 const rc=rng(hash(baseSeed+'@cuts'));
 if(mode==='beat'){const hits=kick.concat(snare).sort((a,b)=>a[0]-b[0]);let last=0;for(const h of hits){if(h[0]<.8||h[0]>endT-.3)continue;const inHook=h[0]>=hookT&&h[0]<hookT+5,gap=inHook?.32:.58;if(h[0]-last>=gap&&rc()<(inHook?.8:.6)){cuts.push(h[0]);last=h[0];}}
  if(!cuts.some(c=>Math.abs(c-hookT)<.12)&&hookT>.5&&hookT<endT){cuts.push(hookT);cuts.sort((a,b)=>a-b);}}
 else if(hookT>.8&&hookT<endT-.5&&rc()<.5)cuts.push(hookT);
 const shots=[];for(let i=0;i<cuts.length;i++){const a=cuts[i],b=i+1<cuts.length?cuts[i+1]:L_,r=rng(hash(baseSeed+'@shot'+i));
  shots.push({a,b,z0:name==='dock'?r()*5:r()*ZP,vk:(.7+r()*.6)*(mode==='beat'?.8:1),x0:name==='street'?(r()<.5?-1:1)*(3.7+r()*.7):name==='yard'?(r()-.5)*5:name==='bus'?.45:name==='rails'||name==='dock'?0:(r()-.5)*(name==='field'?1.2:1),yaw:name==='rails'?(r()<.5?-1:1)*(1.0+r()*.45):name==='bus'?(r()<.5?-1:1)*(1.15+r()*.3):(r()-.5)*(i===0?.14:.5),ph:r()*6.28,hy:.6+r()*.1,h:LOCH[name],zoom:(.85+r()*.35)*(r()<.15?1.5:1)});}
 return {S,ww,hh,asp,mode,cuts,shots,kick,snare,hookT,endT,hist:name};
}
function atmoFrame(P,t){
 const A=P.atmo,W=A.ww,H=A.hh,pix=P.pixel,sw=pix?W/2:W,sh2=pix?H/2:H;
 if(!A.cv){A.cv=document.createElement('canvas');A.cv.width=sw;A.cv.height=sh2;A.g=A.cv.getContext('2d',{willReadFrequently:true});A.cv2=document.createElement('canvas');A.cv2.width=sw;A.cv2.height=sh2;A.g2=A.cv2.getContext('2d');A.bl=document.createElement('canvas');A.bl.width=45;A.bl.height=Math.round(45*H/W);A.blg=A.bl.getContext('2d');}
 const g=A.g,w=sw,h=sh2,k=envHits(P.kick,t,.09,.3),b=bassGate(P.b808,t);
 // нарезка: найти шот; фаза внутри
 let sh=A.shots[0];for(const s of A.shots)if(t>=s.a)sh=s;
 const Sy={k:clamp(k,0,1.2),lampK:1,dark:0};{const dh=t-P.hookT;if(dh>=0&&dh<1.2)Sy.lampK=1+1.6*Math.exp(-dh/.4);}
 // свет мигает на fx tape/gate (мягко, без глитчей): короткое «подмаргивание» ламп
 for(const f of P.fxList){const dt=t-f.t;if(dt>=0&&dt<.35&&(f.type==='tape'||f.type==='tapestop'||FXG.has(f.type))){Sy.lampK=.35+.65*Math.abs(Math.sin(dt*30));}}
 atmoScene(P,sh,t,g,w,h,Sy);
 // блум
 A.blg.drawImage(A.cv,0,0,A.bl.width,A.bl.height);g.save();g.globalCompositeOperation='lighter';g.globalAlpha=A.S.gr.bl*.55;g.imageSmoothingEnabled=true;g.drawImage(A.bl,0,0,w,h);g.restore();
 // грейд: экспозиция, филмик, десатурация, тинт, виньетка, зерно
 const id=g.getImageData(0,0,w,h),d=id.data,G=A.S.gr,dk=1-Math.exp(-(t-sh.a)/.25*0),flash=(t>=P.hookT&&t<P.hookT+.8?Math.exp(-(t-P.hookT)/.3)*.9:0)+.05*k;
 const fi=Math.floor(t*24),ex=G.ex*(1+flash)*(1-.12*b),de=G.de,tn=G.tint;
 for(let y=0;y<h;y++){const vy=(y/h-.5);for(let x=0;x<w;x++){const i=(y*w+x)*4,vx=(x/w-.5),vg=1-.55*(vx*vx*1.1+vy*vy*1.3);
  let r=d[i]/255*ex,gg=d[i+1]/255*ex,bb=d[i+2]/255*ex;
  r=r*(1+r/2.8)/(1+r);gg=gg*(1+gg/2.8)/(1+gg);bb=bb*(1+bb/2.8)/(1+bb);
  const l=.3*r+.59*gg+.11*bb;r=l+(r-l)*(1-de);gg=l+(gg-l)*(1-de);bb=l+(bb-l)*(1-de);
  const n=(((Math.imul(x,73856093)^Math.imul(y,19349663)^Math.imul(fi,83492791))>>>8)&255)/255-.5;
  const gn=n*.07*(1.2-l);d[i]=clamp((r*tn[0]*vg+gn)*255,0,255);d[i+1]=clamp((gg*tn[1]*vg+gn)*255,0,255);d[i+2]=clamp((bb*tn[2]*vg+gn)*255,0,255);}}
 g.putImageData(id,0,0);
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
 const P={mode:'atmo',atmo:A,baseSeed,L,w0:W.w0,hookT:A.hookT,PI:0,pixel:o.style==='pix'?1:0,style:o.style==='pix'?'pix':'low',shots:A.shots,acts:[],light:pal[3],
  bpm:ev.bpm||120,title:(o.title||'').slice(0,40),photo:null,fxList,tries:1,sig:S.name+'|'+S.seed,
  kick:sh(ev.kick),snare:sh(ev.snare),hat:sh(ev.hat),b808:sh(ev.b808),noEv:!(ev.kick&&ev.kick.length),
  ov:{on:o.ov!==false},
  info:{mode:'atmo',world:ALOC_RU[S.name],loc:ALOC_ID[S.name],place:S.name,tod:S.todName,aspect:A.asp==='43'?'4:3':A.asp==='169'?'16:9':'1:1',edit:A.mode,cuts:A.cuts.length,hook:S.hook,
   palette:pal,style:o.style==='pix'?'pixel':'soft',shots:A.shots.length,tries:1,w0:W.w0,hookT:A.hookT,title:!!(o.title)}};
 window.NC_LAST={pal,world:P.info.world,loc:ALOC_COVER[S.name],seed:baseSeed};
 return P;
}

/* ---------- кадр клипа ---------- */
NC.frame=function(P,t){
 t=clamp(t,0,P.L);if(P.mode==='atmo')return atmoFrame(P,t);const S0=sync(P,t);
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
NC.metrics=function(P,t){if(P.mode==='atmo'){const sh=P.shots.filter(x=>t>=x.a).length-1;return {k:envHits(P.kick,t,.09,.3),s:envHits(P.snare,t,.09,.3),b:bassGate(P.b808,t),dark:0,sil:0,act:sh,hook:t>=P.hookT&&t<P.hookT+4};}const S=sync(P,t),A=atmos(P,t);return {k:S.k,s:S.s,b:S.b,dark:A.dark,sil:A.sil,act:P.acts.indexOf(actAt(P,t)),hook:actAt(P,t).hook};};
NC.canvas=F;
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
