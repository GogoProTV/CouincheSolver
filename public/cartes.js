// Noms, ordre et dessin des cartes.
const $=i=>document.getElementById(i);
const S='♠♥♦♣',R=['7','8','9','10','V','D','R','A'];
const OA=[0,1,6,4,7,2,3,5],ON=[0,1,2,6,3,4,5,7]; // force par rang : atout, puis hors atout
const rouge=s=>s===1||s===2;
const estAtout=(c,at)=>at===4||at===(c>>3);
const force=(c,at)=>(estAtout(c,at)?OA:ON)[c&7];
const nomCarte=c=>R[c&7]+S[c>>3];
const nomAt=a=>a<4?S[a]:a===4?'Tout Atout':'Sans Atout';
const nomAnnonce=a=>a<3?['passe','coinche','surcoinche'][a]:((a-3)/6|0)===9?'capot '+nomAt((a-3)%6):(80+10*((a-3)/6|0))+' '+nomAt((a-3)%6);
const nb=x=>Math.round(x).toLocaleString('fr-FR');
const pts=(x,d=1)=>(x>0?'+':x<0?'−':'')+Math.abs(x).toLocaleString('fr-FR',{maximumFractionDigits:d});
const pc=(x,d=1)=>(100*x).toLocaleString('fr-FR',{maximumFractionDigits:d})+' %';
function el(t,c,x){const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
// Toujours pique, coeur, trèfle, carreau ; dans une couleur, de la plus forte à la plus faible.
function trier(m,at){const g=x=>[0,1,3,2][x>>3];return [...m].sort((a,b)=>g(a)-g(b)||force(b,at)-force(a,at))}
// Dessin des cartes en SVG : le rendu ne dépend pas des polices installées.
const PIQUES=['M0-9C3-5 8-2 8 3 8 7 3 8 1 5 1 8 2 9 3 10H-3C-2 9-1 8-1 5-3 8-8 7-8 3-8-2-3-5 0-9Z','M0 9C-3 4-9 0-9-4-9-9-2-10 0-5 2-10 9-9 9-4 9 0 3 4 0 9Z','M0-10L7 0 0 10-7 0Z',
  'M0-9A4.2 4.2 0 0 1 3.4-2.4 4.2 4.2 0 1 1 1 3.6C1 7 2 9 3 10H-3C-2 9-1 7-1 3.6A4.2 4.2 0 1 1-3.4-2.4 4.2 4.2 0 0 1 0-9Z'];
const POINTS_CARTE={0:[[29,28],[55,28],[29,62],[55,62],[29,96],[55,96],[42,45]],1:[[29,28],[55,28],[29,62],[55,62],[29,96],[55,96],[42,45],[42,79]],
  2:[[29,25],[55,25],[29,49],[55,49],[29,75],[55,75],[29,99],[55,99],[42,62]],3:[[29,25],[55,25],[29,49],[55,49],[29,75],[55,75],[29,99],[55,99],[42,37],[42,87]]};
// Coiffes du valet, de la dame et du roi
const COIFFES={4:'<path d="M31 46Q33 35 45 36L53 39Q50 46 31 46Z" fill="#2c5aa0"/><path d="M46 37Q50 26 60 25 57 34 49 39Z" fill="#e9b53c"/>',
  5:'<path d="M31 46Q30 38 33 34L38 40 42 31 46 40 51 34Q54 38 53 46Z" fill="#e9b53c"/><circle cx="33" cy="33" r="2" fill="#c8202f"/><circle cx="42" cy="30" r="2.3" fill="#c8202f"/><circle cx="51" cy="33" r="2" fill="#c8202f"/>',
  6:'<path d="M30 46V31L36 37 42 27 48 37 54 31V46Z" fill="#e9b53c"/><path d="M30 42H54V46H30Z" fill="#2c5aa0"/><path d="M42 21V28M39 24H45" stroke="#c8202f" stroke-width="2"/>'};
function dessinCarte(c){
  const s=c>>3,r=c&7,k=rouge(s)?'#c8202f':'#17191c',pip=(x,y,t,inv)=>`<path d="${PIQUES[s]}" transform="translate(${x} ${y}) scale(${inv?-t:t})" fill="${k}"/>`;
  const coin=`<text x="${r===3?3:12.5}" y="20" font-size="21" font-weight="700" font-family="Rockwell,'Roboto Slab',Georgia,serif" fill="${k}" ${r===3?'textLength="19" lengthAdjust="spacingAndGlyphs"':'text-anchor="middle"'}>${R[r]}</text>${pip(12.5,33,.88)}`;
  let m;
  if(r===7)m=pip(42,62,2.6);
  else if(POINTS_CARTE[r])m=POINTS_CARTE[r].map(([x,y])=>pip(x,y,.82,y>63)).join('');
  else{const moitie=`<g transform="translate(0 -4)">${COIFFES[r]}</g><text x="42" y="57.5" font-size="17" font-weight="700" font-family="Rockwell,'Roboto Slab',Georgia,serif" text-anchor="middle" fill="${k}">${R[r]}</text>`;
    m=`<rect x="24" y="15" width="36" height="94" rx="3" fill="${rouge(s)?'#fdeee2':'#e9f0f5'}" stroke="${k}" stroke-opacity=".45"/><path d="M24.5 62H59.5" stroke="${k}" stroke-opacity=".3"/>${moitie}<g transform="rotate(180 42 62)">${moitie}</g>`}
  const e=el('div','jcarte');e.setAttribute('role','img');e.setAttribute('aria-label',nomCarte(c));
  e.innerHTML=`<svg viewBox="0 0 84 124" aria-hidden="true"><rect x=".5" y=".5" width="83" height="123" rx="7" fill="#fffefb" stroke="#cfcabb"/>${m}${coin}<g transform="rotate(180 42 62)">${coin}</g></svg>`;
  return e}
const mini=c=>el('span','mini'+(rouge(c>>3)?' r':''),nomCarte(c));
