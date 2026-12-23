/* Socle MCIE : fonctions communes de l'interface (aucune dépendance, aucun appel extérieur) */
"use strict";
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let MOI=null,ROUTE="",TOUR=0;
/* rempli par app.js : menu(), pages dans P, compléments de fiches, réglages, pages publiques */
const APP={menu:()=>[],fiches:{},reglages:[],compteur:null,plies:[],actions:"",entete:"",publique:null,quitter:null};

/* ------------------------------------------------------------------ outils */
async function api(m,u,corps,brut){
  const o={method:m,credentials:"same-origin",headers:{}};
  if(MOI)o.headers["X-MCIE-Jeton"]=MOI.csrf;
  if(brut)o.body=corps;else if(corps!==undefined){o.headers["Content-Type"]="application/json";o.body=JSON.stringify(corps);}
  let r;
  try{r=await fetch("/api/"+u,o);}catch(e){throw new Error("Le serveur ne répond pas.");}
  let d=null;try{d=await r.json();}catch(e){}
  if(!r.ok){
    if(r.status===401&&MOI){MOI=null;connexion("Votre session a expiré.");}
    throw new Error(d&&d.erreur||"Erreur "+r.status);
  }
  return d;
}
const get=u=>api("GET",u),post=(u,d={})=>api("POST",u,d),put=(u,d)=>api("PUT",u,d);
function dire(t,ko){const d=document.createElement("div");d.textContent=t;if(ko)d.className="ko";$("#messages").append(d);setTimeout(()=>d.remove(),ko?9000:4500);}
const jma=(s,h=true)=>{if(!s)return"";const m=/^(\d+)-(\d+)-(\d+)(?:[ T](\d+):(\d+))?/.exec(s);return m?`${m[3]}/${m[2]}/${m[1]}${h&&m[4]?` ${m[4]}:${m[5]}`:""}`:s;};
const isoJour=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;
const taille=n=>n>=1073741824?(n/1073741824).toFixed(1)+" Go":n>=1048576?(n/1048576).toFixed(1)+" Mo":Math.max(1,Math.round((n||0)/1024))+" Ko";
const duree=m=>m==null?"–":m<60?`${m} min`:`${Math.floor(m/60)} h${m%60?" "+String(m%60).padStart(2,"0"):""}`;
const euros=v=>v==null||v===""?"":Number(v).toLocaleString("fr-FR",{style:"currency",currency:"EUR"});
const qs=o=>Object.entries(o).filter(([,v])=>v!==""&&v!=null).map(([k,v])=>k+"="+encodeURIComponent(v)).join("&");
const lib=(l,v)=>{const x=(l||[]).find(o=>String(o[0])===String(v));return x?x[1]:v??"";};
/* texte simple mis en forme : tout est échappé avant d'ajouter les balises */
function riche(t){
  const enl=s=>s.replace(/`([^`]+)`/g,"<code>$1</code>").replace(/\*\*([^*]+)\*\*/g,"<b>$1</b>").replace(/\bhttps?:\/\/[^\s<]+[^\s<.,;:!?)]/g,u=>`<a href="${u}" target="_blank" rel="noopener noreferrer">${u}</a>`);
  let h="",ul=false,p=[];
  const fp=()=>{if(p.length)h+="<p>"+p.join("<br>")+"</p>";p=[];},fu=()=>{if(ul)h+="</ul>";ul=false;};
  for(const l of esc(t).split("\n")){
    let m;
    if(m=/^#{1,4}\s+(.*)/.exec(l)){fp();fu();h+=`<h3>${enl(m[1])}</h3>`;}
    else if(m=/^\s*[-*]\s+(.*)/.exec(l)){fp();if(!ul){h+="<ul>";ul=true;}h+=`<li>${enl(m[1])}</li>`;}
    else if(!l.trim()){fp();fu();}
    else{fu();p.push(enl(l));}
  }
  fp();fu();return`<div class="txt">${h}</div>`;
}
const vide=t=>`<div class="vide">${esc(t)}</div>`;
const badge=(t,c="")=>`<span class="badge ${c}">${esc(t)}</span>`;
const lienO=(c,i,n)=>i?`<a href="#/o/${c}/${i}">${esc(n)}</a>`:"";
const bouton=(a,t,d={},c="")=>`<button type="button" class="${c}" data-a="${a}" ${Object.entries(d).map(([k,v])=>`data-${k}="${esc(v)}"`).join(" ")}>${esc(t)}</button>`;

/* ------------------------------------------------------------------ actions (délégation d'événements) */
const A={};
document.addEventListener("click",async e=>{
  const b=e.target.closest("[data-a]");
  if(!b||b.tagName==="FORM"||b.tagName==="SELECT"||b.tagName==="INPUT")return;
  e.preventDefault();
  if(b.dataset.confirmer&&!confirm(b.dataset.confirmer))return;
  b.disabled=true;
  try{await A[b.dataset.a](b.dataset,b,e);}catch(x){dire(x.message,1);}finally{b.disabled=false;}
});
document.addEventListener("submit",async e=>{
  const f=e.target;e.preventDefault();
  if(!f.dataset.a)return;
  const b=$$("button:not([type=button])",f);b.forEach(x=>x.disabled=true);
  try{await A[f.dataset.a](lireForm(f),f,e);}catch(x){dire(x.message,1);}finally{b.forEach(x=>x.disabled=false);}
});
document.addEventListener("change",async e=>{
  const s=e.target.closest("select[data-a],input[data-a]");if(!s)return;
  try{await A[s.dataset.a](s.dataset,s,e);}catch(x){dire(x.message,1);}
});
function lireForm(f){
  const d={};
  for(const x of f.elements){if(!x.name||x.type==="file")continue;if(x.type==="checkbox")d[x.name]=x.checked?1:0;else if(x.type==="radio"){if(x.checked)d[x.name]=x.value;}else d[x.name]=x.value;}
  return d;
}

/* ------------------------------------------------------------------ champs et listes de choix */
const combo=(nom,vers,val="",texte="",o={})=>`<div class="combo" data-vers="${vers}" data-filtre="${o.filtre||""}" data-plus="${esc(o.plus||"")}"><input type="text" id="${o.id||"c_"+nom}" autocomplete="off" role="combobox" aria-expanded="false" ${o.aria?`aria-label="${esc(o.aria)}"`:""} placeholder="${esc(o.ph||"Rechercher…")}" value="${esc(texte)}" ${o.requis?"required":""} ${o.off?"disabled":""}><input type="hidden" name="${nom}" value="${esc(val??"")}"></div>`;
let comboT;
async function comboOuvrir(c,q){
  clearTimeout(comboT);const n=c._n=(c._n||0)+1;
  const l=await get(`choix/${c.dataset.vers}?${qs({q,filtre:c.dataset.filtre})}${c.dataset.plus?"&"+c.dataset.plus:""}`).catch(()=>[]);
  if(n!==c._n)return;                  // une saisie plus récente est en cours
  c._perime=false;$("ul",c)?.remove();
  if(!c.contains(document.activeElement))return;
  const ul=document.createElement("ul");
  ul.innerHTML=l.length?l.map((x,i)=>`<li data-id="${x.id}" data-nom="${esc(x.nom)}" class="${i?"":"on"}">${esc(x.nom)}${x.plus?`<small>${esc(x.plus)}</small>`:""}</li>`).join(""):`<li class="muted">Aucun résultat</li>`;
  c.append(ul);$("input",c).setAttribute("aria-expanded","true");
}
const comboFermer=c=>{$("ul",c)?.remove();$("input",c).setAttribute("aria-expanded","false");};
function comboChoisir(c,li){
  if(!li||!li.dataset.id)return;
  $("input[type=hidden]",c).value=li.dataset.id;$("input",c).value=li.dataset.nom;comboFermer(c);
  c.dispatchEvent(new CustomEvent("choisi",{bubbles:true}));
}
document.addEventListener("focusin",e=>{const c=e.target.closest(".combo");$$(".combo ul").forEach(u=>{if(u.parentNode!==c)comboFermer(u.parentNode);});if(c&&e.target.type==="text"){e.target.select();comboOuvrir(c,"");}});
document.addEventListener("input",e=>{const c=e.target.closest(".combo");if(!c)return;$("input[type=hidden]",c).value="";c._perime=true;c._n=(c._n||0)+1;clearTimeout(comboT);comboT=setTimeout(()=>comboOuvrir(c,e.target.value),160);if(!e.target.value)c.dispatchEvent(new CustomEvent("choisi",{bubbles:true}));});
document.addEventListener("mousedown",e=>{const li=e.target.closest(".combo li");if(li){e.preventDefault();comboChoisir(li.closest(".combo"),li);}else if(!e.target.closest(".combo"))$$(".combo ul").forEach(u=>comboFermer(u.parentNode));});
document.addEventListener("keydown",e=>{
  const c=e.target.closest?.(".combo");
  if(c){
    const l=$$("li",c),i=l.findIndex(x=>x.classList.contains("on"));
    if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();if(!l.length)return comboOuvrir(c,"");l[i]?.classList.remove("on");const n=l[(i+(e.key==="ArrowDown"?1:-1)+l.length)%l.length];n.classList.add("on");n.scrollIntoView({block:"nearest"});}
    else if(e.key==="Enter"&&(l.length||c._perime)){
      e.preventDefault();
      if(c._perime)comboOuvrir(c,e.target.value).then(()=>comboChoisir(c,$("li",c)));      // liste pas encore à jour : on attend la bonne
      else comboChoisir(c,l[Math.max(i,0)]);
    }
    else if(e.key==="Escape")comboFermer(c);
    return;
  }
  if(e.key==="Escape"){if($(".modale"))A.fermer();;$(".notifs")?.remove();$("aside")?.classList.remove("ouvert");}
});
/* un texte tapé sans choisir dans la liste n'est pas enregistré : on le dit */
function verifierCombos(f){for(const c of $$(".combo",f)){const t=$("input",c);if(t.value.trim()&&!$("input[type=hidden]",c).value){t.focus();throw new Error(`« ${t.value} » : choisissez un élément dans la liste.`);}}}
const optsel=(l,v,videT)=>(videT!=null?`<option value="">${esc(videT)}</option>`:"")+l.map(o=>`<option value="${esc(o[0])}" ${String(o[0])===String(v??"")?"selected":""}>${esc(o[1])}</option>`).join("");
function champ(c,v,d={},off=false){
  const id="f_"+c.nom,a=c.aide?` <span class="aide">${esc(c.aide)}</span>`:"",l=`<label for="${id}">${esc(c.lib)}${c.requis?' <span class="r" title="obligatoire">*</span>':""}${a}</label>`,off_=off||c.lecture?"disabled":"",req=c.requis?"required":"";
  if(c.type==="bool")return`<div><label class="case"><input type="checkbox" name="${c.nom}" ${v?"checked":""} ${off_}><span>${esc(c.lib)}${a}</span></label></div>`;
  if(c.type==="textarea")return`<div class="large">${l}<textarea id="${id}" name="${c.nom}" rows="${c.grand?10:3}" ${req} ${off_}>${esc(v)}</textarea></div>`;
  if(c.type==="select")return`<div>${l}<select id="${id}" name="${c.nom}" ${req} ${off_}>${optsel(c.options,v,c.requis&&v?null:"")}</select></div>`;
  if(c.type==="ref")return`<div>${l}${combo(c.nom,c.vers,v,d[c.nom+"_lib"],{id,requis:c.requis,filtre:c.filtre||(""),off:off||c.lecture})}</div>`;
  if(c.type==="couleur")return`<div>${l}<input type="color" id="${id}" name="${c.nom}" value="${esc(v||"#1f6bff")}" ${off_}></div>`;
  if(c.type==="heure")return`<div>${l}<input type="time" id="${id}" name="${c.nom}" value="${esc(v)}" ${req} ${off_}></div>`;
  const t={int:"number",money:"number",date:"date",datetime:"datetime-local",email:"email",password:"password"}[c.type]||"text";
  if(c.type==="datetime"&&v)v=v.replace(" ","T").slice(0,16);
  return`<div>${l}<input type="${t}" id="${id}" name="${c.nom}" value="${esc(v)}" ${c.type==="money"?'step="0.01"':""} ${t==="password"?'autocomplete="new-password"':""} ${req} ${off_}></div>`;
}
function modale(titre,corps,large){$(".modale")?.remove();const m=document.createElement("div");m.className="modale";m.setAttribute("role","dialog");m.setAttribute("aria-modal","true");m.innerHTML=`<div class="card ${large?"large":""}"><h2>${esc(titre)}</h2>${corps}</div>`;m.addEventListener("mousedown",e=>{if(e.target===m)A.fermer();});document.body.append(m);$("input:not([type=hidden]),textarea,select",m)?.focus();}
A.fermer=()=>{$(".modale")?.remove();const f=APP.fermeture;APP.fermeture=null;f?.();};
/* demande un texte (motif, commentaire) */
const demander=(titre,label,ok="Valider",req=true)=>new Promise(r=>{modale(titre,`<form data-a="reponseModale"><label for="mt">${esc(label)}</label><textarea id="mt" name="t" ${req?"required":""}></textarea><div class="actions"><button>${esc(ok)}</button>${bouton("fermer","Annuler",{},"sec")}</div></form>`);A.reponseModale=d=>{$(".modale").remove();r(d.t);};});

/* ------------------------------------------------------------------ connexion */
async function connexion(msg=""){
  $(".modale")?.remove();
  const a=await fetch("/api/accueil").then(r=>r.json()).catch(()=>({produit:"MCIE",version:""}));
  document.title="Connexion · "+a.produit;
  $("#app").innerHTML=`<div class="accueil"><div class="card"><div class="entete"><img src="logo.svg" alt=""><div><b>${esc(a.produit)}</b><small>${esc(a.organisation||"")} · ${esc(APP.accroche||"")}</small></div></div>
  <p>${esc(a.accueil||"")}</p>${msg?`<div class="annonce warn">${esc(msg)}</div>`:""}
  <form data-a="entrer"><div class="f"><label for="login">Identifiant ou adresse e-mail</label><input id="login" name="login" autocomplete="username" autofocus required></div>
  <div class="f"><label for="mdp">Mot de passe</label><span class="mdp"><input id="mdp" name="mdp" type="password" autocomplete="current-password" required>${bouton("oeil","Voir",{},"sec mini")}</span></div>
  <div class="f" id="deux" hidden><label for="code">Code à 6 chiffres de votre application</label><input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6"></div>
  <button>Se connecter</button></form>${APP.sousConnexion||""}${a.annuaire?'<p class="aide">Utilisez votre compte habituel de l\'organisation.</p>':""}</div><p class="aide" style="text-align:center">${esc(a.produit)} ${esc(a.version)} · Debian 13 · Martins &amp; Cie</p></div>`;
}
A.oeil=(d,b)=>{const i=$("input",b.parentNode);i.type=i.type==="password"?"text":"password";b.textContent=i.type==="password"?"Voir":"Cacher";};
A.entrer=async(d,f)=>{
  const r=await post("connexion",d);
  if(r.code){$("#deux",f).hidden=false;$("#code",f).focus();return;}
  MOI=await get("moi");
  await APP.compteur?.();
  if(MOI.doit_changer)return premiere();
  coque();
};
function formMdp(){return`<form data-a="changerMdp"><div class="f"><label for="an">Mot de passe actuel</label><input id="an" name="ancien" type="password" autocomplete="current-password" required></div><div class="f"><label for="n1">Nouveau mot de passe <span class="aide">12 caractères minimum</span></label><input id="n1" name="nouveau" type="password" minlength="12" autocomplete="new-password" required></div><div class="f"><label for="n2">Répétez le nouveau mot de passe</label><input id="n2" name="n2" type="password" minlength="12" autocomplete="new-password" required></div><div class="actions"><button>Changer le mot de passe</button></div></form>`;}
function premiere(){$("#app").innerHTML=`<div class="accueil"><div class="card"><div class="entete"><img src="logo.svg" alt=""><div><b>Bienvenue ${esc(MOI.nom)}</b><small>première connexion</small></div></div><p>Choisissez un mot de passe personnel, connu de vous seul.</p>${formMdp()}</div></div>`;}
A.changerMdp=async d=>{if(d.nouveau!==d.n2)throw new Error("Les deux mots de passe sont différents.");await post("moi",{action:"mdp",ancien:d.ancien,nouveau:d.nouveau});dire("Mot de passe changé.");const neuf=MOI.doit_changer;MOI=await get("moi");if(neuf){await APP.compteur?.();coque();}else rendre();};
A.sortir=async()=>{APP.quitter?.();await post("deconnexion").catch(()=>{});MOI=null;location.hash="#/";connexion();};

/* ------------------------------------------------------------------ cadre et menu */
function coque(){
  $("#app").innerHTML=`<div class="app"><aside id="cote"></aside><div><header><button id="menu" class="sec" data-a="menu" aria-label="Menu">☰</button><form data-a="chercher" role="search"><input type="search" name="q" aria-label="Recherche" placeholder="${esc(APP.recherche||"Rechercher…")}"></form><span class="esp"></span>${typeof APP.actions==="function"?APP.actions():APP.actions}${bouton("notifs","Alertes",{},"sec")}<span class="qui muted">${esc(MOI.nom)}<br><small>${esc(MOI.profil_lib)}</small></span>${bouton("sortir","Quitter",{},"sec")}</header><main id="page"></main></div></div>`;
  dessinerMenu();rendre();
}
const menuCommun=()=>[...(MOI.admin?[["Administration",[["o/utilisateur","Utilisateurs"],["o/groupe","Groupes"],["reglages","Réglages"],["journal","Journal d'audit"],["api","Jetons d'API"],["systeme","Système et sauvegardes"]]]]:[]),["Mon compte",[["profil","Mon profil"],...(APP.compte||[])]]];
function dessinerMenu(){
  const c=$("#cote");if(!c)return;
  const ici=ROUTE||location.hash.slice(2),plies=MOI.prefs.plies||APP.plies,haut=c.scrollTop,liste=[...APP.menu(),...menuCommun()].filter(g=>g[1].length);
  const tous=liste.flatMap(g=>g[1].map(x=>x[0])),exact=tous.includes(ici),actif=u=>u===ici||(!exact&&u&&!u.includes("?")&&(ici.startsWith(u+"/")||ici.startsWith(u+"?")));
  c.innerHTML=`<a class="marque" href="#/"><img src="logo.svg" alt=""><span><b>${esc(MOI.produit)}</b><small>version ${esc(MOI.version)}</small></span></a><div class="org" title="${esc(MOI.organisation)}">${esc(MOI.organisation)}</div>`+liste.map(([g,l])=>`<details data-g="${esc(g)}" ${plies.includes(g)&&!l.some(x=>actif(x[0]))?"":"open"}><summary>${esc(g)}</summary>${l.map(([u,t,n,r])=>`<a class="l ${actif(u)?"on":""}" href="#/${u}"><span>${esc(t)}</span>${n?`<span class="nb ${r?"rouge":""}">${n}</span>`:""}</a>`).join("")}</details>`).join("")+`<div class="pied">Debian 13 · Martins &amp; Cie</div>`;
  c.scrollTop=haut;
  $$("summary",c).forEach(s=>s.addEventListener("click",()=>setTimeout(()=>{MOI.prefs.plies=$$("details:not([open])",c).map(d=>d.dataset.g);enregistrerPrefs();})));
  const n=$('[data-a="notifs"]');if(n)n.innerHTML="Alertes"+(MOI.compteurs.notifs?` <span class="nb rouge">${MOI.compteurs.notifs}</span>`:"");
}
const enregistrerPrefs=()=>post("moi",{action:"prefs",prefs:MOI.prefs}).catch(()=>{});
async function compter(){if(!MOI)return;try{MOI.compteurs=await get("compteurs");await APP.compteur?.();dessinerMenu();}catch(e){}}
setInterval(()=>{if(MOI&&!document.hidden&&!MOI.doit_changer)compter();},60000);
A.menu=()=>$("#cote").classList.toggle("ouvert");
A.chercher=d=>{if(d.q.trim())aller("recherche?q="+encodeURIComponent(d.q.trim()));};
A.notifs=async()=>{
  if($(".notifs"))return $(".notifs").remove();
  const l=await get("notifs"),d=document.createElement("div");d.className="notifs";
  d.innerHTML=(l.length?l.map(n=>`<a class="${n.lu?"":"neuf"}" href="#/${esc(n.url||"")}">${esc(n.texte)}<small>${jma(n.date)}</small></a>`).join("")+bouton("notifsLues","Tout marquer comme lu",{},"sec mini"):vide("Aucune alerte."));
  $("header").append(d);
};
A.notifsLues=async()=>{await post("notifs");$(".notifs")?.remove();compter();};
document.addEventListener("click",e=>{if(!e.target.closest(".notifs,[data-a=notifs]"))$(".notifs")?.remove();if(e.target.closest("aside a"))$("#cote").classList.remove("ouvert");});
const aller=u=>{if(location.hash==="#/"+u)rendre();else location.hash="#/"+u;};

/* ------------------------------------------------------------------ routage */
const P={};
async function rendre(){
  if(APP.publique?.(location.hash.replace(/^#\/?/,"")))return;
  if(!MOI)return connexion();
  if(!$("#page"))return coque();
  APP.quitter?.();const t=++TOUR;ROUTE=location.hash.replace(/^#\/?/,"");
  const [ch,q]=ROUTE.split("?"),s=ch.split("/").map(decodeURIComponent),par=Object.fromEntries(new URLSearchParams(q||""));
  dessinerMenu();
  const f=s[0]==="o"?(s[2]?P.objet:P.objetListe):P[s[0]||"accueil"];
  let h;
  try{h=f?await f(s,par):vide("Cette page n'existe pas.");}catch(e){if(!MOI)return;h=`<div class="annonce ko">${esc(e.message)}</div><p><a href="#/">Retour à l'accueil</a></p>`;}
  if(t!==TOUR||!$("#page"))return;
  const page=$("#page"),memePage=page.dataset.r===ROUTE,y=scrollY;
  page.innerHTML=h;page.dataset.r=ROUTE;if(!memePage)scrollTo(0,0);else scrollTo(0,y);
  document.title=($("h1",page)?.firstChild?.textContent.trim()||"Accueil")+" · "+MOI.produit;
  P.apres?.();P.apres=null;
}
addEventListener("hashchange",()=>{if($(".modale")){APP.fermeture=null;$(".modale").remove();}rendre();});

const tuile=(t,n,u,c="")=>`<${u?`a href="#/${u}"`:"div"} class="tuile ${c}"><small>${esc(t)}</small><b>${n}</b></${u?"a":"div"}>`;
/* histogramme à une ou deux séries : l=[{k:"libellé",v:[a,b]}] */
function barresV(z,l,noms,unite=""){
  if(!z)return;
  if(!l.some(x=>x.v.some(Boolean))){z.innerHTML=vide("Aucune donnée sur la période.");return;}
  const W=640,H=210,g=34,b=24,C=["var(--s1)","var(--s2)"],max=Math.max(2,...l.flatMap(x=>x.v)),pas=Math.max(1,Math.ceil(max/4)),haut=pas*4,Y=v=>8+(H-b-8)*(1-v/haut),dx=(W-g)/l.length,n=noms.length,bw=Math.min(18,Math.max(2,(dx-4-2*n)/n)),saut=Math.ceil(l.length/12);
  const bar=(x,v,c)=>{if(!v)return"";const y=Y(v),h=H-b-y,r=Math.min(3,bw/2,h);return`<path fill="${c}" d="M${x} ${y+h}v${-(h-r)}q0 ${-r} ${r} ${-r}h${bw-2*r}q${r} 0 ${r} ${r}v${h-r}z"/>`;};
  z.innerHTML=`${n>1?`<div class="legende">${noms.map((t,i)=>`<span><i style="background:${C[i]}"></i>${esc(t)}</span>`).join("")}</div>`:""}<svg class="graph" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(noms.join(", "))}">${[0,1,2,3,4].map(i=>`<line x1="${g}" x2="${W}" y1="${Y(i*pas)}" y2="${Y(i*pas)}" stroke="#17294a"/><text x="${g-6}" y="${Y(i*pas)+4}" text-anchor="end">${i*pas}</text>`).join("")}${l.map((x,i)=>{const c=g+i*dx+dx/2-n*(bw+2)/2+1;return`<g>${x.v.map((v,j)=>bar(c+j*(bw+2),v,C[j])).join("")}${i%saut?"":`<text x="${g+i*dx+dx/2}" y="${H-7}" text-anchor="middle">${esc(x.k)}</text>`}<rect data-bulle="${esc(x.k)}${x.v.map((v,j)=>"\n"+esc(noms[j])+" : "+v+unite).join("")}" x="${g+i*dx}" y="0" width="${dx}" height="${H-b}" fill="transparent"/></g>`;}).join("")}</svg>`;
}
const barresH=(l,f)=>{const m=Math.max(1,...l.map(x=>x.n));return l.some(x=>x.n)?`<div class="barres">${l.map(x=>`<span>${f?f(x):esc(x.nom)}</span><div class="p"><i style="width:${100*x.n/m}%"></i></div><span class="v">${x.n}</span>`).join("")}</div>`:vide("Aucune donnée.");};
document.addEventListener("mousemove",e=>{const r=e.target.closest?.("[data-bulle]");let b=$(".bulle");if(!r)return b?.remove();if(!b){b=document.createElement("div");b.className="bulle";document.body.append(b);}b.textContent=r.dataset.bulle;b.style.left=Math.min(e.clientX+14,innerWidth-150)+"px";b.style.top=e.clientY+14+"px";});

/* ------------------------------------------------------------------ listes */
const pages=(r)=>{const n=Math.ceil(r.total/r.taille);return`<div class="barre" style="padding:10px 14px;margin:0"><span class="muted">${r.total} résultat${r.total>1?"s":""}</span><span class="esp"></span>${n>1?`${r.page>1?bouton("page","Précédent",{p:r.page-1},"sec mini"):""}<span class="muted">page ${r.page} sur ${n}</span>${r.page<n?bouton("page","Suivant",{p:r.page+1},"sec mini"):""}`:""}</div>`;};
function changerQ(o){const [c,q]=ROUTE.split("?"),p=Object.fromEntries(new URLSearchParams(q||""));Object.assign(p,o);aller(c+(qs(p)?"?"+qs(p):""));}
A.page=d=>changerQ({page:d.p});
A.filtre=(d,s)=>changerQ({[s.name]:s.value,page:""});
A.filtrer=d=>changerQ(Object.assign(d,{page:""}));
A.tri=d=>{const p=new URLSearchParams(ROUTE.split("?")[1]||"");changerQ({tri:d.c,sens:p.get("tri")===d.c&&p.get("sens")!=="desc"?"desc":"asc",page:""});};
const th=(c,t,q,n="")=>`<th class="${n}" ${q.tri===c?`aria-sort="${q.sens==="desc"?"descending":"ascending"}"`:""}><button data-a="tri" data-c="${c}">${esc(t)}${q.tri===c?(q.sens==="desc"?" ▾":" ▴"):""}</button></th>`;
const valeur=(c,l)=>{const v=l[c.nom];if(v==null||v==="")return"";if(c.type==="ref")return esc(l[c.nom+"_lib"]);if(c.type==="bool")return v?'<span class="badge ok">Oui</span>':'<span class="muted">Non</span>';if(c.type==="select")return esc(lib(c.options,v));if(c.type==="date")return jma(v,false);if(c.type==="couleur")return`<span class="pastille" style="background:${esc(v)}"></span>`;if(c.type==="datetime")return jma(v);if(c.type==="money")return euros(v);return esc(v);};
P.objetListe=async([,k],q)=>{
  const o=MOI.objets[k];if(!o)return vide("Cette page n'est pas accessible avec votre profil.");
  const r=await get(`o/${k}?${qs(q)}`),cols=o.champs.filter(c=>c.liste),sel=o.champs.filter(c=>c.type==="select"&&c.liste).slice(0,2);
  const refs=o.champs.filter(c=>c.type==="ref"&&q["f_"+c.nom]);
  return`<h1>${esc(o.libs)}</h1><div class="barre"><form data-a="filtrer"><input type="search" name="q" value="${esc(q.q)}" placeholder="Rechercher" aria-label="Rechercher"></form>${sel.map(c=>`<select data-a="filtre" name="f_${c.nom}" aria-label="${esc(c.lib)}">${optsel(c.options,q["f_"+c.nom],c.lib+" : tous")}</select>`).join("")}
  ${refs.map(c=>bouton("sansFiltre",`${c.lib} filtré ✕`,{c:"f_"+c.nom},"sec mini")).join("")}${APP.outils?.[k]?.(q)||""}<span class="esp"></span><a class="btn sec" href="/api/o/${k}/csv?${qs(Object.assign({},q,{page:""}))}">Exporter (CSV)</a>${o.ecrire?`<a class="btn sec" href="#/import/${k}">Importer</a><a class="btn" href="#/o/${k}/nouveau">Ajouter</a>`:""}</div>
  <div class="card plat"><div class="defile"><table><thead><tr>${cols.map(c=>th(c.nom,c.lib,q,["int","money"].includes(c.type)?"n":"")).join("")}</tr></thead><tbody>${r.lignes.map(l=>`<tr>${cols.map((c,i)=>`<td class="${["int","money"].includes(c.type)?"n":""}">${i?(APP.cellules?.[k]?.[c.nom]?APP.cellules[k][c.nom](l,c):valeur(c,l)):`<a class="t" href="#/o/${k}/${l.id}">${valeur(c,l)||"(sans nom)"}</a>`}</td>`).join("")}</tr>`).join("")||`<tr><td colspan="${cols.length}">${vide("Aucun élément.")}</td></tr>`}</tbody></table></div>${pages(r)}</div>`;
};
A.sansFiltre=d=>changerQ({[d.c]:"",page:""});

/* ------------------------------------------------------------------ fiche d'un objet */
const tab=(t,l,f)=>`<div class="card"><h2>${esc(t)} <span class="muted">(${l.length})</span></h2>${l.length?`<div class="defile"><table><tbody>${l.map(f).join("")}</tbody></table></div>`:vide("Aucun.")}</div>`;
P.objet=async([,k,i],q)=>{
  const o=MOI.objets[k];if(!o)return vide("Cette page n'est pas accessible avec votre profil.");
  const neuf=i==="nouveau",d=neuf?Object.fromEntries(o.champs.filter(c=>"defaut" in c).map(c=>[c.nom,c.defaut])):await get(`o/${k}/${i}`);
  if(neuf)Object.assign(d,q);
  const p=d._plus||{},off=!o.ecrire,sec={};
  for(const c of o.champs){if(neuf&&c.lecture)continue;if(d.source==="annuaire"&&["mdp","doit_changer"].includes(c.nom))continue;(sec[c.section||"Identification"]??=[]).push(c);}
  let h=`<h1>${neuf?"Ajouter : "+esc(o.lib.toLowerCase()):esc(d._titre||d.nom||"(sans nom)")} ${neuf?"":`<small>${esc(o.lib)}</small>`}</h1>${!neuf&&APP.avant?.[k]?APP.avant[k](d,p):""}
  <form data-a="enregistrer" data-k="${k}" data-i="${neuf?"":i}">${Object.entries(sec).map(([s,l])=>`<div class="card"><h2>${esc(s)}</h2><div class="champs">${l.map(c=>champ(c,d[c.nom],d,off)).join("")}</div></div>`).join("")}
  <div class="actions" style="margin:0 0 18px">${off?"":`<button>Enregistrer</button>`}<a class="btn sec" href="#/${APP.retour?.[k]?.(d)||"o/"+k}">Retour</a>${!neuf&&!off?bouton("supprimerO","Supprimer",{k,i,vers:APP.retour?.[k]?.(d)||"o/"+k,confirmer:"Supprimer définitivement ?"},"danger"):""}</div></form>`;
  if(neuf)return h;
  if(APP.fiches[k])h+=await APP.fiches[k](d,p,off,i);
  if(k==="groupe")h+=`<div class="card"><h2>Membres (${p.membres.length})</h2><ul class="puces">${p.membres.map(u=>`<li>${lienO("utilisateur",u.id,[u.prenom,u.nom].filter(Boolean).join(" ")||u.login)}${off?"":bouton("membre","✕",{i,u:u.id},"x")}</li>`).join("")}</ul>${off?"":`<form data-a="membreNeuf" data-i="${i}" class="barre"><div style="flex:1">${combo("utilisateur_id","utilisateur","","",{ph:"Utilisateur…",aria:"Utilisateur"})}</div><button class="sec">Ajouter</button></form>`}</div>`;
  if(k==="utilisateur")h+=`<div class="card"><h2>Groupes</h2>${p.groupes.map(g=>`<p>${lienO("groupe",g.id,g.nom)}</p>`).join("")||vide("Aucun.")}${p.totp?`<p>${badge("Double authentification active","ok")}</p>${off?"":bouton("sans2fa","Retirer la double authentification",{i,confirmer:"Retirer la double authentification de ce compte ?"},"sec mini")}`:""}</div>`;
  if(p.documents)h+=`<div class="card"><h2>Documents</h2>${docs(p.documents,!off)}${off?"":depot(k,i)}</div>`;
  if(p.historique)h+=historique(p.historique);
  return h;
};
const historique=l=>`<details class="card"><summary><b>Historique</b> <span class="muted">(${l.length})</span></summary><div class="defile"><table><tbody>${l.map(x=>`<tr><td style="white-space:nowrap">${jma(x.date)}</td><td>${esc(x.auteur)}</td><td>${esc(x.action)}</td><td style="white-space:pre-line">${esc(x.detail)}</td></tr>`).join("")}</tbody></table></div></details>`;
const docs=(l,suppr)=>l.length?`<ul class="puces">${l.map(d=>`<li><span><a href="/api/document/${d.id}?voir=1" target="_blank" rel="noopener">${esc(d.nom)}</a> <span class="muted">${taille(d.taille)}${d.auteur?" · "+esc(d.auteur):""}</span></span>${suppr?bouton("docSuppr","✕",{i:d.id,confirmer:"Supprimer ce document ?"},"x"):""}</li>`).join("")}</ul>`:"";
const depot=(objet,i)=>`<form class="depot" data-a="envoyerDocs" data-objet="${objet}" data-i="${i}"><input type="file" multiple aria-label="Fichiers à joindre"><button class="sec mini">Joindre</button></form>`;
async function envoyerFichiers(f,objet,i){for(const x of f)await api("POST",`document?${qs({objet,id:i,nom:x.name})}`,x,true);}
A.envoyerDocs=async(d,f)=>{const l=$("input[type=file]",f).files;if(!l.length)throw new Error("Choisissez un fichier.");await envoyerFichiers(l,f.dataset.objet,f.dataset.i);dire("Fichier joint.");rendre();};
A.docSuppr=async d=>{await api("DELETE","document/"+d.i);rendre();};
A.enregistrer=async(d,f)=>{verifierCombos(f);const {k,i}=f.dataset;const r=i?await put(`o/${k}/${i}`,d):await post("o/"+k,d);dire("Enregistré.");if(APP.apresEnregistrement?.[k]?.(d,r,i))return;aller(`o/${k}/${r.id}`);};
A.supprimerO=async d=>{const r=await api("DELETE",`o/${d.k}/${d.i}`);dire(r.message);aller(d.vers||"o/"+d.k);};
A.membre=async d=>{await post(`groupe/${d.i}/membre`,{utilisateur_id:d.u,retirer:1});rendre();};
A.membreNeuf=async(d,f)=>{if(!d.utilisateur_id)throw new Error("Choisissez un utilisateur.");await post(`groupe/${f.dataset.i}/membre`,d);rendre();};
A.sans2fa=async d=>{await post(`utilisateur/${d.i}/sans2fa`);rendre();};
A.imprimer=()=>print();
P.recherche=async(s,q)=>{const l=await get("recherche?"+qs(q));return`<h1>Recherche : ${esc(q.q)}</h1><div class="card">${l.length?`<table><tbody>${l.map(x=>`<tr><td><a class="t" href="#/${esc(x.url)}">${esc(x.nom)}</a></td><td class="muted">${esc(x.type)}</td><td class="muted">${esc(x.plus)}</td></tr>`).join("")}</tbody></table>`:vide("Aucun résultat.")}</div>`;};

/* ------------------------------------------------------------------ profil, import */
P.profil=async()=>`<h1>Mon profil</h1><div class="grille"><div class="card"><h2>Compte</h2><p><b>${esc(MOI.nom)}</b> (${esc(MOI.login)})<br>${esc(MOI.mail||"sans adresse e-mail")}<br>${esc(MOI.profil_lib)}</p>${MOI.source==="annuaire"?'<p class="aide">Votre mot de passe est celui de l\'annuaire de l\'organisation.</p>':""}</div><div class="card"><h2>Double authentification</h2>${MOI.totp?`<p><span class="badge ok">Active</span></p><form data-a="fa_fin"><input type="hidden" name="action" value="2fa_arret"><label for="fc">Code à 6 chiffres, pour la désactiver</label><input id="fc" name="code" inputmode="numeric" maxlength="6" required><div class="actions"><button class="sec">Désactiver</button></div></form>`:`<p>Ajoutez un code à 6 chiffres à la connexion, avec une application comme FreeOTP ou Aegis.</p><div id="fa">${bouton("fa_debut","Activer")}</div>`}</div></div>${MOI.source==="annuaire"?"":`<div class="card accueil" style="margin:0;max-width:520px"><h2>Changer mon mot de passe</h2>${formMdp()}</div>`}${await APP.profil?.()||""}`;
A.fa_debut=async()=>{const r=await post("moi",{action:"2fa_debut"});$("#fa").innerHTML=`<p>Dans l'application, ajoutez un compte avec cette clé (type : temporel, 6 chiffres) :</p><p><code>${r.secret.match(/.{4}/g).join(" ")}</code></p><p class="aide"><a href="${esc(r.uri)}">Ouvrir dans l'application</a> si elle est sur cet appareil.</p><form data-a="fa_fin"><input type="hidden" name="action" value="2fa_fin"><label for="fc">Code affiché par l'application</label><input id="fc" name="code" inputmode="numeric" maxlength="6" required><div class="actions"><button>Confirmer</button></div></form>`;$("#fc").focus();};
A.fa_fin=async d=>{await post("moi",d);MOI=await get("moi");dire("Enregistré.");rendre();};
P.import=async([,k])=>{const o=MOI.objets[k];if(!o?.ecrire)return vide("Accès refusé.");return`<h1>Importer : ${esc(o.libs.toLowerCase())}</h1><div class="card"><p>Choisissez un fichier CSV : un export d'Excel, de LibreOffice ou d'une autre application. La première ligne contient les noms des colonnes.</p><p class="aide">Reconnues : ${esc(o.champs.filter(c=>!c.lecture&&c.type!=="password").map(c=>c.lib).join(", "))}.</p><form data-a="importer" data-k="${k}"><input type="file" id="csv" accept=".csv,text/csv" required aria-label="Fichier CSV"><div class="actions"><button>Vérifier le fichier</button><a class="btn sec" href="#/o/${k}">Retour</a></div></form><div id="bilan"></div></div>`;};
let csv="";
async function lireCsv(f){const b=await f.arrayBuffer();try{return new TextDecoder("utf-8",{fatal:true}).decode(b);}catch(e){return new TextDecoder("windows-1252").decode(b);}}
A.importer=async(d,f)=>{csv=await lireCsv($("#csv",f).files[0]);await bilan(f.dataset.k,true);};
async function bilan(k,simuler){const r=await post(`o/${k}/import`,{texte:csv,simuler});$("#bilan").innerHTML=`<h3>${simuler?"Vérification (rien n'est encore enregistré)":"Import terminé"}</h3><p><span class="badge ok">${r.crees} à créer</span> <span class="badge">${r.modifies} à mettre à jour</span> <span class="badge ${r.erreurs_total?"ko":"gris"}">${r.erreurs_total} erreur(s)</span></p><p class="aide">Colonnes utilisées : ${esc(r.colonnes.join(", "))}.${r.ignorees.length?" Ignorées : "+esc(r.ignorees.join(", "))+".":""}</p>${r.erreurs.length?`<pre>${esc(r.erreurs.join("\n"))}</pre>`:""}${simuler&&r.crees+r.modifies?bouton("importerVrai",`Importer ${r.crees+r.modifies} ligne(s)`,{k}):""}`.replace(/à créer/,simuler?"à créer":"créé(s)").replace(/à mettre à jour/,simuler?"à mettre à jour":"mis à jour");}
A.importerVrai=d=>bilan(d.k,false);

/* ------------------------------------------------------------------ administration */
P.journal=async(s,q)=>{const r=await get("admin/journal?"+qs(q));return`<h1>Journal d'audit</h1><div class="barre"><form data-a="filtrer"><input type="search" name="q" value="${esc(q.q)}" placeholder="Auteur, action, adresse IP…" aria-label="Filtrer"></form></div><div class="card plat"><div class="defile"><table><thead><tr><th>Date</th><th>Auteur</th><th>Action</th><th>Objet</th><th>Détail</th><th>IP</th></tr></thead><tbody>${r.lignes.map(x=>`<tr><td style="white-space:nowrap">${jma(x.date)}</td><td>${esc(x.auteur)}</td><td>${esc(x.action)}</td><td>${esc(x.objet)} ${x.objet_id||""}</td><td style="white-space:pre-line;overflow-wrap:anywhere">${esc(x.detail)}</td><td>${esc(x.ip)}</td></tr>`).join("")}</tbody></table></div>${pages(r)}</div>`;};
const REG=()=>[
  ["Organisation",[["organisation","Nom de l'organisation"],["url","Adresse du portail","text","utilisée dans les courriels et les liens, ex. https://exemple.fr:"+location.port],["accueil","Message d'accueil","textarea"],["session_heures","Déconnexion après (heures d'inactivité)","int"],["taille_max_mo","Taille maximale d'une pièce jointe (Mo)","int"]]],
  ...APP.reglages,
  ["Courriel : envoi (SMTP)",[["smtp_actif","Envoyer les notifications par courriel","bool"],["smtp_hote","Serveur","text","ex. mail.inframcie.fr"],["smtp_port","Port","int"],["smtp_securite","Sécurité","select",[["starttls","STARTTLS (587)"],["ssl","TLS direct (465)"],["aucune","Aucune (réseau local)"]]],["smtp_user","Identifiant"],["smtp_mdp","Mot de passe","password"],["smtp_de","Adresse d'expédition","text","ex. support@exemple.fr"],["smtp_verifier","Vérifier le certificat du serveur","bool"]],[["smtp","Envoyer un essai à mon adresse"]]],
  ["Annuaire LDAP / Active Directory",[["ldap_actif","Autoriser la connexion avec l'annuaire","bool"],["ldap_modele","Type d'annuaire","select",[["synology","Synology LDAP Server"],["openldap","OpenLDAP"],["ad","Active Directory"]]],["ldap_uri","Adresse","text","ex. ldaps://192.168.0.10:636"],["ldap_starttls","STARTTLS (avec ldap://)","bool"],["ldap_base","Base de recherche","text","ex. dc=martinscie,dc=lan"],["ldap_dn","Compte de lecture (DN)"],["ldap_mdp","Mot de passe","password"],["ldap_filtre","Filtre"],["ldap_login","Attribut identifiant"],["ldap_nom","Attribut nom"],["ldap_prenom","Attribut prénom"],["ldap_mail","Attribut e-mail"],["ldap_profil","Profil des nouveaux comptes","select",Object.entries(MOI.profils).filter(x=>x[0]!=="admin")],["ldap_verifier","Vérifier le certificat de l'annuaire","bool"]],[["ldap","Tester"],["ldap_sync","Synchroniser les comptes"]]],
  ["Sauvegarde",[["sauvegarde_auto","Sauvegarde quotidienne","bool"],["sauvegarde_garder","Nombre de sauvegardes conservées","int"]]]];
P.reglages=async()=>{const p=await get("param");return`<h1>Réglages</h1>${REG().map(([t,l,b])=>`<form class="card" data-a="regler"><h2>${t}</h2><div class="champs">${l.map(([nom,lb,type="text",x])=>type==="time"?`<div><label for="f_${nom}">${lb}</label><input type="time" id="f_${nom}" name="${nom}" value="${esc(p[nom])}"></div>`:champ({nom,lib:lb,type,aide:type==="select"?"":x,options:type==="select"?x:[]},p[nom])).join("")}</div><div class="actions"><button>Enregistrer</button>${(b||[]).map(([a,n])=>bouton("essai",n,{e:a},"sec")).join("")}</div></form>`).join("")}<p class="aide">Les boutons d'essai utilisent les réglages enregistrés.</p>`;};
A.regler=async d=>{await put("param",d);MOI=await get("moi");dessinerMenu();dire("Réglages enregistrés.");};
A.essai=async d=>{dire((await post("admin/"+d.e)).message);};
document.addEventListener("change",async e=>{if(e.target.name==="ldap_modele"){const m=await post("admin/ldap_modele",{modele:e.target.value}).catch(()=>({}));for(const[k,v]of Object.entries(m))e.target.form.elements[k].value=v;}});
P.systeme=async()=>{const [d,c]=await Promise.all([get("admin/etat"),get("admin/courriels")]);return`<h1>Système et sauvegardes</h1><div class="tuiles">${Object.entries(d.nombres).map(([k,v])=>tuile(k,v)).join("")}${tuile("Base",taille(d.base))}${tuile("Pièces jointes",taille(d.documents))}${tuile("Disque libre",taille(d.disque_libre),"",d.disque_libre<2e9?"ko":"")}</div>
  <div class="grille"><div class="card"><h2>Tâches automatiques</h2><table><tbody>${Object.entries(d.taches).map(([k,t])=>`<tr><td>${esc(k)}</td><td><span class="badge ${t.ok?"ok":"ko"}">${esc(t.texte)}</span></td><td class="muted">${jma(t.date)}</td></tr>`).join("")||`<tr><td>${vide("Premier passage dans quelques secondes.")}</td></tr>`}</tbody></table></div>
  <div class="card"><h2>Sauvegardes</h2><p class="aide">${APP.noteSauvegarde||"Base et documents"}, dans ${esc(d.donnees)}/sauvegardes. Copiez-les aussi sur une autre machine (NAS). Restauration : <code>sudo ${esc(d.slug)}-restaurer ARCHIVE</code></p><ul class="puces">${d.sauvegardes.map(s=>`<li><a href="/api/sauvegarde/${esc(s.nom)}">${esc(s.nom)}</a><span class="muted">${taille(s.taille)}</span></li>`).join("")}</ul>${bouton("sauvegarder","Sauvegarder maintenant")}</div></div>
  <div class="card"><h2>Courriels envoyés</h2>${c.some(x=>x.etat==="erreur")?bouton("renvoyer","Réessayer les envois en échec",{},"sec mini"):""}<div class="defile" style="max-height:360px;overflow:auto"><table><tbody>${c.map(x=>`<tr><td>${jma(x.date)}</td><td>${esc(x.a)}</td><td>${esc(x.sujet)}</td><td><span class="badge ${({envoye:"ok",erreur:"ko"})[x.etat]||"warn"}">${({envoye:"envoyé",erreur:"échec",attente:"en attente"})[x.etat]}</span><div class="aide">${esc(x.erreur)}</div></td></tr>`).join("")||`<tr><td>${vide("Aucun.")}</td></tr>`}</tbody></table></div></div><p class="aide">${esc(MOI.produit)} ${esc(d.version)} · Python ${esc(d.python)}</p>`;};
A.sauvegarder=async()=>{dire((await post("admin/sauvegarder")).message);rendre();};
A.renvoyer=async()=>{await post("admin/renvoyer");rendre();};
P.api=async()=>{const l=await get("admin/jetons");return`<h1>Jetons d'API</h1><div class="card"><p>Un jeton permet à un outil ou à un script d'utiliser l'application avec les droits d'un compte. Choisissez un compte dédié, avec le profil le plus limité possible.</p><form data-a="jeton" class="barre"><input name="nom" required placeholder="Nom, ex. script de sauvegarde" aria-label="Nom" style="width:200px"><div style="min-width:220px">${combo("utilisateur_id","utilisateur","","",{ph:"Compte utilisé",aria:"Compte"})}</div><button>Créer</button></form><div id="jeton"></div></div><div class="card"><table><tbody>${l.map(j=>`<tr><td>${esc(j.nom)}</td><td>${esc(j.login)}</td><td>créé le ${jma(j.cree)}</td><td>${j.vu?"utilisé le "+jma(j.vu):"jamais utilisé"}</td><td>${bouton("jetonSuppr","Supprimer",{i:j.id,confirmer:"Supprimer ce jeton ?"},"danger mini")}</td></tr>`).join("")||`<tr><td>${vide("Aucun jeton.")}</td></tr>`}</tbody></table></div>${APP.exempleApi?`<div class="card"><h2>Exemple</h2><pre>${esc(APP.exempleApi())}</pre></div>`:""}`;};
A.jeton=async(d,f)=>{verifierCombos(f);if(!d.utilisateur_id)throw new Error("Choisissez le compte utilisé par le jeton.");const r=await post("admin/jeton",d);await rendre();$("#jeton").innerHTML=`<div class="annonce warn"><b>Copiez ce jeton maintenant, il ne sera plus affiché :</b><p><code>${esc(r.jeton)}</code></p></div>`;};
A.jetonSuppr=async d=>{await post("admin/jeton_suppr",{id:d.i});rendre();};

/* ------------------------------------------------------------------ démarrage (appelé à la fin de app.js) */
async function demarrer(){
  if(APP.publique?.(location.hash.replace(/^#\/?/,"")))return;
  try{MOI=await get("moi");}catch(e){return connexion();}
  await APP.compteur?.();
  if(MOI.doit_changer)premiere();else coque();
}
