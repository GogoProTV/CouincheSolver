// La table. Le serveur envoie seulement ce que ce joueur a le droit de voir.
const garde={lire(k){try{return localStorage.getItem(k)||''}catch{return''}},ecrire(k,v){try{localStorage.setItem(k,v)}catch{}}};
const CLE=decodeURIComponent(location.hash.slice(1));
addEventListener('hashchange',()=>location.reload());
let E=null,revue=null,envoi=false,valeur=null,couleur=null,montre=null,vuJoueur=null,regle=false;
const ATOUTS=['♠','♥','♦','♣','TA','SA'],nomV=v=>v===250?'capot':String(v);
const contratCourt=c=>`${c[0]===250?'Capot':c[0]} ${ATOUTS[c[1]]}${{1:'',2:' coinché',4:' surcoinché'}[c[3]]}`;

async function demande(u,corps){
  let r;
  try{r=await fetch('/api/table?r='+u,{method:corps?'POST':'GET',headers:{'X-Cle':CLE},body:corps&&JSON.stringify(corps)})}
  catch{throw Object.assign(Error("La table ne répond pas. Vérifie ta connexion. Je réessaie."),{reseau:true})}
  let d;try{d=await r.json()}catch{throw Object.assign(Error("La table ne répond pas. Je réessaie."),{reseau:true})}
  if(!r.ok)throw Object.assign(Error(d.erreur||'Erreur.'),{code:r.status});
  return d}
function erreur(m){$('erreur').hidden=!m;$('erreur').textContent=m||''}
// On demande des nouvelles souvent quand un agent réfléchit, moins quand on attend un humain.
let reveil=null,vu='',calme=0;const dormir=ms=>new Promise(f=>{const m=setTimeout(f,ms);reveil=()=>{clearTimeout(m);f()}});
const secoue=()=>{calme=0;if(reveil)reveil()};
// Une réponse partie avant la dernière reçue arrive parfois après : on l'ignore.
function recevoir(d){
  if(E&&d.version<E.version)return false;
  E=d;vu=d.marque;calme=0;$('accueil').hidden=true;document.querySelector('main').hidden=false;if(d.qui==='hote')garde.ecrire('coinche-partie',CLE);
  if(!revue)dessiner();reglages();return true}
async function suivre(){
  for(;;){
    if(envoi){await dormir(100);continue}
    try{const d=await demande('etat&v='+vu);erreur('');
      if(envoi)continue; // un coup est parti entre-temps : sa réponse sera plus récente
      if(d.pareil){calme++;await dormir(document.hidden?6000:d.agent?400:calme<60?700:calme<200?2000:5000)}
      else if(recevoir(d)&&!d.agent_reflechit)await dormir(document.hidden?4000:500)}
    catch(e){erreur(e.message);if(e.code===403||e.code===413)return;vu='';await dormir(3000)}}}
addEventListener('visibilitychange',()=>{if(!document.hidden)secoue()});
// `montrer` change la table tout de suite, sans attendre le serveur. S'il refuse, on remet la vraie table.
async function agir(u,corps,montrer){
  if(envoi)return;envoi=true;const avant=E;
  if(montrer){E={...E,actions:{},coinche:[]};montrer(E);dessiner()}
  try{const d=await demande(u,corps);erreur('');recevoir(d)}catch(e){erreur(e.message);if(montrer){E=avant;vu='';dessiner()}}finally{envoi=false;secoue()}}
const jouerCarte=(s,x)=>e=>{e.table=[...(e.table.length===4?[]:e.table),[s,x]];e.mains={...e.mains,[s]:e.mains[s].filter(c=>c!==x)};e.tour=e.table.length===4?null:(s+1)%4;e.maitre=null};
const dire=(s,a)=>e=>{e.annonces=[...e.annonces,[s,a,s!==e.tour]];if(s===e.tour)e.tour=(s+1)%4};

/* ---------- le tapis : chaque carte garde le même élément, seule la carte jouée bouge */
const T=$('tapis'),FACES=[...Array(32).keys()].map(c=>{const e=dessinCarte(c);e.hidden=true;e.onclick=()=>poserCarte(c);e.onkeydown=k=>{if(k.key==='Enter'||k.key===' '){k.preventDefault();poserCarte(c)}};T.append(e);return e});
const DOS=[...Array(32)].map(()=>{const e=el('div','jcarte dos');e.hidden=true;T.append(e);return e});
const PLAQUES=[0,1,2,3].map(()=>{const e=el('div','plaque');T.append(e);return e}),BULLES=[0,1,2,3].map(()=>{const e=el('div','bulle');e.hidden=true;T.append(e);return e});
const CENTRE=[[0,.52],[.9,0],[0,-.52],[-.9,0]];
function mesures(){const W=T.clientWidth,H=T.clientHeight,petit=W<620,l=petit?Math.min(62,W*.165):Math.max(66,Math.min(96,W*.1,(H-150)/5.2));return{W,H,petit,l,h:l*1.476}}
// p : 0 en bas, 1 à droite, 2 en haut, 3 à gauche ; i-ème carte sur n
function endroit(p,i,n,m,ouvert){
  const {W,H,petit,l,h}=m,k=i-(n-1)/2;
  if(p===0||(p===2&&ouvert)){const pas=Math.min(l*(petit?.72:.8),(W-l-20)/Math.max(n-1,1));return[W/2+k*pas,p?44+h/2:H-44-h/2,0,1]}
  if(p===2)return[W/2+k*l*.3,34+h*.3,0,.62];
  const e=ouvert&&!petit?.8:.55,pas=l*(ouvert&&!petit?.36:.2),x=ouvert&&!petit?l*e/2+16+i*pas:petit?l*.12:l*.3+10;
  return ouvert&&!petit?[p===3?x:W-l*e/2-16-(n-1-i)*pas,H*.5,0,e]:[p===3?x:W-x,H*.46+k*l*.2,p===3?90:-90,e]}
function placer(e,[x,y,r,k],z){e.hidden=false;e.dataset.t=`translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-50%) rotate(${r}deg) scale(${k})`;e.style.transform=e.dataset.t;e.style.zIndex=z}

/* X : ce qu'il faut dessiner. Même forme pour la partie en cours et pour une donne qu'on revoit. */
function dessiner(){
  const X=revue?vueRevue():E;if(!X)return;
  const m=mesures(),base=X.places.length?X.places[0]:0,pos=s=>(s-base+4)%4,c=X.contrat,enJeu=X.phase!=='encheres',at=enJeu&&c?c[1]:null;
  T.style.setProperty('--l',m.l+'px');
  const vues=new Set(),permises=new Set();for(const s in X.actions)if(X.phase==='jeu')X.actions[s].forEach(a=>permises.add(a));
  let dos=0;
  for(let s=0;s<4;s++){const p=pos(s),main=X.mains[s];
    if(main)trier(main,at).forEach((x,i)=>{const e=FACES[x];vues.add(x);placer(e,endroit(p,i,main.length,m,true),10+i+(p?0:10));const ok=permises.has(x),tour=X.tour===s&&X.phase==='jeu'&&!revue;
      e.className='jcarte'+(at!=null&&at<4&&(x>>3)===at?' atout':'')+(tour?(ok?' jouable':' interdite'):'');e.tabIndex=ok?0:-1;if(ok)e.setAttribute('role','button');else e.setAttribute('role','img')});
    else for(let i=0;i<X.restent[s];i++)placer(DOS[dos++],endroit(p,i,X.restent[s],m,false),5+i)}
  X.table.forEach(([s,x],i)=>{const e=FACES[x],p=pos(s),[u,w]=CENTRE[p],neuve=!vues.has(x)&&montre!=null&&!montre.has(x);vues.add(x);
    const depart=e.hidden?null:e.dataset.t;placer(e,[m.W/2+u*m.l,centreY(m)+w*m.h,[-2,3,2,-3][p],1],100+i);
    e.className='jcarte'+(X.table.length===4&&X.maitre===s?' gagne':'');e.tabIndex=-1;e.setAttribute('role','img');
    if(neuve&&i===X.table.length-1&&!matchMedia('(prefers-reduced-motion:reduce)').matches){const [a,b]=endroit(p,0,1,m,false);
      e.animate([{transform:depart||`translate(${a}px,${b}px) translate(-50%,-50%) scale(.6)`},{transform:e.dataset.t}],{duration:300,easing:'cubic-bezier(.3,.7,.3,1)'})}});
  FACES.forEach((e,x)=>{if(!vues.has(x))e.hidden=true});for(;dos<32;dos++)DOS[dos].hidden=true;
  montre=new Set(X.table.map(x=>x[1]));
  for(let s=0;s<4;s++){const p=pos(s),q=PLAQUES[s],b=BULLES[s],nous=X.places.length&&(s-base)%2===0;
    q.className='plaque '+(nous?'nous':'eux')+(X.tour===s?' actif':'')+' p'+p;q.replaceChildren(el('b','',X.noms[s]));
    if(X.donneur===s)q.append(el('span','','donne'));
    if(enJeu&&c&&c[2]===s)q.append(el('span','jeton',contratCourt(c)));
    if(X.belotes.includes(s))q.append(el('span','jeton','belote'));
    const da=X.annonces.filter(a=>a[0]===s).at(-1);b.hidden=X.phase!=='encheres'||!da;
    if(da){b.textContent=nomAnnonce(da[1]);b.className='bulle'+(da[1]===0?' passe':da[1]>2&&rouge((da[1]-3)%6)?' r':'')+(da[1]>2&&c&&c[2]===s?' tient':'');
      const [u,w]=CENTRE[p];b.style.left=m.W/2+u*m.l*(m.petit?1.25:1.7)+'px';b.style.top=centreY(m)-m.h*.35+w*m.h*.8+'px'}}
  if(!X.places.length)$('info').textContent="Tu ne joues pas dans cette partie : l'hôte joue sans invité. Il peut changer « Qui joue ».";
  parler(X,m);finDeDonne(X);ardoise(X);annonces(X);if(X.places.length)$('info').textContent=infos(X);pensees(X)}
const centreY=m=>m.petit?m.H*.42:m.H*.47;
function infos(X){
  if(revue)return X.phase==='encheres'?'Relecture : les annonces.':`Relecture. Points : nous ${X.points[X.places[0]%2]}, eux ${X.points[1-X.places[0]%2]}.`;
  if(X.phase==='encheres'){const n=X.places.includes(X.tour)?'À toi de parler.':`${X.noms[X.tour]} réfléchit.`;return X.contrat?`${n} Il faut quatre passes de suite pour valider ${contratCourt(X.contrat)}.`:n}
  if(X.phase==='jeu'){const n=X.tour==null?'':X.places.includes(X.tour)?`À toi de jouer${X.places.length>1?` avec ${X.noms[X.tour]}`:''}.`:`${X.noms[X.tour]} réfléchit.`,b=X.places[0]%2;return `${n} Points : nous ${X.points[b]}, eux ${X.points[1-b]}. Plis : ${X.plis[b]} à ${X.plis[1-b]}.`}
  return ''}
function poserCarte(x){if(revue||!E)return;for(const s in E.actions)if(E.phase==='jeu'&&E.actions[s].includes(x)){agir('jouer',{place:+s,action:x,coup:E.coup},jouerCarte(+s,x));return}}

/* ---------- annoncer */
function parler(X,m){
  const z=$('parler'),s=Object.keys(X.actions).map(Number)[0],coin=revue?[]:X.coinche.filter(p=>p!==s||X.phase!=='encheres');
  if(revue||X.phase!=='encheres'||(s==null&&!coin.length)){z.hidden=true;z.dataset.k='';valeur=couleur=null;return}
  z.hidden=false;const k=X.coup+'/'+s;if(z.dataset.k!==k){valeur=null;z.dataset.k=k}
  z.replaceChildren();
  const plusieurs=X.places.length>1,coinche=X.contrat&&X.contrat[3]===2?'Surcoincher':'Coincher';
  if(s==null){coin.slice(0,1).forEach(p=>{const b=el('button','alerte',coinche);b.onclick=()=>agir('coincher',{place:p,coup:X.coup},dire(p,X.contrat[3]));z.append(b)});return}
  const A=X.actions[s],niveaux=[...new Set(A.filter(a=>a>2).map(a=>(a-3)/6|0))];
  if(plusieurs)z.append(el('p','petit',`Tu parles pour ${X.noms[s]}`));
  if(niveaux.length){
    if(!niveaux.includes(valeur))valeur=niveaux[0];
    const v=el('div','rang');niveaux.forEach(n=>{const b=el('button','',nomV(n===9?250:80+10*n));b.setAttribute('aria-pressed',n===valeur);b.onclick=()=>{valeur=n;parler(X,m)};v.append(b)});
    const w=el('div','rang');[0,1,3,2,4,5].forEach(a=>{const b=el('button','couleur'+(rouge(a)?' r':''),ATOUTS[a]);b.setAttribute('aria-pressed',a===couleur);b.setAttribute('aria-label',nomAt(a));b.onclick=()=>{couleur=a;parler(X,m)};w.append(b)});z.append(v,w)}
  const f=el('div','rang'),jouer=a=>agir('jouer',{place:s,action:a,coup:X.coup},dire(s,a));
  const p=el('button','','Passer');p.onclick=()=>jouer(0);f.append(p);
  if(A.includes(1)||A.includes(2)){const b=el('button','alerte',coinche);b.onclick=()=>agir('coincher',{place:s,coup:X.coup},dire(s,X.contrat[3]));f.append(b)}
  if(niveaux.length){const b=el('button','fort',couleur==null?'Choisis une couleur':`Annoncer ${nomV(valeur===9?250:80+10*valeur)} ${ATOUTS[couleur]}`);b.disabled=couleur==null;b.onclick=()=>jouer(3+6*valeur+couleur);f.append(b)}
  z.append(f)}

/* ---------- fin de donne, scores, annonces */
function finDeDonne(X){
  const z=$('fin');z.hidden=!X.resultat||!!revue;if(z.hidden)return;
  const r=X.resultat,c=r.contrat,b=(X.places[0]||0)%2,o=x=>[x[b],x[1-b]];z.replaceChildren();
  if(!c)z.append(el('strong','','Tout le monde passe'),el('p','','Personne ne marque, on redonne.'));
  else{z.append(el('strong',(r.reussi===(c[2]%2===b))?'bien':'mal',r.reussi?'Contrat fait':'Contrat chuté'),el('p','',`${contratCourt(c)} par ${X.noms[c[2]]}`));
    const t=el('table'),l=(...x)=>{const tr=el('tr');x.forEach((v,i)=>tr.append(el(i?'td':'th',i?'n':'',v)));t.append(tr)};l('','Nous','Eux');l('Cartes',...o(r.points));if(c[1]<4)l('Belote',...o(r.belotes));l('Marque',...o(r.marque));z.append(t)}
  if(X.gagnant!=null)z.append(el('p','gros',X.gagnant===b?'Vous gagnez la partie !':'Les autres gagnent la partie.'));
  const f=el('div','rang'),v=el('button','','Revoir la donne');v.onclick=()=>ouvrirRevue(X.ardoise.length-1);f.append(v);
  if(X.places.length){if(X.gagnant==null){const n=el('button','fort','Donne suivante');n.onclick=()=>agir('suivante',{});f.append(n)}
    else if(X.qui==='hote'){const n=el('button','fort','Nouvelle partie');n.onclick=()=>agir('nouvelle',{});f.append(n)}}
  z.append(f)}
function ardoise(X){
  const A=$('ardoise'),b=(X.places[0]||0)%2,L=(cl,...x)=>{const r=el('tr',cl);x.forEach((v,i)=>r.append(el('td',i?'n':'',v)));A.append(r)};A.replaceChildren();
  L('tete',`Partie en ${X.cible}`,'Nous','Eux');
  X.ardoise.filter(d=>d.contrat).slice(-5).forEach(d=>L('',`${contratCourt(d.contrat)} ${X.noms[d.contrat[2]]}${d.reussi?'':', chuté'}`,d.marque[b],d.marque[1-b]));
  L('total','Total',X.scores[b],X.scores[1-b])}
function annonces(X){
  const z=$('annonces'),o=[1,2,3,4].map(k=>(X.donneur+k)%4);z.replaceChildren(...o.map(s=>el('i','',X.noms[s])));let n=0;
  X.annonces.forEach(([s,a,v])=>{while(o[n%4]!==s){z.append(el('span'));n++}z.append(el('span',a?'dit'+(a>2&&rouge((a-3)%6)?' r':''):'doux',nomAnnonce(a)+(v?' (volée)':'')));n++})}

/* ---------- ce que pensent les agents */
function grille(rg,mienne){
  const t=el('table','matrice'),h=el('tr');h.append(el('th'));for(let r=7;r>=0;r--)h.append(el('th','',R[r]));t.append(h);
  for(const s of [0,1,3,2]){const tr=el('tr');tr.append(el('th',rouge(s)?'r':'',S[s]));
    for(let r=7;r>=0;r--){const k=s*8+r,v=rg.cartes[k],td=el('td');if(v!=null){td.textContent=Math.round(v*100);td.style.background=`rgb(${Math.round(24+40*v)} ${Math.round(52+90*v)} ${Math.round(66+160*v)})`;if(mienne&&mienne.includes(k))td.className='vrai'}tr.append(td)}t.append(tr)}
  return t}
function calculs([s,a,p],X){
  const b=el('div','calcul'),carte=p.phase==='jeu',nom=carte?nomCarte:nomAnnonce;b.append(el('h3','',`${X.noms[s]} ${carte?'a joué':a?'a annoncé':'a passé'}${a||carte?' '+nom(a):''}`));
  if(p.choix.length<2){b.append(el('p','doux petit','Un seul coup possible.'));return b}
  const aGain=p.choix.some(c=>c.gain!=null);if(!aGain)return b;
  const t=el('table','choix'),h=el('tr');['',carte?'Gain moyen':'Points attendus',...(carte?['Contrat réussi','Points']:[])].forEach((x,i)=>h.append(el('th',i?'n':'',x)));t.append(h);
  p.choix.slice(0,5).forEach(c=>{const r=el('tr',c.a===a?'fort1':'');r.append(el('td','',nom(c.a)),el('td','n',pts(c.gain,0)),carte?el('td','n',pc(c.chance,0)):'');if(carte)r.append(el('td','n',nb(c.points)));t.append(r)});
  b.append(t,el('p','doux petit',carte?'Moyenne sur les répartitions imaginées, vue de son équipe.':"Selon son réseau d'annonce : ce qu'il pense marquer de plus que l'adversaire."));return b}
function pensees(X){
  const z=$('pensees'),c=$('pensees-corps'),ag=Object.keys(X.ranges||{}).map(Number);c.replaceChildren();
  const js=ag.length?[...new Set(ag.flatMap(a=>Object.keys(X.ranges[a]).map(Number)))].filter(s=>X.roles[s]!=='agent'||revue).sort((a,b)=>(X.roles[a]==='agent')-(X.roles[b]==='agent')||a-b):[];
  z.hidden=!js.length&&!X.pense;if(z.hidden)return;
  if(X.pense)c.append(calculs(X.pense,X));
  if(!js.length)return;
  if(!js.includes(vuJoueur))vuJoueur=js[0];
  if(js.length>1){const o=el('div','rang');js.forEach(s=>{const b=el('button','',X.noms[s]);b.setAttribute('aria-pressed',s===vuJoueur);b.onclick=()=>{vuJoueur=s;pensees(X)};o.append(b)});c.append(o)}
  const qui=X.noms[vuJoueur],main=X.mains[vuJoueur],entier=ag.some(a=>X.ranges[a][vuJoueur]&&X.ranges[a][vuJoueur].mains);
  c.append(el('p','doux petit',entier?`Chance en % que ${qui} ait chaque carte.${main?' Cadre doré : il l\'a vraiment.':''} Case vide : carte tombée, ou dans la main de cet agent.`:`Chance en %, selon chaque agent, que ${qui} ait chacune de ses cartes. 33 : il n'en sait rien.`));
  ag.filter(a=>a!==vuJoueur&&X.ranges[a][vuJoueur]).forEach(a=>{const rg=X.ranges[a][vuJoueur];c.append(el('h3','',`Selon ${X.noms[a]}`),grille(rg,entier?main:null));
    if(rg.mains){c.append(el('p','doux petit','Mains les plus plausibles :'));rg.mains.forEach(m=>{const l=el('div','minis');l.append(...trier(m,null).map(k=>mini(k)));c.append(l)})}})}

/* ---------- revoir une donne, cartes ouvertes */
async function ouvrirRevue(k){try{const d=await demande('revoir&donne='+k);revue={d,i:0};$('revue').hidden=false;$('curseur').max=d.etapes.length-1;aller(0)}catch(e){erreur(e.message)}}
function aller(i){if(!revue)return;revue.i=Math.max(0,Math.min(revue.d.etapes.length-1,i));$('curseur').value=revue.i;$('etape').textContent=`${revue.i} sur ${revue.d.etapes.length-1}`;dessiner()}
function vueRevue(){
  const {d,i}=revue,e=d.etapes[i],actes=d.etapes.slice(1,i+1).map(x=>x.acte),nA=d.etapes.slice(1).findIndex(x=>x.phase!=='encheres')+1||1e9;
  const an=actes.slice(0,nA),ca=actes.slice(nA).map(x=>[x[0],x[1]]),n=ca.length,deb=n%4||!n?n-n%4:n-4,j=new Set(ca.map(x=>x[1]));
  const mains=Object.fromEntries(d.mains.map((m,s)=>[s,m.filter(x=>!j.has(x))]));
  return{places:E.places.length?E.places:[0],qui:E.qui,noms:d.noms,roles:d.roles,donneur:d.donneur,phase:e.phase==='finie'?'jeu':e.phase,tour:e.phase==='finie'?null:e.tour,annonces:an,contrat:e.contrat,points:e.points,plis:e.plis,belotes:[],
    mains,restent:d.mains.map(()=>0),table:ca.slice(deb),maitre:null,actions:{},coinche:[],coup:i,ranges:e.ranges,pense:e.pense?[e.acte[0],e.acte[1],e.pense]:null,ardoise:E.ardoise,scores:d.scores,cible:E.cible}}
$('premier').onclick=()=>aller(0);$('recule').onclick=()=>aller(revue.i-1);$('avance').onclick=()=>aller(revue.i+1);$('curseur').oninput=e=>aller(+e.target.value);
$('quitter').onclick=()=>{revue=null;$('revue').hidden=true;montre=null;dessiner()};
addEventListener('keydown',e=>{if(!revue||/INPUT|SELECT|BUTTON/.test(e.target.tagName))return;if(e.key==='ArrowRight')aller(revue.i+1);if(e.key==='ArrowLeft')aller(revue.i-1)});

/* ---------- réglages de l'hôte */
function reglages(){
  const hote=E.qui==='hote',r=E.reglages;$('ouvrir-reglages').hidden=!hote;
  $('presence').textContent=E.roles.includes('invite')?(hote?(E.invite_present?`${r.noms.invite} est connecté`:`${r.noms.invite} n'est pas encore là`):(E.hote_present?`${r.noms.hote} est connecté`:`${r.noms.hote} est parti`)):'';
  if(!hote)return;
  if(!regle){regle=true;$('mode').value=r.mode;$('reflexions').value=r.reflexions;$('vitesse').value=r.vitesse;$('nom-hote').value=r.noms.hote;$('nom-invite').value=r.noms.invite;
    if(E.roles.includes('invite')&&!E.invite_present)ouvrir(true)}
  const ag=E.agents.join();if($('agent').dataset.k!==ag){$('agent').dataset.k=ag;const v=$('agent').value||r.agent;$('agent').replaceChildren(...E.agents.map(n=>{const o=el('option','',n);o.value=n;return o}));$('agent').value=E.agents.includes(v)?v:E.agents.includes('agent')?'agent':E.agents[0]}
  const z=$('invitation'),nom=r.noms.invite,cle=E.cle_invite+nom;if(z.dataset.k===cle)return;z.dataset.k=cle;z.replaceChildren();
  const bouton=(x,f,c='')=>{const b=el('button',c,x);b.type='button';b.onclick=f;return b};
  const lien=location.origin+'/#'+E.cle_invite,i=el('input');i.readOnly=true;i.value=lien;i.setAttribute('aria-label','Lien à envoyer');i.onclick=()=>i.select();
  const c=bouton('Copier le lien',async()=>{try{await navigator.clipboard.writeText(lien);c.textContent='Copié'}catch{i.select()}},'fort'),f=el('div','bouts');f.append(c);
  if(navigator.share)f.append(bouton('Partager',()=>navigator.share({title:'Coinche',url:lien}).catch(()=>{})));
  z.append(el('p','',`Envoie ce lien à ${nom}. Il l'ouvre dans son navigateur, sur ordinateur, tablette ou téléphone, sans rien installer. Garde-le pour lui : il permet de jouer à sa place.`),i,f,
    bouton("Changer le lien de l'invité",()=>{if(confirm("L'ancien lien ne marchera plus. Continuer ?"))agir('lien',{})},'discret'))}
const saisie=()=>({agent:$('agent').value,mode:$('mode').value,reflexions:$('reflexions').value,vitesse:$('vitesse').value,noms:{hote:$('nom-hote').value,invite:$('nom-invite').value}});
const ouvrir=v=>{$('reglages').hidden=!v;$('ouvrir-reglages').setAttribute('aria-expanded',v);if(E)dessiner()};
$('ouvrir-reglages').onclick=()=>ouvrir($('reglages').hidden);
$('formulaire').onsubmit=async e=>{e.preventDefault();await agir('regler',saisie());ouvrir(false)};
$('nouvelle').onclick=async()=>{if(E.ardoise.length&&E.gagnant==null&&!confirm('Abandonner la partie en cours ?'))return;await agir('nouvelle',saisie());ouvrir(false)};
new ResizeObserver(()=>{if(E)dessiner()}).observe(T);
if(CLE)suivre();
else{$('accueil').hidden=false;const d=garde.lire('coinche-partie');if(d){$('reprendre').hidden=false;$('lien-reprendre').href='/#'+d}
  $('creer').onsubmit=async e=>{e.preventDefault();const f=e.target,b=f.querySelector('button');b.disabled=true;b.textContent='Création...';
    try{const d=await demande('creer',{mode:f.mode.value,noms:{hote:f.hote.value,invite:f.invite.value}});location.hash=d.cle}
    catch(x){erreur(x.message);b.disabled=false;b.textContent='Créer la partie'}}}
