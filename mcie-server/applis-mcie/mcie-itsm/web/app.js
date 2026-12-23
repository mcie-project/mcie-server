/* MCIE ITSM : interface web (aucune dépendance, aucun appel extérieur) */
"use strict";
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let MOI=null,ROUTE="",TOUR=0;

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
const prio=n=>`<span class="pr p${n}"><i></i>${esc(MOI.priorites[n]||"")}</span>`;
const COUL={nouveau:"",attribue:"",planifie:"",attente:"warn",approbation:"warn",evaluation:"warn",observation:"warn",test:"warn",resolu:"ok",clos:"gris",refuse:"ko"};
const statut=(g,s)=>`<span class="badge ${COUL[s]||""}">${esc(lib(MOI.itil[g].statuts,s))}</span>`;
const vide=t=>`<div class="vide">${esc(t)}</div>`;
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
const combo=(nom,vers,val="",texte="",o={})=>`<div class="combo" data-vers="${vers}" data-filtre="${o.filtre||""}"><input type="text" id="${o.id||"c_"+nom}" autocomplete="off" role="combobox" aria-expanded="false" ${o.aria?`aria-label="${esc(o.aria)}"`:""} placeholder="${esc(o.ph||"Rechercher…")}" value="${esc(texte)}" ${o.requis?"required":""} ${o.off?"disabled":""}><input type="hidden" name="${nom}" value="${esc(val??"")}"></div>`;
let comboT;
async function comboOuvrir(c,q){
  clearTimeout(comboT);const n=c._n=(c._n||0)+1;
  const l=await get(`choix/${c.dataset.vers}?${qs({q,filtre:c.dataset.filtre})}`).catch(()=>[]);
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
  if(e.key==="Escape"){$(".modale")?.remove();$(".notifs")?.remove();$("aside")?.classList.remove("ouvert");}
});
/* un texte tapé sans choisir dans la liste n'est pas enregistré : on le dit */
function verifierCombos(f){for(const c of $$(".combo",f)){const t=$("input",c);if(t.value.trim()&&!$("input[type=hidden]",c).value){t.focus();throw new Error(`« ${t.value} » : choisissez un élément dans la liste.`);}}}
const optsel=(l,v,videT)=>(videT!=null?`<option value="">${esc(videT)}</option>`:"")+l.map(o=>`<option value="${esc(o[0])}" ${String(o[0])===String(v??"")?"selected":""}>${esc(o[1])}</option>`).join("");
function champ(c,v,d={},off=false){
  const id="f_"+c.nom,a=c.aide?` <span class="aide">${esc(c.aide)}</span>`:"",l=`<label for="${id}">${esc(c.lib)}${c.requis?' <span class="r" title="obligatoire">*</span>':""}${a}</label>`,off_=off||c.lecture?"disabled":"",req=c.requis?"required":"";
  if(c.type==="bool")return`<div><label class="case"><input type="checkbox" name="${c.nom}" ${v?"checked":""} ${off_}><span>${esc(c.lib)}${a}</span></label></div>`;
  if(c.type==="textarea")return`<div class="large">${l}<textarea id="${id}" name="${c.nom}" rows="${c.grand?10:3}" ${req} ${off_}>${esc(v)}</textarea></div>`;
  if(c.type==="select")return`<div>${l}<select id="${id}" name="${c.nom}" ${req} ${off_}>${optsel(c.options,v,c.requis&&v?null:"")}</select></div>`;
  if(c.type==="ref")return`<div>${l}${combo(c.nom,c.vers,v,d[c.nom+"_lib"],{id,requis:c.requis,filtre:c.filtre||(c.nom==="technicien_id"?"staff":""),off:off||c.lecture})}</div>`;
  const t={int:"number",money:"number",date:"date",datetime:"datetime-local",email:"email",password:"password"}[c.type]||"text";
  if(c.type==="datetime"&&v)v=v.replace(" ","T").slice(0,16);
  return`<div>${l}<input type="${t}" id="${id}" name="${c.nom}" value="${esc(v)}" ${c.type==="money"?'step="0.01"':""} ${t==="password"?'autocomplete="new-password"':""} ${req} ${off_}></div>`;
}
function modale(titre,corps){$(".modale")?.remove();const m=document.createElement("div");m.className="modale";m.setAttribute("role","dialog");m.setAttribute("aria-modal","true");m.innerHTML=`<div class="card"><h2>${esc(titre)}</h2>${corps}</div>`;m.addEventListener("mousedown",e=>{if(e.target===m)m.remove();});document.body.append(m);$("input:not([type=hidden]),textarea,select",m)?.focus();}
A.fermer=()=>$(".modale")?.remove();
/* demande un texte (motif, commentaire) */
const demander=(titre,label,ok="Valider",req=true)=>new Promise(r=>{modale(titre,`<form data-a="reponseModale"><label for="mt">${esc(label)}</label><textarea id="mt" name="t" ${req?"required":""}></textarea><div class="actions"><button>${esc(ok)}</button>${bouton("fermer","Annuler",{},"sec")}</div></form>`);A.reponseModale=d=>{$(".modale").remove();r(d.t);};});

/* ------------------------------------------------------------------ connexion */
async function connexion(msg=""){
  $(".modale")?.remove();
  const a=await fetch("/api/accueil").then(r=>r.json()).catch(()=>({produit:"MCIE ITSM",version:""}));
  document.title="Connexion · MCIE ITSM";
  $("#app").innerHTML=`<div class="accueil"><div class="card"><div class="entete"><img src="logo.svg" alt=""><div><b>MCIE ITSM</b><small>${esc(a.organisation||"")} · assistance et parc informatique</small></div></div>
  <p>${esc(a.accueil||"")}</p>${msg?`<div class="annonce warn">${esc(msg)}</div>`:""}
  <form data-a="entrer"><div class="f"><label for="login">Identifiant ou adresse e-mail</label><input id="login" name="login" autocomplete="username" autofocus required></div>
  <div class="f"><label for="mdp">Mot de passe</label><span class="mdp"><input id="mdp" name="mdp" type="password" autocomplete="current-password" required>${bouton("oeil","Voir",{},"sec mini")}</span></div>
  <div class="f" id="deux" hidden><label for="code">Code à 6 chiffres de votre application</label><input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6"></div>
  <button>Se connecter</button></form>${a.annuaire?'<p class="aide">Utilisez votre compte habituel de l\'organisation.</p>':""}</div><p class="aide" style="text-align:center">MCIE ITSM ${esc(a.version)} · Debian 13 · Martins &amp; Cie</p></div>`;
}
A.oeil=(d,b)=>{const i=$("input",b.parentNode);i.type=i.type==="password"?"text":"password";b.textContent=i.type==="password"?"Voir":"Cacher";};
A.entrer=async(d,f)=>{
  const r=await post("connexion",d);
  if(r.code){$("#deux",f).hidden=false;$("#code",f).focus();return;}
  MOI=await get("moi");
  if(MOI.doit_changer)return premiere();
  coque();
};
function formMdp(){return`<form data-a="changerMdp"><div class="f"><label for="an">Mot de passe actuel</label><input id="an" name="ancien" type="password" autocomplete="current-password" required></div><div class="f"><label for="n1">Nouveau mot de passe <span class="aide">12 caractères minimum</span></label><input id="n1" name="nouveau" type="password" minlength="12" autocomplete="new-password" required></div><div class="f"><label for="n2">Répétez le nouveau mot de passe</label><input id="n2" name="n2" type="password" minlength="12" autocomplete="new-password" required></div><div class="actions"><button>Changer le mot de passe</button></div></form>`;}
function premiere(){$("#app").innerHTML=`<div class="accueil"><div class="card"><div class="entete"><img src="logo.svg" alt=""><div><b>Bienvenue ${esc(MOI.nom)}</b><small>première connexion</small></div></div><p>Choisissez un mot de passe personnel, connu de vous seul.</p>${formMdp()}</div></div>`;}
A.changerMdp=async d=>{if(d.nouveau!==d.n2)throw new Error("Les deux mots de passe sont différents.");await post("moi",{action:"mdp",ancien:d.ancien,nouveau:d.nouveau});dire("Mot de passe changé.");const neuf=MOI.doit_changer;MOI=await get("moi");if(neuf)coque();else rendre();};
A.sortir=async()=>{await post("deconnexion").catch(()=>{});MOI=null;location.hash="#/";connexion();};

/* ------------------------------------------------------------------ cadre et menu */
function menu(){
  const o=(k,t)=>MOI.objets[k]?[["o/"+k,t||MOI.objets[k].libs]]:[];
  if(!MOI.staff)return[["Assistance",[["","Accueil"],["catalogue","Faire une demande"],["ticket","Mes tickets","ouverts"],...(MOI.compteurs.valider?[["ticket?vue=valider","Accords à donner","valider"]]:[]),["faq","Questions fréquentes"],["reservations","Réserver du matériel"]]],["Mon compte",[["profil","Mon profil"]]]];
  return[
    ["Pilotage",[["","Tableau de bord"],["planning","Planning"],["stats","Statistiques"]]],
    ["Assistance",[["ticket","Tickets","ouverts"],["kanban","Tableau kanban"],["probleme","Problèmes","probleme"],["changement","Changements","changement"],["ticket?vue=valider","Accords à donner","valider"],["catalogue","Catalogue de services"],...o("recurrent")]],
    ["Parc",[...Object.keys(MOI.objets).filter(k=>MOI.objets[k].groupe==="Parc").flatMap(k=>o(k)),["agents","Agents d'inventaire"]]],
    ["Gestion",["licence","contrat","fournisseur","contact","budget","certificat"].flatMap(k=>o(k))],
    ["Outils",[...o("projet"),["faq","Base de connaissances"],["reservations","Réservations"],...o("annonce")]],
    ["Administration",[...["utilisateur","groupe","lieu"].flatMap(k=>o(k)),...(MOI.chef?[["journal","Journal d'audit"]]:[])]],
    ["Configuration",[...["categorie","sla","regle","gabarit","catalogue","statut_actif","type_actif","fabricant"].filter(k=>MOI.chef||["gabarit","statut_actif","type_actif","fabricant"].includes(k)).flatMap(k=>o(k)),...(MOI.admin?[["reglages","Réglages"],["systeme","Système et sauvegardes"],["api","Jetons d'API"]]:[])]],
    ["Mon compte",[["profil","Mon profil"]]]].filter(g=>g[1].length);
}
function coque(){
  $("#app").innerHTML=`<div class="app"><aside id="cote"></aside><div><header><button id="menu" class="sec" data-a="menu" aria-label="Menu">☰</button><form data-a="chercher" role="search"><input type="search" name="q" aria-label="Recherche globale" placeholder="${MOI.staff?"Rechercher un ticket, un poste, un utilisateur…":"Rechercher dans mes tickets et l'aide…"}"></form><span class="esp"></span>
  <a class="btn long" href="#/${MOI.staff&&MOI.agit?"ticket/nouveau":"catalogue"}">+ ${MOI.staff&&MOI.agit?"Nouveau ticket":"Nouvelle demande"}</a>${bouton("notifs","Alertes",{},"sec")}<span class="qui muted">${esc(MOI.nom)}<br><small>${esc(MOI.profil_lib)}</small></span>${bouton("sortir","Quitter",{},"sec")}</header><main id="page"></main></div></div>`;
  dessinerMenu();rendre();
}
function dessinerMenu(){
  const c=$("#cote");if(!c)return;
  const ici=ROUTE||location.hash.slice(2),plies=MOI.prefs.plies||(MOI.staff?["Configuration","Administration","Gestion"]:[]),haut=c.scrollTop;
  const actif=u=>u===ici||(u&&!u.includes("?")&&!ici.includes("vue=valider")&&(ici.startsWith(u+"/")||ici.startsWith(u+"?")));
  c.innerHTML=`<a class="marque" href="#/"><img src="logo.svg" alt=""><span><b>MCIE ITSM</b><small>version ${esc(MOI.version)}</small></span></a><div class="org" title="${esc(MOI.organisation)}">${esc(MOI.organisation)}</div>`+menu().map(([g,l])=>`<details data-g="${g}" ${plies.includes(g)&&!l.some(x=>actif(x[0]))?"":"open"}><summary>${g}</summary>${l.map(([u,t,n])=>`<a class="l ${actif(u)?"on":""}" href="#/${u}">${esc(t)}${n&&MOI.compteurs[n]?`<span class="nb ${n==="valider"?"rouge":""}">${MOI.compteurs[n]}</span>`:""}</a>`).join("")}</details>`).join("")+`<div class="pied">Debian 13 · Martins &amp; Cie</div>`;
  c.scrollTop=haut;
  $$("summary",c).forEach(s=>s.addEventListener("click",()=>setTimeout(()=>{MOI.prefs.plies=$$("details:not([open])",c).map(d=>d.dataset.g);post("moi",{action:"prefs",prefs:MOI.prefs}).catch(()=>{});})));
  const n=$('[data-a="notifs"]');if(n){n.innerHTML="Alertes"+(MOI.compteurs.notifs?` <span class="nb rouge">${MOI.compteurs.notifs}</span>`:"");}
}
async function compter(){if(!MOI)return;try{MOI.compteurs=await get("compteurs");dessinerMenu();}catch(e){}}
setInterval(()=>{if(MOI&&!document.hidden&&!MOI.doit_changer)compter();},60000);
A.menu=()=>$("#cote").classList.toggle("ouvert");
A.chercher=d=>{if(d.q.trim())aller("recherche?q="+encodeURIComponent(d.q.trim()));};
A.notifs=async()=>{
  if($(".notifs"))return $(".notifs").remove();
  const l=await get("notifs"),d=document.createElement("div");d.className="notifs";
  d.innerHTML=(l.length?l.map(n=>`<a class="${n.lu?"":"neuf"}" href="#/${n.genre||"ticket"}/${n.itil_id}">${esc(n.texte)}<small>${jma(n.date)}</small></a>`).join("")+bouton("notifsLues","Tout marquer comme lu",{},"sec mini"):vide("Aucune alerte."));
  $("header").append(d);
};
A.notifsLues=async()=>{await post("notifs");$(".notifs")?.remove();compter();};
document.addEventListener("click",e=>{if(!e.target.closest(".notifs,[data-a=notifs]"))$(".notifs")?.remove();if(e.target.closest("aside a"))$("#cote").classList.remove("ouvert");});
const aller=u=>{if(location.hash==="#/"+u)rendre();else location.hash="#/"+u;};

/* ------------------------------------------------------------------ routage */
const P={};
async function rendre(){
  if(!MOI||!$("#page"))return;
  const t=++TOUR;ROUTE=location.hash.replace(/^#\/?/,"");
  const [ch,q]=ROUTE.split("?"),s=ch.split("/").map(decodeURIComponent),par=Object.fromEntries(new URLSearchParams(q||""));
  dessinerMenu();
  const f=MOI.itil[s[0]]?(s[1]==="nouveau"?P.itilNeuf:s[1]?P.itil:P.itilListe):s[0]==="o"?(s[2]==="nouveau"||s[2]?P.objet:P.objetListe):P[s[0]||"accueil"];
  let h;
  try{h=f?await f(s,par):vide("Cette page n'existe pas.");}catch(e){if(!MOI)return;h=`<div class="annonce ko">${esc(e.message)}</div><p><a href="#/">Retour à l'accueil</a></p>`;}
  if(t!==TOUR||!$("#page"))return;
  const page=$("#page"),memePage=page.dataset.r===ROUTE,y=scrollY;
  page.innerHTML=h;page.dataset.r=ROUTE;if(!memePage)scrollTo(0,0);else scrollTo(0,y);
  document.title=($("h1",page)?.firstChild?.textContent.trim()||"Accueil")+" · MCIE ITSM";
  P.apres?.();P.apres=null;
}
addEventListener("hashchange",()=>{$(".modale")?.remove();rendre();});

/* ------------------------------------------------------------------ accueil */
const annonces=l=>l.map(a=>`<div class="annonce ${a.niveau}"><b>${esc(a.nom)}</b>${riche(a.contenu)}</div>`).join("");
const tuile=(t,n,u,c="")=>`<${u?`a href="#/${u}"`:"div"} class="tuile ${c}"><small>${esc(t)}</small><b>${n}</b></${u?"a":"div"}>`;
const petitTickets=(l,rien)=>l.length?`<div class="defile"><table><tbody>${l.map(t=>`<tr><td><a class="t" href="#/${t.genre||"ticket"}/${t.id}">#${t.id} ${esc(t.titre)}</a><div class="aide">${esc((t.demandeurs||[]).join(", "))||jma(t.ouvert)}${t.categorie_id_lib?" · "+esc(t.categorie_id_lib):""}</div></td><td>${prio(t.priorite)}</td><td>${statut(t.genre||"ticket",t.statut)}${t.retard?' <span class="badge ko">En retard</span>':""}</td></tr>`).join("")}</tbody></table></div>`:vide(rien);
P.accueil=async()=>{
  const d=await get("tableau"),c=d.compteurs;MOI.compteurs=c;dessinerMenu();
  if(!MOI.staff)return`<h1>Bonjour ${esc(MOI.nom)}</h1>${annonces(d.annonces)}<p>${esc(MOI.accueil)}</p>
  ${d.a_noter.length?`<div class="card"><h2>Votre avis nous intéresse</h2>${d.a_noter.map(t=>`<p><a href="#/ticket/${t.id}">#${t.id} ${esc(t.titre)}</a></p>`).join("")}</div>`:""}
  <div class="barre"><a class="btn" href="#/catalogue">Faire une demande</a><a class="btn sec" href="#/faq">Chercher une solution</a></div>
  <div class="card"><h2>Mes derniers tickets</h2>${petitTickets(d.tickets,"Vous n'avez pas encore de ticket.")}</div>
  <div class="grille"><div class="card"><h2>Questions fréquentes</h2>${d.faq.map(a=>`<p><a href="#/faq/${a.id}">${esc(a.nom)}</a></p>`).join("")||vide("Aucun article.")}</div><div class="card"><h2>Mon matériel</h2>${d.materiel.map(a=>`<p><b>${esc(a.nom)}</b> <span class="muted">${esc([a.modele,a.serie].filter(Boolean).join(" · "))}</span></p>`).join("")||vide("Aucun matériel à votre nom.")}</div></div>`;
  const parc=Object.entries(d.parc).filter(([k])=>MOI.objets[k]),m=Math.max(1,...parc.map(x=>x[1]));
  P.apres=()=>graph($("#g1"),d.jours);
  return`<h1>Tableau de bord</h1>${annonces(d.annonces)}
  <div class="tuiles">${tuile("Tickets ouverts",c.ouverts,"ticket?vue=ouverts")}${tuile("Qui me sont attribués",c.miens,"ticket?vue=miens")}${tuile("Sans attribution",c.non_attribues,"ticket?vue=non_attribues",c.non_attribues?"warn":"")}${tuile("En retard",c.retard,"ticket?vue=retard",c.retard?"ko":"ok")}${tuile("Problèmes",c.probleme,"probleme?vue=ouverts")}${tuile("Changements",c.changement,"changement?vue=ouverts")}${c.valider?tuile("Accords à donner",c.valider,"ticket?vue=valider","ko"):""}</div>
  <div class="grille"><div class="card"><h2>Priorités du moment</h2>${petitTickets(d.urgents,"Aucun ticket ouvert.")}</div><div class="card"><h2>Mes tickets</h2>${petitTickets(d.miens,"Aucun ticket ne vous est attribué.")}</div></div>
  <div class="grille"><div class="card"><h2>Tickets des 14 derniers jours</h2><div id="g1"></div></div>
  <div class="card"><h2>Parc</h2><div class="barres">${parc.map(([k,n])=>`<a href="#/o/${k}">${esc(MOI.objets[k].libs)}</a><div class="p"><i style="width:${100*n/m}%"></i></div><span class="v">${n}</span>`).join("")}</div><p class="aide">${d.agents.total?`${d.agents.total} agent(s) d'inventaire${d.agents.muets?`, dont ${d.agents.muets} sans nouvelles depuis 30 jours`:""}`:`Aucun agent d'inventaire. <a href="#/agents">Automatiser l'inventaire</a>`}</p></div></div>
  <div class="grille"><div class="card"><h2>Échéances à venir</h2>${d.echeances.length?`<table><tbody>${d.echeances.map(e=>`<tr><td>${lienO(e.objet,e.id,e.nom)}<div class="aide">${esc(e.lib)}</div></td><td><span class="badge ${e.depasse?"ko":"warn"}">${jma(e.date)}</span></td></tr>`).join("")}</tbody></table>`:vide("Rien à renouveler prochainement.")}</div>
  <div class="card"><h2>À surveiller</h2>${[...d.stock.map(s=>`<li><span>${lienO("consommable",s.id,s.nom)}</span><span class="badge warn">stock : ${s.stock||0}</span></li>`),...d.licences.map(s=>`<li><span>${lienO("licence",s.id,s.nom)}</span><span class="badge ko">${s.utilisees} postes pour ${s.nombre}</span></li>`),...d.interdits.map(s=>`<li><span>${lienO("logiciel",s.id,s.nom)}</span><span class="badge ko">interdit, ${s.n} poste(s)</span></li>`)].join("").replace(/^(.+)$/s,'<ul class="puces">$1</ul>')||vide("Stocks et licences sont en ordre.")}</div></div>`;
};
/* histogramme ouverts / résolus */
function graph(z,l){
  if(!z)return;
  if(!l.some(x=>x.ouverts||x.resolus)){z.innerHTML=vide("Aucun ticket sur la période.");return;}
  const W=640,H=210,g=30,b=24,max=Math.max(2,...l.flatMap(x=>[x.ouverts,x.resolus])),pas=Math.ceil(max/4),haut=pas*4,Y=v=>8+(H-b-8)*(1-v/haut),dx=(W-g)/l.length,bw=Math.min(18,Math.max(2,(dx-6)/2)),et=k=>k.length>7?k.slice(8)+"/"+k.slice(5,7):k.slice(5)+"/"+k.slice(0,4),saut=Math.ceil(l.length/12);
  const bar=(x,v,c)=>{if(!v)return"";const y=Y(v),h=H-b-y,r=Math.min(3,bw/2,h);return`<path fill="${c}" d="M${x} ${y+h}v${-(h-r)}q0 ${-r} ${r} ${-r}h${bw-2*r}q${r} 0 ${r} ${r}v${h-r}z"/>`;};
  z.innerHTML=`<div class="legende"><span><i style="background:var(--s1)"></i>Ouverts</span><span><i style="background:var(--s2)"></i>Résolus</span></div><svg class="graph" viewBox="0 0 ${W} ${H}" role="img" aria-label="Tickets ouverts et résolus">${[0,1,2,3,4].map(i=>`<line x1="${g}" x2="${W}" y1="${Y(i*pas)}" y2="${Y(i*pas)}" stroke="#17294a"/><text x="${g-6}" y="${Y(i*pas)+4}" text-anchor="end">${i*pas}</text>`).join("")}${l.map((x,i)=>{const c=g+i*dx+dx/2;return`<g>${bar(c-bw-1,x.ouverts,"var(--s1)")}${bar(c+1,x.resolus,"var(--s2)")}${i%saut?"":`<text x="${c}" y="${H-7}" text-anchor="middle">${et(x.k)}</text>`}<rect data-bulle="${et(x.k)}\nOuverts : ${x.ouverts}\nRésolus : ${x.resolus}" x="${g+i*dx}" y="0" width="${dx}" height="${H-b}" fill="transparent"/></g>`;}).join("")}</svg>`;
}
document.addEventListener("mousemove",e=>{const r=e.target.closest?.("[data-bulle]");let b=$(".bulle");if(!r)return b?.remove();if(!b){b=document.createElement("div");b.className="bulle";document.body.append(b);}b.textContent=r.dataset.bulle;b.style.left=Math.min(e.clientX+14,innerWidth-150)+"px";b.style.top=e.clientY+14+"px";});

/* ------------------------------------------------------------------ listes */
const pages=(r)=>{const n=Math.ceil(r.total/r.taille);return`<div class="barre" style="padding:10px 14px;margin:0"><span class="muted">${r.total} résultat${r.total>1?"s":""}</span><span class="esp"></span>${n>1?`${r.page>1?bouton("page","Précédent",{p:r.page-1},"sec mini"):""}<span class="muted">page ${r.page} sur ${n}</span>${r.page<n?bouton("page","Suivant",{p:r.page+1},"sec mini"):""}`:""}</div>`;};
function changerQ(o){const [c,q]=ROUTE.split("?"),p=Object.fromEntries(new URLSearchParams(q||""));Object.assign(p,o);aller(c+(qs(p)?"?"+qs(p):""));}
A.page=d=>changerQ({page:d.p});
A.filtre=(d,s)=>changerQ({[s.name]:s.value,page:""});
A.filtrer=d=>changerQ(Object.assign(d,{page:""}));
A.tri=d=>{const p=new URLSearchParams(ROUTE.split("?")[1]||"");changerQ({tri:d.c,sens:p.get("tri")===d.c&&p.get("sens")!=="desc"?"desc":"asc",page:""});};
const th=(c,t,q,n="")=>`<th class="${n}" ${q.tri===c?`aria-sort="${q.sens==="desc"?"descending":"ascending"}"`:""}><button data-a="tri" data-c="${c}">${esc(t)}${q.tri===c?(q.sens==="desc"?" ▾":" ▴"):""}</button></th>`;
P.itilListe=async([g],q)=>{
  const I=MOI.itil[g];
  if(!("vue" in q)&&!Object.keys(q).some(k=>k.startsWith("f_")||k==="q"||k==="corbeille")&&MOI.staff)q.vue="ouverts";
  const r=await get(`itil/${g}?${qs(q)}`);
  const vues=MOI.staff?[["ouverts","Ouverts"],["miens","Attribués à moi"],...(g==="ticket"?[["non_attribues","Sans attribution"],["retard","En retard"]]:[]),["demandes","Mes demandes"],["valider","Accords à donner"],["termines","Terminés"],["tous","Tous"]]:[["","Tous"],["ouverts","En cours"],["termines","Terminés"],["valider","Accords à donner"]];
  const m=ROUTE.split("?")[0];
  return`<h1>${MOI.staff?esc(I.libs):"Mes tickets"}</h1><div class="onglets">${vues.map(([k,t])=>`<a class="${(q.vue||"")===k&&!q.corbeille?"on":""}" href="#/${m}?vue=${k}">${t}</a>`).join("")}${MOI.staff?`<a class="${q.corbeille?"on":""}" href="#/${m}?corbeille=1&vue=tous">Corbeille</a>`:""}</div>
  <div class="barre"><form data-a="filtrer"><input type="search" name="q" value="${esc(q.q)}" placeholder="Texte ou numéro" aria-label="Filtrer"></form>
  <select data-a="filtre" name="f_statut" aria-label="Statut">${optsel(I.statuts,q.f_statut,"Tous les statuts")}</select>${g==="ticket"?`<select data-a="filtre" name="f_type" aria-label="Type">${optsel([["incident","Incidents"],["demande","Demandes"]],q.f_type,"Incidents et demandes")}</select>`:""}
  <select data-a="filtre" name="f_priorite" aria-label="Priorité">${optsel(Object.entries(MOI.priorites).reverse(),q.f_priorite,"Toutes les priorités")}</select><span class="esp"></span>${MOI.staff?`<a class="btn sec" href="/api/itil/${g}/csv?${qs(Object.assign({},q,{page:""}))}">Exporter (CSV)</a>`:""}<a class="btn" href="#/${g==="ticket"&&!MOI.agit?"catalogue":g+"/nouveau"}">Créer</a></div>
  <div class="card plat"><div class="defile"><table><thead><tr>${th("id","N°",q)}${th("titre","Titre",q)}${th("statut","Statut",q)}${th("priorite","Priorité",q)}<th>Demandeur</th><th>Attribué à</th>${th("categorie_id","Catégorie",q)}${g==="ticket"?th("ttr","Échéance",q):""}${th("modifie","Modifié",q)}</tr></thead><tbody>${r.lignes.map(t=>`<tr><td>${t.id}</td><td><a class="t" href="#/${g}/${t.id}">${esc(t.titre)}</a></td><td>${statut(g,t.statut)}</td><td>${prio(t.priorite)}</td><td>${esc(t.demandeurs.join(", "))}</td><td>${esc(t.attribues.join(", "))||'<span class="muted">personne</span>'}</td><td>${esc(t.categorie_id_lib)}</td>${g==="ticket"?`<td>${t.retard?`<span class="badge ko">${jma(!t.pris&&t.tto?t.tto:t.ttr)}</span>`:["resolu","clos"].includes(t.statut)?"":jma(t.ttr)}</td>`:""}<td>${jma(t.modifie)}</td></tr>`).join("")||`<tr><td colspan="9">${vide("Aucun résultat.")}</td></tr>`}</tbody></table></div>${pages(r)}</div>`;
};
const valeur=(c,l)=>{const v=l[c.nom];if(v==null||v==="")return"";if(c.type==="ref")return esc(l[c.nom+"_lib"]);if(c.type==="bool")return v?'<span class="badge ok">Oui</span>':'<span class="muted">Non</span>';if(c.type==="select")return esc(lib(c.options,v));if(c.type==="date"){const p=/expiration|fin/.test(c.nom)&&v<isoJour(new Date());return p?`<span class="badge ko">${jma(v)}</span>`:jma(v);}if(c.type==="datetime")return jma(v);if(c.type==="money")return euros(v);return esc(v);};
P.objetListe=async([,k],q)=>{
  const o=MOI.objets[k];if(!o)return vide("Cette page n'est pas accessible avec votre profil.");
  const r=await get(`o/${k}?${qs(q)}`),cols=o.champs.filter(c=>c.liste),sel=o.champs.filter(c=>c.type==="select"&&c.liste).slice(0,2);
  if(k==="licence")cols.push({nom:"utilisees",lib:"Installés",type:"int",sans:1});if(k==="logiciel")cols.push({nom:"installations",lib:"Installations",type:"int",sans:1});
  const refs=o.champs.filter(c=>c.type==="ref"&&q["f_"+c.nom]);
  return`<h1>${esc(o.libs)}</h1><div class="barre"><form data-a="filtrer"><input type="search" name="q" value="${esc(q.q)}" placeholder="Rechercher" aria-label="Rechercher"></form>${sel.map(c=>`<select data-a="filtre" name="f_${c.nom}" aria-label="${esc(c.lib)}">${optsel(c.options,q["f_"+c.nom],c.lib+" : tous")}</select>`).join("")}
  ${refs.map(c=>bouton("sansFiltre",`${c.lib} filtré ✕`,{c:"f_"+c.nom},"sec mini")).join("")}${o.corbeille?`<a class="btn sec" href="#/o/${k}${q.corbeille?"":"?corbeille=1"}">${q.corbeille?"Quitter la corbeille":"Corbeille"}</a>`:""}<span class="esp"></span><a class="btn sec" href="/api/o/${k}/csv?${qs(Object.assign({},q,{page:""}))}">Exporter (CSV)</a>${o.ecrire?`<a class="btn sec" href="#/import/${k}">Importer</a><a class="btn" href="#/o/${k}/nouveau">Ajouter</a>`:""}</div>
  <div class="card plat"><div class="defile"><table><thead><tr>${cols.map(c=>c.sans?`<th class="n">${esc(c.lib)}</th>`:th(c.nom,c.lib,q,["int","money"].includes(c.type)?"n":"")).join("")}</tr></thead><tbody>${r.lignes.map(l=>`<tr>${cols.map((c,i)=>`<td class="${["int","money"].includes(c.type)?"n":""}">${i?(k==="licence"&&c.nom==="utilisees"&&l.nombre&&l.utilisees>l.nombre?`<span class="badge ko">${l.utilisees}</span>`:k==="consommable"&&c.nom==="stock"&&l.seuil&&(l.stock||0)<=l.seuil?`<span class="badge ko">${l.stock||0}</span>`:valeur(c,l)):`<a class="t" href="#/o/${k}/${l.id}">${valeur(c,l)||"(sans nom)"}</a>`}</td>`).join("")}</tr>`).join("")||`<tr><td colspan="${cols.length}">${vide("Aucun élément.")}</td></tr>`}</tbody></table></div>${pages(r)}</div>`;
};
A.sansFiltre=d=>changerQ({[d.c]:"",page:""});

/* ------------------------------------------------------------------ fiche d'un objet */
const GENRES=["ordinateur","moniteur","reseau","peripherique","imprimante","telephone","baie"];
const tab=(t,l,f)=>`<div class="card"><h2>${esc(t)} <span class="muted">(${l.length})</span></h2>${l.length?`<div class="defile"><table><tbody>${l.map(f).join("")}</tbody></table></div>`:vide("Aucun.")}</div>`;
P.objet=async([,k,i],q)=>{
  const o=MOI.objets[k];if(!o)return vide("Cette page n'est pas accessible avec votre profil.");
  const neuf=i==="nouveau",d=neuf?Object.fromEntries(o.champs.filter(c=>"defaut" in c).map(c=>[c.nom,c.defaut])):await get(`o/${k}/${i}`);
  if(neuf)Object.assign(d,q);
  if(!neuf&&k==="actif"){location.replace(`#/o/${d.genre}/${i}`);return"";}
  const p=d._plus||{},off=!o.ecrire,sec={};
  for(const c of o.champs){if(neuf&&c.lecture)continue;if(d.source==="annuaire"&&["mdp","doit_changer"].includes(c.nom))continue;(sec[c.section||"Identification"]??=[]).push(c);}
  let h=`<h1>${neuf?"Ajouter : "+esc(o.lib.toLowerCase()):esc(d._titre||d.nom||"(sans nom)")} ${neuf?"":`<small>${esc(o.lib)}</small>`}</h1>${d.supprime?'<div class="annonce warn">Cet élément est dans la corbeille.</div>':""}
  <form data-a="enregistrer" data-k="${k}" data-i="${neuf?"":i}">${Object.entries(sec).map(([s,l])=>`<div class="card"><h2>${esc(s)}</h2><div class="champs">${l.map(c=>champ(c,d[c.nom],d,off)).join("")}</div></div>`).join("")}
  <div class="actions" style="margin:0 0 18px">${off?"":`<button>Enregistrer</button>`}<a class="btn sec" href="#/${k==="reservation"?"reservations":k==="kb_article"&&!neuf?"faq/"+i:"o/"+k}">Retour</a>${!neuf&&!off?(d.supprime?bouton("restaurerO","Sortir de la corbeille",{k,i},"sec"):"")+bouton("supprimerO",o.corbeille&&!d.supprime?"Mettre à la corbeille":"Supprimer",{k,i,confirmer:o.corbeille&&!d.supprime?"Mettre à la corbeille ?":"Supprimer définitivement ?"},"danger"):""}${!neuf&&GENRES.includes(k)&&MOI.agit?`<a class="btn sec" href="#/ticket/nouveau?actif=${i}&nom=${encodeURIComponent(d.nom||"")}">Ouvrir un ticket</a>`:""}</div></form>`;
  if(neuf)return h;
  const el=(x)=>`<tr><td>${lienO(x.genre,x.id,x.nom)}</td><td class="muted">${esc(x.version||x.serie)}</td></tr>`;
  if(GENRES.includes(k)){
    const N={connecte:["Connecté à","Connecté à"],depend:["Dépend de","Utilisé par"],heberge:["Hébergé par","Héberge"]};
    h+=`<div class="grille"><div class="card"><h2>Relations et impact</h2><ul class="puces">${p.relations.map(r=>`<li><span><span class="muted">${N[r.type][r.sens==="vers"?0:1]}</span> ${lienO(r.genre,r.id,r.nom)}</span>${off?"":bouton("relation","✕",{k,i,retirer:r.rid},"x")}</li>`).join("")}</ul>${off?"":`<form data-a="relationNeuve" data-k="${k}" data-i="${i}" class="barre"><select name="type" aria-label="Type de relation"><option value="connecte">Connecté à</option><option value="depend">Dépend de</option><option value="heberge">Hébergé par</option></select><div style="flex:1;min-width:150px">${combo("vers","actif","","",{ph:"Matériel…",id:"rel",aria:"Matériel"})}</div><button class="sec">Lier</button></form>`}${p.impact.length?`<p><b>En cas de panne, ${p.impact.length} élément(s) touché(s) :</b></p><ul class="puces">${p.impact.map(x=>`<li style="margin-left:${Math.min(x.niveau-1,5)*18}px">${lienO(x.genre,x.id,x.nom)}</li>`).join("")}</ul>`:""}</div>
    ${tab("Tickets liés",p.tickets,t=>`<tr><td><a href="#/${t.genre}/${t.id}">#${t.id} ${esc(t.titre)}</a></td><td>${statut(t.genre,t.statut)}</td></tr>`)}</div>`;
    const v=p.inventaire;
    if(p.agent||v)h+=`<div class="card"><h2>Inventaire automatique</h2>${p.agent?`<p>${esc(p.agent.version||"Agent")} · dernier contact ${jma(p.agent.contact)} depuis ${esc(p.agent.ip)}</p>`:""}${v?`<div class="grille" style="margin:0">${[["Système",Object.entries(v.systeme||{}).filter(x=>x[1]).map(x=>[({noyau:"Noyau",architecture:"Architecture",installe:"Installé le",demarre:"Démarré le",utilisateur:"Dernier utilisateur"})[x[0]]||x[0],x[1]])],["Processeurs",(v.processeurs||[]).map(x=>[x.nom,x.coeurs?x.coeurs+" cœurs":""])],["Mémoire",(v.memoires||[]).map(x=>[(x.emplacement||x.type||"Barrette"),x.mo+" Mo "+(x.type||"")])],["Disques",(v.disques||[]).map(x=>[x.nom,x.go+" Go "+x.type])],["Volumes",(v.volumes||[]).map(x=>[x.nom,`${x.libre} Go libres sur ${x.go}`])],["Réseau",(v.reseau||[]).map(x=>[x.nom,[x.ip,x.mac].filter(Boolean).join(" · ")])],["Antivirus",(v.antivirus||[]).map(x=>[x.nom,(x.actif?"actif":"inactif")+(x.a_jour?", à jour":"")])]].filter(x=>x[1].length).map(([t,l])=>`<div><h3>${t}</h3><table><tbody>${l.map(x=>`<tr><td>${esc(x[0])}</td><td class="muted">${esc(x[1])}</td></tr>`).join("")}</tbody></table></div>`).join("")}</div>`:""}</div>`;
    if(k==="ordinateur")h+=`<div class="card"><h2>Logiciels installés <span class="muted">(${p.logiciels.length})</span></h2><div class="defile" style="max-height:340px;overflow:auto"><table><tbody>${p.logiciels.map(l=>`<tr><td>${lienO("logiciel",l.logiciel_id,l.nom)} ${l.interdit?'<span class="badge ko">interdit</span>':""}</td><td>${esc(l.version)}</td><td>${l.auto?'<span class="muted">agent</span>':off?"":bouton("logicielSuppr","✕",{k,i,retirer:l.id},"x")}</td></tr>`).join("")}</tbody></table></div>${off?"":`<form data-a="logicielNeuf" data-k="${k}" data-i="${i}" class="barre" style="margin-top:10px"><div style="flex:1;min-width:180px">${combo("vers","logiciel","","",{ph:"Logiciel…",id:"logi",aria:"Logiciel"})}</div><input name="version" placeholder="Version" aria-label="Version" style="width:130px"><button class="sec">Ajouter</button></form>`}</div>`;
    if(p.reservations.length)h+=tab("Réservations à venir",p.reservations,r=>`<tr><td>${jma(r.debut)} → ${jma(r.fin)}</td><td>${esc(r.qui)}</td></tr>`);
  }
  if(p.postes)h+=tab(k==="contrat"?"Matériels couverts":"Installé sur",p.postes,el);
  if(p.licences)h+=tab("Licences",p.licences,l=>`<tr><td>${lienO("licence",l.id,l.nom)}</td><td>${l.nombre??""}</td><td>${jma(l.expiration)}</td></tr>`);
  if(p.contacts)h+=tab("Contacts",p.contacts,l=>`<tr><td>${lienO("contact",l.id,[l.prenom,l.nom].filter(Boolean).join(" "))}</td><td>${esc(l.fonction)}</td><td>${esc(l.telephone)}</td><td>${esc(l.mail)}</td></tr>`);
  if(p.contrats)h+=tab("Contrats",p.contrats,l=>`<tr><td>${lienO("contrat",l.id,l.nom)}</td><td>${esc(l.type)}</td><td>${jma(l.fin)}</td></tr>`);
  if(p.depenses){const t=Object.values(p.depenses).reduce((a,b)=>a+b,0);h+=`<div class="card"><h2>Dépenses rattachées</h2><table><tbody>${Object.entries(p.depenses).map(([a,b])=>`<tr><td>${a}</td><td class="n">${euros(b)}</td></tr>`).join("")}<tr><td><b>Total</b></td><td class="n"><b>${euros(t)}</b></td></tr>${d.montant?`<tr><td>Reste</td><td class="n"><span class="badge ${d.montant-t<0?"ko":"ok"}">${euros(d.montant-t)}</span></td></tr>`:""}</tbody></table></div>`;}
  if(k==="projet"){const f=p.taches.filter(t=>t.etat==="fait").length,n=p.taches.length;h+=`<div class="card"><h2>Tâches <span class="muted">${n?`${f} terminée(s) sur ${n}`:""}</span></h2>${n?`<div class="barres" style="grid-template-columns:1fr auto;margin-bottom:12px"><div class="p"><i style="width:${100*f/n}%"></i></div><span>${Math.round(100*f/n)} %</span></div>`:""}<div class="kanban">${[["a_faire","À faire"],["en_cours","En cours"],["fait","Terminées"]].map(([e,t])=>`<div class="col" data-etat="${e}" data-depot="tacheProjet"><h3>${t}</h3>${p.taches.filter(x=>x.etat===e).map(x=>`<div class="carte" draggable="${!off}" data-id="${x.id}"><a href="#/o/projet_tache/${x.id}">${esc(x.nom)}</a><div class="bas"><span>${esc(x.utilisateur_id_lib)}</span><span>${jma(x.fin,false)}</span></div></div>`).join("")}</div>`).join("")}</div>${off?"":`<div class="actions"><a class="btn sec" href="#/o/projet_tache/nouveau?projet_id=${i}&projet_id_lib=${encodeURIComponent(d.nom)}">Ajouter une tâche</a></div>`}</div>`;}
  if(k==="groupe")h+=`<div class="card"><h2>Membres (${p.membres.length})</h2><ul class="puces">${p.membres.map(u=>`<li>${lienO("utilisateur",u.id,[u.prenom,u.nom].filter(Boolean).join(" ")||u.login)}${off?"":bouton("membre","✕",{i,u:u.id},"x")}</li>`).join("")}</ul>${off?"":`<form data-a="membreNeuf" data-i="${i}" class="barre"><div style="flex:1">${combo("utilisateur_id","utilisateur","","",{ph:"Utilisateur…",aria:"Utilisateur"})}</div><button class="sec">Ajouter</button></form>`}</div>`;
  if(k==="utilisateur"){h+=`<div class="grille"><div class="card"><h2>Groupes</h2>${p.groupes.map(g=>`<p>${lienO("groupe",g.id,g.nom)}</p>`).join("")||vide("Aucun.")}${p.totp?`<p><span class="badge ok">Double authentification active</span></p>${off?"":bouton("sans2fa","Retirer la double authentification",{i,confirmer:"Retirer la double authentification de ce compte ?"},"sec mini")}`:""}</div>${tab("Matériel",p.materiel,el)}</div>${tab("Tickets",p.tickets,t=>`<tr><td><a href="#/${t.genre}/${t.id}">#${t.id} ${esc(t.titre)}</a></td><td>${statut(t.genre,t.statut)}</td><td>${jma(t.ouvert)}</td></tr>`)}`;}
  if(k==="consommable"&&!off)h+=`<div class="card"><h2>Mouvement de stock</h2><form data-a="stock" data-i="${i}" class="barre"><input type="number" name="n" min="1" value="1" aria-label="Quantité" style="width:90px"><input name="motif" placeholder="Motif ou destinataire" aria-label="Motif" style="flex:1;width:auto;min-width:160px"><button name="s" value="1" class="sec">Entrée</button><button name="s" value="-1" class="sec">Sortie</button></form></div>`;
  if(p.documents)h+=`<div class="card"><h2>Documents</h2>${docs(p.documents,!off)}${off?"":depot(k,i)}</div>`;
  if(p.historique)h+=historique(p.historique);
  return h;
};
const historique=l=>`<details class="card"><summary><b>Historique</b> <span class="muted">(${l.length})</span></summary><div class="defile"><table><tbody>${l.map(x=>`<tr><td style="white-space:nowrap">${jma(x.date)}</td><td>${esc(x.auteur)}</td><td>${esc(x.action)}</td><td style="white-space:pre-line">${esc(x.detail)}</td></tr>`).join("")}</tbody></table></div></details>`;
const docs=(l,suppr)=>l.length?`<ul class="puces">${l.map(d=>`<li><span><a href="/api/document/${d.id}?voir=1" target="_blank" rel="noopener">${esc(d.nom)}</a> <span class="muted">${taille(d.taille)}${d.auteur?" · "+esc(d.auteur):""}</span>${d.prive?' <span class="badge warn">privé</span>':""}</span>${suppr?bouton("docSuppr","✕",{i:d.id,confirmer:"Supprimer ce document ?"},"x"):""}</li>`).join("")}</ul>`:"";
const depot=(objet,i,prive)=>`<form class="depot" data-a="envoyerDocs" data-objet="${objet}" data-i="${i}"><input type="file" multiple aria-label="Fichiers à joindre">${prive?'<label class="case"><input type="checkbox" name="prive"><span>Privé</span></label>':""}<button class="sec mini">Joindre</button></form>`;
async function envoyerFichiers(f,objet,i,prive){for(const x of f)await api("POST",`document?${qs({objet,id:i,nom:x.name,prive:prive?1:""})}`,x,true);}
A.envoyerDocs=async(d,f)=>{const l=$("input[type=file]",f).files;if(!l.length)throw new Error("Choisissez un fichier.");await envoyerFichiers(l,f.dataset.objet,f.dataset.i,d.prive);dire("Fichier joint.");rendre();};
A.docSuppr=async d=>{await api("DELETE","document/"+d.i);rendre();};
A.enregistrer=async(d,f)=>{verifierCombos(f);const {k,i}=f.dataset;const r=i?await put(`o/${k}/${i}`,d):await post("o/"+k,d);dire("Enregistré.");if(k==="projet_tache"&&!i)aller("o/projet/"+d.projet_id);else if(k==="reservation")aller("reservations");else aller(`o/${k}/${r.id}`);};
A.supprimerO=async d=>{const r=await api("DELETE",`o/${d.k}/${d.i}`);dire(r.message);aller(d.k==="reservation"?"reservations":"o/"+d.k);};
A.restaurerO=async d=>{await post(`o/${d.k}/${d.i}/restaurer`);rendre();};
A.relation=async d=>{await post(`o/${d.k}/${d.i}/relation`,{retirer:d.retirer});rendre();};
A.relationNeuve=async(d,f)=>{verifierCombos(f);await post(`o/${f.dataset.k}/${f.dataset.i}/relation`,d);rendre();};
A.logicielNeuf=async(d,f)=>{verifierCombos(f);if(!d.vers)throw new Error("Choisissez un logiciel.");await post(`o/${f.dataset.k}/${f.dataset.i}/logiciel`,d);rendre();};
A.logicielSuppr=async d=>{await post(`o/${d.k}/${d.i}/logiciel`,{retirer:d.retirer});rendre();};
A.membre=async d=>{await post(`o/groupe/${d.i}/membre`,{utilisateur_id:d.u,retirer:1});rendre();};
A.membreNeuf=async(d,f)=>{if(!d.utilisateur_id)throw new Error("Choisissez un utilisateur.");await post(`o/groupe/${f.dataset.i}/membre`,d);rendre();};
A.sans2fa=async d=>{await post(`o/utilisateur/${d.i}/sans2fa`);rendre();};
A.stock=async(d,f,e)=>{await post(`o/consommable/${f.dataset.i}/stock`,{n:Math.abs(d.n)*(e.submitter?.value==="-1"?-1:1),motif:d.motif});dire("Stock mis à jour.");rendre();};

/* ------------------------------------------------------------------ création d'un ticket */
P.itilNeuf=async([g],q)=>{
  const I=MOI.itil[g];if(!MOI.agit){location.replace("#/catalogue");return"";}
  const u=Object.entries(MOI.priorites).filter(x=>x[0]<6).reverse();
  return`<h1>Créer : ${esc(I.lib.toLowerCase())}</h1><form data-a="creer" data-g="${g}" data-lie="${esc(q.lie_a)}"><div class="card"><div class="champs">
  <div class="large"><label for="ti">Titre <span class="r">*</span></label><input id="ti" name="titre" required maxlength="250" value="${esc(q.titre)}" autofocus></div>
  <div class="large"><label for="co">Description <span class="aide">**gras**, listes « - », \`code\`</span></label><textarea id="co" name="contenu" rows="7"></textarea></div>
  ${g==="ticket"?`<div><label for="ty">Type</label><select id="ty" name="type"><option value="incident">Incident</option><option value="demande">Demande</option></select></div><div><label for="so">Origine</label><select id="so" name="source">${optsel(["telephone","direct","courriel","portail"].map(k=>[k,MOI.sources[k]]),"telephone")}</select></div>`:""}
  <div><label for="ur">Urgence</label><select id="ur" name="urgence">${optsel(u,3)}</select></div><div><label for="im">Impact</label><select id="im" name="impact">${optsel(u,3)}</select></div>
  <div><label for="c_categorie_id">Catégorie</label>${combo("categorie_id","categorie")}</div><div><label for="c_lieu_id">Lieu</label>${combo("lieu_id","lieu")}</div>
  ${g==="ticket"?`<div><label for="c_dem">Demandeur</label>${combo("dem","utilisateur","","",{ph:"Vous-même par défaut"})}</div>`:""}<div><label for="c_tec">Attribuer à</label>${combo("tec","utilisateur","","",{filtre:"staff",ph:"Technicien"})}</div><div><label for="c_grp">ou au groupe</label>${combo("grp","groupe","","",{filtre:"assignable",ph:"Groupe"})}</div>
  <div><label for="c_act">Matériel concerné</label>${combo("act","actif",q.actif,q.nom)}</div>
  ${g==="probleme"?`<div class="large"><label for="ca">Causes connues</label><textarea id="ca" name="causes"></textarea></div>`:""}
  ${g==="changement"?`<div><label for="pd">Début prévu</label><input type="datetime-local" id="pd" name="prevu_debut"></div><div><label for="pf">Fin prévue</label><input type="datetime-local" id="pf" name="prevu_fin"></div>${[["deploiement","Plan de déploiement"],["retour_arriere","Plan de retour arrière"],["controle","Contrôles après l'opération"]].map(([k,t])=>`<div class="large"><label for="${k}">${t}</label><textarea id="${k}" name="${k}"></textarea></div>`).join("")}`:""}
  <div class="large"><label for="fi">Pièces jointes</label><input type="file" id="fi" multiple></div></div>
  <div class="actions"><button>Créer</button><a class="btn sec" href="#/${g}">Annuler</a></div></div></form>`;
};
A.creer=async(d,f)=>{
  verifierCombos(f);const g=f.dataset.g;
  Object.assign(d,{demandeurs:d.dem?[d.dem]:[],attribues:[...(d.tec?[d.tec]:[]),...(d.grp?[{groupe_id:d.grp}]:[])],actifs:d.act?[d.act]:[],lie_a:f.dataset.lie||null});
  const r=await post("itil/"+g,d);
  try{await envoyerFichiers($("#fi",f).files,"itil",r.id);}catch(e){dire("Créé, mais une pièce jointe a été refusée : "+e.message,1);}
  dire(`${MOI.itil[g].lib} n° ${r.id} créé.`);compter();aller(`${g}/${r.id}`);
};

/* ------------------------------------------------------------------ fiche d'un ticket */
let gabarits=null;
P.itil=async([g,i])=>{
  const t=await get(`itil/${g}/${i}`),D=t.droits,I=MOI.itil[g];
  if(D.agir&&!gabarits)gabarits=(await get("o/gabarit?taille=200").catch(()=>({lignes:[]}))).lignes;
  const u=Object.entries(MOI.priorites).reverse(),ed=D.editer,sel=(k,l,v)=>ed?`<select data-a="majT" data-g="${g}" data-i="${i}" name="${k}" aria-label="${k}">${optsel(l,v)}</select>`:esc(lib(l,v));
  const evt=e=>{
    const n={suivi:"",tache:"Tâche",solution:"Solution",validation:"Demande d'accord"}[e.nature],et={a_faire:["warn","à faire"],fait:["ok","terminée"],proposee:["warn","proposée"],acceptee:["ok","acceptée"],refusee:["ko","refusée"],attente:["warn","en attente"],accordee:["ok","accordé"]}[e.etat];
    const mien=["suivi","tache"].includes(e.nature)&&D.editer&&(e.auteur_id===MOI.id||e.cible_id===MOI.id||MOI.chef);
    return`<div class="evt ${e.nature} ${e.equipe||!e.auteur_id?"equipe":""} ${e.prive?"prive":""}"><div class="tete"><b>${esc(e.auteur)}</b><span>${jma(e.date)}</span>${n?`<span class="badge">${n}</span>`:""}${et?`<span class="badge ${et[0]}">${et[1]}</span>`:""}${e.prive?'<span class="badge warn">Privé, équipe seulement</span>':""}<span class="esp"></span>${mien?(e.nature==="tache"?bouton("tacheEtat",e.etat==="fait"?"Rouvrir":"Terminer",{n:e.id,etat:e.etat==="fait"?"a_faire":"fait"},"sec mini"):"")+bouton("evtModifier","Modifier",{n:e.id},"lien")+bouton("evtSuppr","✕",{n:e.id,confirmer:"Supprimer cet élément ?"},"x"):""}</div>
    ${riche(e.contenu)}<script type="text/plain" id="brut${e.id}">${esc(e.contenu)}</script>${e.nature==="tache"?`<p class="aide">${esc(e.cible)}${e.duree?" · "+duree(e.duree):""}${e.debut?` · prévue le ${jma(e.debut)}`:""}</p>`:""}${e.nature==="validation"?`<p class="aide">Demandé à ${esc(e.cible)}</p>`:""}${e.reponse?`<p><b>Réponse :</b> ${esc(e.reponse)}</p>`:""}
    ${e.nature==="validation"&&e.etat==="attente"&&e.pour_moi?`<div class="actions" style="margin-top:8px">${bouton("accord","Donner mon accord",{n:e.id,ok:1})}${bouton("accord","Refuser",{n:e.id},"danger")}</div>`:""}</div>`;};
  const act=(r,titre)=>{const l=t.acteurs.filter(a=>a.role===r);return`<h3>${titre}</h3><ul class="puces">${l.map(a=>`<li><span>${a.groupe_id?'<span class="muted">Groupe</span> ':""}${esc(a.nom)}</span>${ed?bouton("acteurOte","✕",{g,i,role:r,u:a.utilisateur_id||"",gr:a.groupe_id||""},"x"):""}</li>`).join("")||'<li class="muted">Personne</li>'}</ul>${ed?`${combo("a_"+r,"utilisateur","","",{ph:"Ajouter une personne…",filtre:r==="attribue"?"staff":"",aria:"Ajouter : "+titre})}${r==="attribue"?`<div style="height:6px"></div>${combo("g_"+r,"groupe","","",{ph:"Ajouter un groupe…",filtre:"assignable",aria:"Ajouter un groupe"})}${l.some(a=>a.utilisateur_id===MOI.id)?"":`<div class="actions" style="margin-top:8px">${bouton("prendre","Me l'attribuer",{g,i},"sec mini")}</div>`}`:""}`:""}`;};
  P.apres=()=>{for(const c of $$(".lat .combo"))c.addEventListener("choisi",async()=>{const h=$("input[type=hidden]",c);if(!h.value)return;try{
      const m=/^([ag])_(\w+)$/.exec(h.name);
      if(m)await post(`itil/${g}/${i}/acteur`,{role:m[2],[m[1]==="a"?"utilisateur_id":"groupe_id"]:h.value});
      else if(h.name==="actif")await post(`itil/${g}/${i}/actif`,{actif_id:h.value});
      else await put(`itil/${g}/${i}`,{[h.name]:h.value});rendre();compter();}catch(e){dire(e.message,1);}});};
  const long=[["causes","Causes"],["symptomes","Symptômes"],["impacts","Conséquences"],["deploiement","Plan de déploiement"],["retour_arriere","Plan de retour arrière"],["controle","Contrôles"]].filter(([k])=>g==="probleme"?["causes","symptomes","impacts"].includes(k):g==="changement"&&["deploiement","retour_arriere","controle"].includes(k));
  const fini=["clos","refuse"].includes(t.statut);
  return`<h1>#${t.id} ${esc(t.titre)} <small>${esc(I.lib)}</small></h1>${t.supprime?`<div class="annonce warn">Dans la corbeille.</div>`:""}
  <div class="fiche"><div><div class="fil"><div class="evt"><div class="tete"><b>${esc(t.acteurs.find(a=>a.role==="demandeur")?.nom||t.cree_par_lib)}</b><span>${jma(t.ouvert)}</span><span class="badge">${esc(MOI.sources[t.source]||t.source)}</span><span class="esp"></span>${ed?bouton("modifierT","Modifier",{g,i},"lien"):""}</div>${riche(t.contenu||"(sans description)")}</div>
  ${long.map(([k,n])=>t[k]||ed?`<div class="evt equipe"><div class="tete"><b>${n}</b><span class="esp"></span>${ed?bouton("champLong","Modifier",{g,i,k,n},"lien"):""}</div>${riche(t[k]||"")}<script type="text/plain" id="long_${k}">${esc(t[k])}</script></div>`:"").join("")}
  ${t.fil.map(evt).join("")}</div>
  ${D.repondre?`<div class="card"><h2>${D.demandeur?"Le problème est-il résolu ?":"Clôture"}</h2><p class="aide">Sans réponse, le ticket est clos automatiquement.</p><div class="actions">${bouton("solution",D.demandeur?"Oui, clore le ticket":"Clore le ticket",{g,i,ok:1})}${bouton("solution",D.demandeur?"Non, le problème continue":"Rouvrir",{g,i},"sec")}</div></div>`:""}
  ${D.noter?`<div class="card"><h2>${t.note?"Votre note":"Votre avis"}</h2><div class="etoiles">${[1,2,3,4,5].map(n=>`<button type="button" data-a="noter" data-g="${g}" data-i="${i}" data-n="${n}" class="${n<=(t.note||0)?"on":""}" aria-label="${n} sur 5">★</button>`).join("")}</div>${t.note_texte?`<p>${esc(t.note_texte)}</p>`:""}</div>`:""}
  ${D.rouvrir?`<div class="actions" style="margin:0 0 16px">${bouton("rouvrir","Rouvrir le ticket",{g,i},"sec")}</div>`:""}
  ${D.suivre?`<div class="card reponse"><form data-a="repondre" data-g="${g}" data-i="${i}"><div class="onglets">${D.agir?["suivi:Répondre","tache:Tâche",...(["resolu"].includes(t.statut)?[]:["solution:Solution"])].map((x,n)=>{const[a,b]=x.split(":");return`<a href="#" data-a="nature" data-n="${a}" class="${n?"":"on"}">${b}</a>`;}).join(""):'<b>Ajouter un message</b>'}</div>
  <input type="hidden" name="nature" value="suivi">${D.agir&&gabarits.length?`<select data-a="gabarit" aria-label="Gabarit" style="margin-bottom:8px"><option value="">Insérer un gabarit…</option>${gabarits.map(x=>`<option value="${x.id}">${esc(x.nom)}</option>`).join("")}</select>`:""}
  <textarea name="contenu" rows="5" required aria-label="Message"></textarea>
  ${D.agir?`<div class="champs" data-pour="tache" hidden style="margin-top:10px"><div><label for="du">Durée (minutes)</label><input type="number" id="du" name="duree" min="0" step="5"></div><div><label for="de">Prévue le</label><input type="datetime-local" id="de" name="debut"></div><div><label for="c_cible_id">Confiée à</label>${combo("cible_id","utilisateur",MOI.id,MOI.nom,{filtre:"staff"})}</div><div><label for="et">État</label><select id="et" name="etat"><option value="a_faire">À faire</option><option value="fait">Terminée</option></select></div></div>`:""}
  <div class="barre" style="margin:10px 0 0"><input type="file" multiple aria-label="Pièces jointes" style="width:auto;max-width:260px;border:0;background:none;padding:4px 0">${D.agir?`<label class="case" data-pour="suivi tache"><input type="checkbox" name="prive"><span>Privé</span></label><label class="case" data-pour="suivi"><input type="checkbox" name="attente"><span>Mettre en attente</span></label>`:""}<span class="esp"></span><button>Envoyer</button></div></form></div>`:""}
  ${t.documents.length||(D.agir&&!fini)?`<div class="card"><h2>Documents</h2>${docs(t.documents,D.agir&&!fini)}${D.agir&&!fini?depot("itil",i,1):""}</div>`:""}
  ${MOI.staff?historique(t.historique):""}</div>
  <div class="lat"><div class="card"><h2>Suivi</h2><dl><dt>Statut</dt><dd>${ed?sel("statut",I.statuts,t.statut):statut(g,t.statut)}</dd>${g==="ticket"?`<dt>Type</dt><dd>${sel("type",[["incident","Incident"],["demande","Demande"]],t.type)}</dd>`:""}
  ${MOI.staff?`<dt>Urgence</dt><dd>${sel("urgence",u.filter(x=>x[0]<6),t.urgence)}</dd><dt>Impact</dt><dd>${sel("impact",u.filter(x=>x[0]<6),t.impact)}</dd>`:""}<dt>Priorité</dt><dd>${ed?sel("priorite",u,t.priorite):prio(t.priorite)}</dd>
  <dt>Catégorie</dt><dd>${ed?combo("categorie_id","categorie",t.categorie_id,t.categorie_id_lib,{ph:"Aucune",aria:"Catégorie"}):esc(t.categorie_id_lib)||"–"}</dd><dt>Lieu</dt><dd>${ed?combo("lieu_id","lieu",t.lieu_id,t.lieu_id_lib,{ph:"Aucun",aria:"Lieu"}):esc(t.lieu_id_lib)||"–"}</dd></dl></div>
  ${g==="ticket"&&(t.ttr||t.tto)?`<div class="card"><h2>Délais</h2><dl>${t.tto?`<dt>Prise en charge</dt><dd>${t.pris?`<span class="badge ${t.pris>t.tto?"ko":"ok"}">${jma(t.pris)}</span>`:`avant le ${jma(t.tto)}`}</dd>`:""}${t.ttr?`<dt>Résolution</dt><dd>${t.resolu?`<span class="badge ${t.resolu>t.ttr?"ko":"ok"}">${jma(t.resolu)}</span>`:t.statut==="attente"?'<span class="badge warn">suspendu (en attente)</span>':`<span class="${t.retard?"badge ko":""}">${t.retard?"dépassé : ":"avant le "}${jma(t.ttr)}</span>`}</dd>`:""}${t.temps?`<dt>Temps passé</dt><dd>${duree(t.temps)}</dd>`:""}</dl></div>`:""}
  ${g==="changement"?`<div class="card"><h2>Fenêtre prévue</h2><dl><dt>Début</dt><dd>${ed?`<input type="datetime-local" data-a="majT" data-g="${g}" data-i="${i}" name="prevu_debut" aria-label="Début" value="${esc((t.prevu_debut||"").replace(" ","T").slice(0,16))}">`:jma(t.prevu_debut)}</dd><dt>Fin</dt><dd>${ed?`<input type="datetime-local" data-a="majT" data-g="${g}" data-i="${i}" name="prevu_fin" aria-label="Fin" value="${esc((t.prevu_fin||"").replace(" ","T").slice(0,16))}">`:jma(t.prevu_fin)}</dd></dl></div>`:""}
  <div class="card"><h2>Personnes</h2>${g==="ticket"?act("demandeur","Demandeur"):""}${act("attribue","Attribué à")}${act("observateur","Observateurs")}</div>
  <div class="card"><h2>Matériel</h2><ul class="puces">${t.actifs.map(a=>`<li><span>${MOI.staff?lienO(a.genre,a.id,a.nom):esc(a.nom)} <span class="muted">${esc(a.ip||a.modele)}</span></span>${ed?bouton("actifOte","✕",{g,i,a:a.id},"x"):""}</li>`).join("")||'<li class="muted">Aucun</li>'}</ul>${ed?combo("actif","actif","","",{ph:"Lier un matériel…",aria:"Lier un matériel"}):""}</div>
  ${MOI.staff?`<div class="card"><h2>Liens</h2><ul class="puces">${t.liens.map(l=>`<li><a href="#/${l.genre}/${l.id}">${esc(MOI.itil[l.genre].lib)} #${l.id} ${esc(l.titre)}</a>${ed?bouton("lienOte","✕",{g,i,l:l.id},"x"):""}</li>`).join("")||'<li class="muted">Aucun</li>'}</ul>${ed?`<form data-a="lienNeuf" data-g="${g}" data-i="${i}" class="barre" style="margin:0"><input name="id" type="number" min="1" placeholder="N° de ticket" aria-label="N° de ticket" style="flex:1;width:auto;min-width:90px"><button class="sec mini">Lier</button></form>`:""}${t.aides?.length?`<h3>Articles proches</h3>${t.aides.map(a=>`<p><a href="#/faq/${a.id}">${esc(a.nom)}</a></p>`).join("")}`:""}</div>`:""}
  ${D.agir?`<div class="card"><h2>Actions</h2><div class="actions" style="margin:0">${ed?bouton("demanderAccord","Demander un accord",{g,i},"sec mini"):""}${g==="ticket"?`<a class="btn sec mini" href="#/probleme/nouveau?lie_a=${i}&titre=${encodeURIComponent(t.titre)}">Créer un problème</a>`:""}${g!=="changement"?`<a class="btn sec mini" href="#/changement/nouveau?lie_a=${i}&titre=${encodeURIComponent(t.titre)}">Créer un changement</a>`:""}${t.fil.some(e=>e.nature==="solution")?bouton("article","Créer un article d'aide",{g,i},"sec mini"):""}${bouton("imprimer","Imprimer",{},"sec mini")}${D.corbeille?(t.supprime?bouton("corbeilleT","Restaurer",{g,i,r:1},"sec mini")+bouton("corbeilleT","Supprimer définitivement",{g,i,d:1,confirmer:"Supprimer définitivement, avec les documents ?"},"danger mini"):bouton("corbeilleT","Corbeille",{g,i,confirmer:"Mettre à la corbeille ?"},"danger mini")):""}</div></div>`:""}</div></div>`;
};
const T=d=>`itil/${d.g}/${d.i}`;
const fait=()=>{rendre();compter();};
A.majT=async(d,s)=>{try{await put(T(d),{[s.name]:s.value});}finally{fait();}};
A.nature=(d,a)=>{const f=a.closest("form");$$(".onglets a",f).forEach(x=>x.classList.toggle("on",x===a));f.elements.nature.value=d.n;$$("[data-pour]",f).forEach(x=>x.hidden=!x.dataset.pour.split(" ").includes(d.n));};
A.gabarit=(d,s)=>{const g=gabarits.find(x=>x.id==s.value);if(g){const f=s.closest("form"),t=f.elements.contenu;t.value+=(t.value?"\n\n":"")+g.contenu;const o=$(`.onglets a[data-n="${g.nature}"]`,f);if(o)A.nature({n:g.nature},o);t.focus();}s.value="";};
A.repondre=async(d,f)=>{verifierCombos(f);const l=$("input[type=file]",f).files;await post(T(f.dataset)+"/evenement",d);try{await envoyerFichiers(l,"itil",f.dataset.i,d.prive);}catch(e){dire("Message envoyé, mais une pièce jointe a été refusée : "+e.message,1);}dire("Envoyé.");fait();};
A.prendre=async d=>{await post(T(d)+"/acteur",{role:"attribue",utilisateur_id:MOI.id});fait();};
A.acteurOte=async d=>{await post(T(d)+"/acteur",{role:d.role,utilisateur_id:d.u,groupe_id:d.gr,retirer:1});fait();};
A.actifOte=async d=>{await post(T(d)+"/actif",{actif_id:d.a,retirer:1});fait();};
A.lienOte=async d=>{await post(T(d)+"/lien",{id:d.l,retirer:1});fait();};
A.lienNeuf=async(d,f)=>{await post(T(f.dataset)+"/lien",d);fait();};
A.solution=async d=>{if(d.ok)await post(T(d)+"/solution",{accepte:1});else await post(T(d)+"/solution",{accepte:0,texte:await demander("Le problème continue","Qu'est-ce qui ne fonctionne pas ?","Rouvrir le ticket")});fait();};
A.rouvrir=async d=>{await post(T(d)+"/rouvrir",{texte:await demander("Rouvrir le ticket","Motif","Rouvrir")});fait();};
A.noter=async d=>{await post(T(d)+"/noter",{note:d.n,texte:await demander(`Votre note : ${d.n} sur 5`,"Un commentaire ? (facultatif)","Envoyer",false)});dire("Merci !");fait();};
A.accord=async d=>{await post("validation/"+d.n,d.ok?{accord:1}:{accord:0,texte:await demander("Refuser la demande","Motif du refus","Refuser")});dire("Réponse enregistrée.");fait();};
A.tacheEtat=async d=>{await put("evenement/"+d.n,{etat:d.etat});fait();};
A.evtSuppr=async d=>{await put("evenement/"+d.n,{supprimer:1});fait();};
const brut=id=>{const t=document.createElement("textarea");t.innerHTML=$("#"+id).textContent;return t.value;};
A.evtModifier=d=>{modale("Modifier",`<form data-a="evtEnreg" data-n="${d.n}"><textarea name="contenu" rows="8" required aria-label="Texte">${esc(brut("brut"+d.n))}</textarea><div class="actions"><button>Enregistrer</button>${bouton("fermer","Annuler",{},"sec")}</div></form>`);};
A.evtEnreg=async(d,f)=>{await put("evenement/"+f.dataset.n,d);A.fermer();fait();};
A.modifierT=async d=>{const t=await get(T(d));modale("Modifier la demande",`<form data-a="champEnreg" data-g="${d.g}" data-i="${d.i}"><label for="mt1">Titre</label><input id="mt1" name="titre" required value="${esc(t.titre)}"><label for="mt2" style="margin-top:10px">Description</label><textarea id="mt2" name="contenu" rows="10">${esc(t.contenu)}</textarea><div class="actions"><button>Enregistrer</button>${bouton("fermer","Annuler",{},"sec")}</div></form>`);};
A.champLong=d=>modale(d.n,`<form data-a="champEnreg" data-g="${d.g}" data-i="${d.i}"><textarea name="${d.k}" rows="10" aria-label="${esc(d.n)}">${esc(brut("long_"+d.k))}</textarea><div class="actions"><button>Enregistrer</button>${bouton("fermer","Annuler",{},"sec")}</div></form>`);
A.champEnreg=async(d,f)=>{await put(T(f.dataset),d);A.fermer();fait();};
A.demanderAccord=d=>modale("Demander un accord",`<form data-a="accordEnvoyer" data-g="${d.g}" data-i="${d.i}"><label for="c_cible_id2">À qui ?</label>${combo("cible_id","utilisateur","","",{id:"c_cible_id2"})}<label for="dat" style="margin-top:10px">Question</label><textarea id="dat" name="texte">Êtes-vous d'accord ?</textarea><div class="actions"><button>Envoyer</button>${bouton("fermer","Annuler",{},"sec")}</div></form>`);
A.accordEnvoyer=async(d,f)=>{verifierCombos(f);await post(T(f.dataset)+"/validation",d);A.fermer();fait();};
A.article=async d=>{const r=await post(T(d)+"/article");dire("Article créé : relisez-le avant de le rendre visible.");aller("o/kb_article/"+r.id);};
A.imprimer=()=>print();
A.corbeilleT=async d=>{if(d.r)await post(T(d)+"/restaurer");else await api("DELETE",T(d)+(d.d?"?definitif=1":""));if(d.r)fait();else{compter();aller(d.g);}};

/* ------------------------------------------------------------------ kanban (glisser-déposer) */
P.kanban=async(s,q)=>{
  const r=await get(`itil/ticket?${qs({vue:q.vue||"ouverts",taille:300,tri:"priorite"})}`),re=await get("itil/ticket?f_statut=resolu&taille=50"),l=[...r.lignes,...re.lignes.filter(t=>!q.vue||q.vue==="ouverts")];
  return`<h1>Tableau kanban</h1><div class="onglets"><a class="${q.vue?"":"on"}" href="#/kanban">Tous</a><a class="${q.vue==="miens"?"on":""}" href="#/kanban?vue=miens">Attribués à moi</a><a class="${q.vue==="retard"?"on":""}" href="#/kanban?vue=retard">En retard</a></div>${MOI.agit?'<p class="aide">Glissez une carte pour changer son statut. Au clavier, ouvrez le ticket et changez le statut dans « Suivi ».</p>':""}<div class="kanban">${MOI.itil.ticket.statuts.filter(x=>x[0]!=="clos").map(([k,t])=>{const c=l.filter(x=>x.statut===k);return`<div class="col" data-etat="${k}" data-depot="ticket"><h3>${esc(t)} <span class="nb">${c.length}</span></h3>${c.map(x=>`<div class="carte" draggable="${MOI.agit}" data-id="${x.id}"><a href="#/ticket/${x.id}">#${x.id} ${esc(x.titre)}</a><div class="bas">${prio(x.priorite)}<span>${esc(x.attribues[0]||"non attribué")}</span>${x.retard?'<span class="badge ko">En retard</span>':""}</div></div>`).join("")}</div>`;}).join("")}</div>`;
};
let glisse=null;
document.addEventListener("dragstart",e=>{const c=e.target.closest?.(".carte");if(c){glisse=c;e.dataTransfer.setData("text/plain",c.dataset.id);e.dataTransfer.effectAllowed="move";}});
document.addEventListener("dragover",e=>{const c=e.target.closest?.(".col");$$(".col.vise").forEach(x=>x!==c&&x.classList.remove("vise"));if(c&&glisse){e.preventDefault();c.classList.add("vise");}});
document.addEventListener("drop",async e=>{
  const c=e.target.closest?.(".col");$$(".col.vise").forEach(x=>x.classList.remove("vise"));if(!c||!glisse)return;e.preventDefault();
  const id=glisse.dataset.id,de=glisse.closest(".col").dataset.etat,vers=c.dataset.etat;glisse=null;if(de===vers)return;
  try{
    if(c.dataset.depot==="ticket"){if(vers==="resolu")await post(`itil/ticket/${id}/evenement`,{nature:"solution",contenu:await demander("Résoudre le ticket","Solution apportée","Résoudre")});else await put("itil/ticket/"+id,{statut:vers});}
    else await put("o/projet_tache/"+id,{etat:vers,...(vers==="fait"?{avancement:100}:{})});
  }catch(x){dire(x.message,1);}fait();
});

/* ------------------------------------------------------------------ libre-service */
P.catalogue=async([,i])=>{
  const l=await get("catalogue");
  if(i){
    const c=l.find(x=>x.id==i);if(!c)return vide("Ce service n'est plus proposé.");
    const q=c.questions.map((q,n)=>{const id="q"+n,r=q.requis?"required":"",e=`<label for="${id}">${esc(q.lib)}${q.requis?' <span class="r">*</span>':""}</label>`;return q.type==="case"?`<div class="large"><label class="case" style="padding:0"><input type="checkbox" name="${n}" ${r}><span>${esc(q.lib)}</span></label></div>`:`<div class="large">${e}${q.type==="zone"?`<textarea id="${id}" name="${n}" ${r}></textarea>`:q.type==="liste"?`<select id="${id}" name="${n}" ${r}>${optsel(q.choix.map(x=>[x,x]),"","")}</select>`:`<input id="${id}" name="${n}" type="${({nombre:"number",date:"date"})[q.type]||"text"}" ${r}>`}</div>`;}).join("");
    return`<h1>${esc(c.nom)}</h1><p>${esc(c.description)}</p>${c.validation?'<div class="annonce">Cette demande sera soumise à l\'accord d\'un superviseur.</div>':""}<form class="card" data-a="commander" data-i="${i}"><div class="champs">${q}<div><label for="urg">Urgence</label><select id="urg" name="urgence">${optsel([["2","Peut attendre"],["3","Normale"],["4","Urgente"]],3)}</select></div><div><label for="c_actif">Matériel concerné</label>${combo("actif","actif","","",{ph:"Facultatif"})}</div><div class="large"><label for="fi">Pièces jointes <span class="aide">capture d'écran, photo…</span></label><input type="file" id="fi" multiple></div></div><div class="actions"><button>Envoyer la demande</button><a class="btn sec" href="#/catalogue">Annuler</a></div></form>`;
  }
  const r={};for(const c of l)(r[c.rubrique]??=[]).push(c);
  return`<h1>Faire une demande</h1><div class="barre"><a class="btn sec" href="#/demande">Mon besoin n'est pas dans la liste</a>${MOI.chef?'<span class="esp"></span><a class="btn sec" href="#/o/catalogue">Gérer les formulaires</a>':""}</div>${Object.entries(r).map(([t,s])=>`<h2>${esc(t)}</h2><div class="services" style="margin-bottom:18px">${s.map(c=>`<a class="service" href="#/catalogue/${c.id}"><b>${esc(c.nom)}</b><span class="muted">${esc(c.description)}</span></a>`).join("")}</div>`).join("")||vide("Aucun service proposé.")}`;
};
A.commander=async(d,f)=>{verifierCombos(f);const r=await post("catalogue/"+f.dataset.i,Object.assign(d,{actifs:d.actif?[d.actif]:[]}));await finDemande(r,f);};
async function finDemande(r,f){try{await envoyerFichiers($("#fi",f).files,"itil",r.id);}catch(e){dire("Demande envoyée, mais une pièce jointe a été refusée : "+e.message,1);}dire(`Demande n° ${r.id} envoyée.`);compter();aller("ticket/"+r.id);}
P.demande=async()=>`<h1>Décrire mon besoin</h1><form class="card" data-a="demandeLibre"><div class="champs"><div class="large"><label for="ti">En quelques mots <span class="r">*</span></label><input id="ti" name="titre" required maxlength="250"></div><div class="large"><label for="co">Expliquez <span class="aide">message affiché, ce que vous faisiez, depuis quand…</span></label><textarea id="co" name="contenu" rows="7"></textarea></div><div><label for="ty">Il s'agit</label><select id="ty" name="type"><option value="incident">d'une panne</option><option value="demande">d'une demande</option></select></div><div><label for="urg">Urgence</label><select id="urg" name="urgence">${optsel([["2","Peut attendre"],["3","Normale"],["4","Urgente"]],3)}</select></div><div><label for="c_categorie_id">Catégorie</label>${combo("categorie_id","categorie")}</div><div class="large"><label for="fi">Pièces jointes</label><input type="file" id="fi" multiple></div></div><div class="actions"><button>Envoyer</button></div></form>`;
A.demandeLibre=async(d,f)=>{verifierCombos(f);await finDemande(await post("itil/ticket",d),f);};
P.faq=async([,i],q)=>{
  if(i){const a=await get("faq/"+i),o=MOI.objets.kb_article;return`<h1>${esc(a.nom)}</h1><p class="muted">${esc(a.categorie||"")} · mis à jour le ${jma(a.modifie,false)}${MOI.staff?` · ${a.faq?"visible dans la FAQ":"interne à l'équipe"} · ${a.vues} consultation(s)`:""}</p><div class="card">${riche(a.contenu)}</div>${a.documents.length?`<div class="card"><h2>Documents</h2>${docs(a.documents)}</div>`:""}<div class="actions"><a class="btn sec" href="#/faq">Retour</a>${o?.ecrire?`<a class="btn" href="#/o/kb_article/${i}">Modifier</a>`:""}${MOI.staff?"":'<a class="btn" href="#/catalogue">Cela ne suffit pas : faire une demande</a>'}</div>`;}
  const l=await get("faq?"+qs(q));
  return`<h1>${MOI.staff?"Base de connaissances":"Questions fréquentes"}</h1><div class="barre"><form data-a="filtrer"><input type="search" name="q" value="${esc(q.q)}" placeholder="Que cherchez-vous ?" aria-label="Rechercher"></form><span class="esp"></span>${MOI.objets.kb_article?.ecrire?'<a class="btn" href="#/o/kb_article/nouveau">Écrire un article</a>':""}</div><div class="services">${l.map(a=>`<a class="service" href="#/faq/${a.id}"><b>${esc(a.nom)}</b><span class="muted">${esc(a.categorie||"")}${MOI.staff&&!a.faq?" · interne":""}</span><br>${esc((a.extrait||"").replace(/[#*`]/g,"").slice(0,120))}…</a>`).join("")}</div>${l.length?"":vide("Aucun article ne correspond.")}`;
};
P.reservations=async()=>{
  const r=await get("o/reservation?tri=debut&sens=desc&taille=100"),n=isoJour(new Date());
  return`<h1>${MOI.staff?"Réservations":"Réserver du matériel"}</h1><form class="card" data-a="reserver"><h2>Nouvelle réservation</h2><div class="champs"><div><label for="c_actif_id">Matériel</label>${combo("actif_id","actif","","",{filtre:"reservable",requis:1})}</div><div><label for="rd">Du</label><input type="datetime-local" id="rd" name="debut" required value="${n}T09:00"></div><div><label for="rf">Au</label><input type="datetime-local" id="rf" name="fin" required value="${n}T12:00"></div>${MOI.staff?`<div><label for="c_utilisateur_id">Pour</label>${combo("utilisateur_id","utilisateur",MOI.id,MOI.nom)}</div>`:""}<div><label for="rm">Motif</label><input id="rm" name="commentaire"></div></div><div class="actions"><button>Réserver</button></div></form><div class="card plat"><div class="defile"><table><thead><tr><th>Matériel</th><th>Du</th><th>Au</th><th>Réservé par</th><th>Motif</th><th></th></tr></thead><tbody>${r.lignes.map(x=>`<tr><td>${esc(x.actif_id_lib)}</td><td>${jma(x.debut)}</td><td>${jma(x.fin)}</td><td>${esc(x.utilisateur_id_lib)}</td><td>${esc(x.commentaire)}</td><td>${x.fin>n?bouton("supprimerO","Annuler",{k:"reservation",i:x.id,confirmer:"Annuler cette réservation ?"},"sec mini"):""}</td></tr>`).join("")||`<tr><td colspan="6">${vide("Aucune réservation.")}</td></tr>`}</tbody></table></div></div>`;
};
A.reserver=async(d,f)=>{verifierCombos(f);await post("o/reservation",d);dire("Matériel réservé.");rendre();};

/* ------------------------------------------------------------------ planning, statistiques, recherche */
P.planning=async(s,q)=>{
  let a=q.depuis?new Date(q.depuis+"T00:00"):new Date();a.setHours(0,0,0,0);a.setDate(a.getDate()-(a.getDay()+6)%7);
  const b=new Date(a);b.setDate(b.getDate()+7);const l=await get(`planning?${qs({depuis:isoJour(a),jusque:isoJour(b),qui:q.qui})}`),auj=isoJour(new Date());
  const dec=n=>{const d=new Date(a);d.setDate(d.getDate()+n);return isoJour(d);},u=e=>e.quoi==="tache"?`${e.genre}/${e.itil_id}`:e.quoi==="changement"?"changement/"+e.id:e.quoi==="projet"?"o/projet/"+e.projet_id:"reservations";
  P.apres=()=>{const c=$("#page .combo");c?.addEventListener("choisi",()=>{const h=$("input[type=hidden]",c).value;changerQ({qui:h,qui_nom:h?$("input",c).value:""});});};
  return`<h1>Planning</h1><div class="barre"><a class="btn sec" href="#/planning?${qs({...q,depuis:dec(-7)})}">Précédente</a><a class="btn sec" href="#/planning">Cette semaine</a><a class="btn sec" href="#/planning?${qs({...q,depuis:dec(7)})}">Suivante</a><b>Semaine du ${jma(isoJour(a))}</b><span class="esp"></span><div style="min-width:220px">${combo("qui","utilisateur",q.qui,q.qui_nom,{filtre:"staff",ph:"Toute l'équipe",aria:"Technicien"})}</div></div><div class="semaine">${[0,1,2,3,4,5,6].map(n=>{const j=dec(n),e=l.filter(x=>x.debut.slice(0,10)<=j&&x.fin.slice(0,10)>=j);return`<div class="jour ${j===auj?"auj":""}"><h3>${["Lundi","Mardi","Mercredi","Jeudi","Vendredi","Samedi","Dimanche"][n]} ${j.slice(8)}/${j.slice(5,7)}</h3>${e.map(x=>`<a class="ev ${x.quoi}" href="#/${u(x)}"><b>${x.debut.slice(0,10)===j?x.debut.slice(11,16):"suite"}</b> ${esc(x.nom)}<small>${({tache:"Tâche",reservation:"Réservation",changement:"Changement",projet:"Projet"})[x.quoi]}${x.qui?" · "+esc(x.qui):""}${x.etat==="fait"?" · terminée":""}</small></a>`).join("")}</div>`;}).join("")}</div>`;
};
P.stats=async(s,q)=>{
  const d=await get("statistiques?"+qs(q)),B=(t,l,u)=>{const m=Math.max(1,...l.map(x=>x.n));return`<div class="card"><h2>${t}</h2>${l.some(x=>x.n)?`<div class="barres">${l.map(x=>`<span>${u?u(x):esc(x.nom)}</span><div class="p"><i style="width:${100*x.n/m}%"></i></div><span class="v">${x.n}</span>`).join("")}</div>`:vide("Aucune donnée.")}</div>`;};
  P.apres=()=>graph($("#g2"),d.periode);
  return`<h1>Statistiques</h1><form class="barre" data-a="filtrer"><label for="sd" style="margin:0">Du</label><input type="date" id="sd" name="depuis" value="${d.depuis}"><label for="sj" style="margin:0">au</label><input type="date" id="sj" name="jusque" value="${d.jusque}"><button class="sec">Afficher</button><span class="esp"></span>${bouton("imprimer","Imprimer",{},"sec")}</form>
  <div class="tuiles">${tuile("Tickets ouverts",d.ouverts)}${tuile("dont résolus",d.resolus)}${tuile("Prise en charge moyenne",duree(d.prise_moyenne))}${tuile("Résolution moyenne",duree(d.delai_moyen))}${tuile("Délais respectés",d.sla_respect==null?"–":d.sla_respect+" %","",d.sla_respect==null?"":d.sla_respect>=80?"ok":"warn")}${tuile(`Satisfaction (${d.avis} avis)`,d.satisfaction==null?"–":d.satisfaction+" / 5")}</div><p class="aide">Durées en heures ouvrées, sur les tickets ouverts pendant la période.</p>
  <div class="card"><h2>Ouverts et résolus</h2><div id="g2"></div><details><summary class="aide">Voir les chiffres</summary><div class="defile"><table><thead><tr><th>Période</th><th class="n">Ouverts</th><th class="n">Résolus</th></tr></thead><tbody>${d.periode.map(x=>`<tr><td>${x.k.length>7?jma(x.k):x.k.slice(5)+"/"+x.k.slice(0,4)}</td><td class="n">${x.ouverts}</td><td class="n">${x.resolus}</td></tr>`).join("")}</tbody></table></div></details></div>
  <div class="grille">${B("Par catégorie",d.categories)}${B("Par priorité",d.priorites)}${B("Par type",[{nom:"Incidents",n:d.incidents},{nom:"Demandes",n:d.demandes}])}${B("Par origine",d.sources)}${B("Par lieu",d.lieux)}${B("Principaux demandeurs",d.demandeurs)}${B("Matériels les plus concernés",d.actifs,x=>lienO(x.genre,x.id,x.nom))}</div>
  <div class="card"><h2>Par technicien</h2><div class="defile"><table><thead><tr><th>Technicien</th><th class="n">Tickets</th><th class="n">Résolus</th><th class="n">Hors délai</th><th class="n">Temps passé</th></tr></thead><tbody>${d.techniciens.map(x=>`<tr><td>${esc(x.nom)}</td><td class="n">${x.n}</td><td class="n">${x.resolus}</td><td class="n">${x.retards}</td><td class="n">${duree(x.minutes)}</td></tr>`).join("")}</tbody></table></div></div>`;
};
P.recherche=async(s,q)=>{const l=await get("recherche?"+qs(q));return`<h1>Recherche : ${esc(q.q)}</h1><div class="card">${l.length?`<table><tbody>${l.map(x=>`<tr><td><a class="t" href="#/${MOI.itil[x.quoi]?x.quoi+"/"+x.id:x.quoi==="kb_article"?"faq/"+x.id:`o/${x.quoi}/${x.id}`}">${esc(x.nom)}</a></td><td class="muted">${esc(MOI.itil[x.quoi]?.lib||MOI.objets[x.quoi]?.lib||"Article")}</td><td class="muted">${esc(x.plus)}</td></tr>`).join("")}</tbody></table>`:vide("Aucun résultat.")}</div>`;};

/* ------------------------------------------------------------------ profil, import */
P.profil=async()=>`<h1>Mon profil</h1><div class="grille"><div class="card"><h2>Compte</h2><p><b>${esc(MOI.nom)}</b> (${esc(MOI.login)})<br>${esc(MOI.mail||"sans adresse e-mail")}<br>${esc(MOI.profil_lib)}</p>${MOI.source==="annuaire"?'<p class="aide">Votre mot de passe est celui de l\'annuaire de l\'organisation.</p>':""}</div><div class="card"><h2>Double authentification</h2>${MOI.totp?`<p><span class="badge ok">Active</span></p><form data-a="fa_fin"><input type="hidden" name="action" value="2fa_arret"><label for="fc">Code à 6 chiffres, pour la désactiver</label><input id="fc" name="code" inputmode="numeric" maxlength="6" required><div class="actions"><button class="sec">Désactiver</button></div></form>`:`<p>Ajoutez un code à 6 chiffres à la connexion, avec une application comme FreeOTP ou Aegis.</p><div id="fa">${bouton("fa_debut","Activer")}</div>`}</div></div>${MOI.source==="annuaire"?"":`<div class="card accueil" style="margin:0;max-width:520px"><h2>Changer mon mot de passe</h2>${formMdp()}</div>`}`;
A.fa_debut=async()=>{const r=await post("moi",{action:"2fa_debut"});$("#fa").innerHTML=`<p>Dans l'application, ajoutez un compte avec cette clé (type : temporel, 6 chiffres) :</p><p><code>${r.secret.match(/.{4}/g).join(" ")}</code></p><p class="aide"><a href="${esc(r.uri)}">Ouvrir dans l'application</a> si elle est sur cet appareil.</p><form data-a="fa_fin"><input type="hidden" name="action" value="2fa_fin"><label for="fc">Code affiché par l'application</label><input id="fc" name="code" inputmode="numeric" maxlength="6" required><div class="actions"><button>Confirmer</button></div></form>`;$("#fc").focus();};
A.fa_fin=async d=>{await post("moi",d);MOI=await get("moi");dire("Enregistré.");rendre();};
P.import=async([,k])=>{const o=MOI.objets[k];if(!o?.ecrire)return vide("Accès refusé.");return`<h1>Importer : ${esc(o.libs.toLowerCase())}</h1><div class="card"><p>Choisissez un fichier CSV : un export de MCIE ITSM, d'Excel, ou de GLPI (liste affichée, puis export CSV). La première ligne contient les noms des colonnes.</p><p class="aide">Reconnues : ${esc(o.champs.filter(c=>!c.lecture&&c.type!=="password").map(c=>c.lib).join(", "))}.</p><form data-a="importer" data-k="${k}"><input type="file" id="csv" accept=".csv,text/csv" required aria-label="Fichier CSV"><div class="actions"><button>Vérifier le fichier</button><a class="btn sec" href="#/o/${k}">Retour</a></div></form><div id="bilan"></div></div>`;};
let csv="";
async function lireCsv(f){const b=await f.arrayBuffer();try{return new TextDecoder("utf-8",{fatal:true}).decode(b);}catch(e){return new TextDecoder("windows-1252").decode(b);}}
A.importer=async(d,f)=>{csv=await lireCsv($("#csv",f).files[0]);await bilan(f.dataset.k,true);};
async function bilan(k,simuler){const r=await post(`o/${k}/import`,{texte:csv,simuler});$("#bilan").innerHTML=`<h3>${simuler?"Vérification (rien n'est encore enregistré)":"Import terminé"}</h3><p><span class="badge ok">${r.crees} à créer</span> <span class="badge">${r.modifies} à mettre à jour</span> <span class="badge ${r.erreurs_total?"ko":"gris"}">${r.erreurs_total} erreur(s)</span></p><p class="aide">Colonnes utilisées : ${esc(r.colonnes.join(", "))}.${r.ignorees.length?" Ignorées : "+esc(r.ignorees.join(", "))+".":""}</p>${r.erreurs.length?`<pre>${esc(r.erreurs.join("\n"))}</pre>`:""}${simuler&&r.crees+r.modifies?bouton("importerVrai",`Importer ${r.crees+r.modifies} ligne(s)`,{k}):""}`.replace(/à créer/,simuler?"à créer":"créé(s)").replace(/à mettre à jour/,simuler?"à mettre à jour":"mis à jour");}
A.importerVrai=d=>bilan(d.k,false);

/* ------------------------------------------------------------------ administration */
P.agents=async()=>{const l=await get("admin/agents"),u=location.origin+"/front/inventory.php",lim=new Date();lim.setDate(lim.getDate()-30);
  return`<h1>Agents d'inventaire</h1><div class="card"><h2>Installer un agent</h2><p>MCIE ITSM reçoit les inventaires de <b>GLPI Agent</b> (Windows, Linux, macOS), agent libre du projet GLPI. Adresse du serveur à indiquer pendant son installation :</p><p><code>${esc(u)}</code></p><p class="aide">Avec le certificat créé à l'installation, copiez <code>/etc/mcie-itsm/tls/itsm.crt</code> sur le poste et utilisez l'option <code>ca-cert-file</code>. Exemple sous Debian : <code>server = ${esc(u)}</code> et <code>ca-cert-file = /etc/glpi-agent/itsm.crt</code> dans <code>/etc/glpi-agent/agent.cfg</code>, puis <code>glpi-agent --force</code>. Le guide détaille chaque système.</p></div>
  <div class="card plat"><div class="defile"><table><thead><tr><th>Matériel</th><th>Agent</th><th>Version</th><th>Étiquette</th><th>Adresse IP</th><th>Dernier contact</th><th>Dernier inventaire</th><th></th></tr></thead><tbody>${l.map(a=>`<tr><td>${a.actif_id?lienO(a.genre,a.actif_id,a.nom):'<span class="muted">pas encore d\'inventaire</span>'}</td><td>${esc(a.deviceid)}</td><td>${esc(a.version)}</td><td>${esc(a.etiquette)}</td><td>${esc(a.ip)}</td><td>${a.contact<isoJour(lim)?`<span class="badge ko">${jma(a.contact)}</span>`:jma(a.contact)}</td><td>${jma(a.inventaire)}</td><td>${MOI.admin?bouton("agentSuppr","✕",{i:a.id,confirmer:"Oublier cet agent ? Le matériel est conservé."},"x"):""}</td></tr>`).join("")||`<tr><td colspan="8">${vide("Aucun agent ne s'est encore présenté.")}</td></tr>`}</tbody></table></div></div>`;};
A.agentSuppr=async d=>{await post("admin/agent_suppr",{id:d.i});rendre();};
P.journal=async(s,q)=>{const r=await get("admin/journal?"+qs(q));return`<h1>Journal d'audit</h1><div class="barre"><form data-a="filtrer"><input type="search" name="q" value="${esc(q.q)}" placeholder="Auteur, action, adresse IP…" aria-label="Filtrer"></form></div><div class="card plat"><div class="defile"><table><thead><tr><th>Date</th><th>Auteur</th><th>Action</th><th>Objet</th><th>Détail</th><th>IP</th></tr></thead><tbody>${r.lignes.map(x=>`<tr><td style="white-space:nowrap">${jma(x.date)}</td><td>${esc(x.auteur)}</td><td>${esc(x.action)}</td><td>${esc(x.objet)} ${x.objet_id||""}</td><td style="white-space:pre-line;overflow-wrap:anywhere">${esc(x.detail)}</td><td>${esc(x.ip)}</td></tr>`).join("")}</tbody></table></div>${pages(r)}</div>`;};
const REG=[
  ["Organisation",[["organisation","Nom de l'organisation"],["url","Adresse du portail","text","utilisée dans les courriels, ex. https://itsm.exemple.fr:10980"],["accueil","Message d'accueil","textarea"],["session_heures","Déconnexion après (heures d'inactivité)","int"],["taille_max_mo","Taille maximale d'une pièce jointe (Mo)","int"]]],
  ["Tickets",[["cloture_auto_jours","Clôture automatique après résolution (jours, 0 = jamais)","int"],["ticket_impact_defaut","Impact par défaut (1 à 5)","int"],["reouverture","Le demandeur peut rouvrir un ticket clos","bool"],["satisfaction","Enquête de satisfaction à la clôture","bool"]]],
  ["Heures ouvrées (calcul des délais)",[["heure_debut","Début de journée","time"],["heure_fin","Fin de journée","time"],["jours_ouvres","Jours ouvrés","text","1 = lundi … 7 = dimanche"],["alerte_sla_pct","Alerter à ce pourcentage du délai","int"],["feries_fr","Jours fériés français","bool"],["feries","Autres jours de fermeture","text","dates séparées par des virgules, ex. 24/12/2026, 31/12/2026"],["alerte_jours","Signaler les échéances (jours à l'avance)","int"]]],
  ["Courriel : envoi (SMTP)",[["smtp_actif","Envoyer les notifications par courriel","bool"],["smtp_hote","Serveur","text","ex. mail.inframcie.fr"],["smtp_port","Port","int"],["smtp_securite","Sécurité","select",[["starttls","STARTTLS (587)"],["ssl","TLS direct (465)"],["aucune","Aucune (réseau local)"]]],["smtp_user","Identifiant"],["smtp_mdp","Mot de passe","password"],["smtp_de","Adresse d'expédition","text","ex. support@exemple.fr"],["smtp_verifier","Vérifier le certificat du serveur","bool"]],[["smtp","Envoyer un essai à mon adresse"]]],
  ["Courriel : tickets par messagerie (IMAP)",[["imap_actif","Créer les tickets à partir d'une boîte","bool"],["imap_hote","Serveur"],["imap_port","Port","int"],["imap_user","Identifiant"],["imap_mdp","Mot de passe","password"],["imap_dossier","Dossier"],["imap_inconnus","Accepter les expéditeurs inconnus (un compte demandeur est créé)","bool"],["imap_verifier","Vérifier le certificat du serveur","bool"]],[["imap","Relever maintenant"]]],
  ["Annuaire LDAP / Active Directory",[["ldap_actif","Autoriser la connexion avec l'annuaire","bool"],["ldap_modele","Type d'annuaire","select",[["synology","Synology LDAP Server"],["openldap","OpenLDAP"],["ad","Active Directory"]]],["ldap_uri","Adresse","text","ex. ldaps://192.168.0.10:636"],["ldap_starttls","STARTTLS (avec ldap://)","bool"],["ldap_base","Base de recherche","text","ex. dc=martinscie,dc=lan"],["ldap_dn","Compte de lecture (DN)"],["ldap_mdp","Mot de passe","password"],["ldap_filtre","Filtre"],["ldap_login","Attribut identifiant"],["ldap_nom","Attribut nom"],["ldap_prenom","Attribut prénom"],["ldap_mail","Attribut e-mail"],["ldap_profil","Profil des nouveaux comptes","select",[["demandeur","Demandeur"],["observateur","Observateur"],["technicien","Technicien"]]],["ldap_verifier","Vérifier le certificat de l'annuaire","bool"]],[["ldap","Tester"],["ldap_sync","Synchroniser les comptes"]]],
  ["Inventaire automatique",[["inventaire_actif","Accepter les inventaires des agents","bool"],["inventaire_logiciels","Enregistrer les logiciels installés","bool"],["inventaire_heures","Fréquence (heures)","int"],["inventaire_reseaux","Réseaux autorisés","textarea"],["inventaire_user","Identifiant demandé aux agents","text","facultatif"],["inventaire_mdp","Mot de passe des agents","password"]]],
  ["Sauvegarde",[["sauvegarde_auto","Sauvegarde quotidienne","bool"],["sauvegarde_garder","Nombre de sauvegardes conservées","int"]]]];
P.reglages=async()=>{const p=await get("param");return`<h1>Réglages</h1>${REG.map(([t,l,b])=>`<form class="card" data-a="regler"><h2>${t}</h2><div class="champs">${l.map(([nom,lb,type="text",x])=>type==="time"?`<div><label for="f_${nom}">${lb}</label><input type="time" id="f_${nom}" name="${nom}" value="${esc(p[nom])}"></div>`:champ({nom,lib:lb,type,aide:type==="select"?"":x,options:type==="select"?x:[]},p[nom])).join("")}</div><div class="actions"><button>Enregistrer</button>${(b||[]).map(([a,n])=>bouton("essai",n,{e:a},"sec")).join("")}</div></form>`).join("")}<p class="aide">Les boutons d'essai utilisent les réglages enregistrés.</p>`;};
A.regler=async d=>{await put("param",d);MOI=await get("moi");dessinerMenu();dire("Réglages enregistrés.");};
A.essai=async d=>{dire((await post("admin/"+d.e)).message);};
document.addEventListener("change",async e=>{if(e.target.name==="ldap_modele"){const m=await post("admin/ldap_modele",{modele:e.target.value}).catch(()=>({}));for(const[k,v]of Object.entries(m))e.target.form.elements[k].value=v;}});
P.systeme=async()=>{const [d,c]=await Promise.all([get("admin/etat"),get("admin/courriels")]);return`<h1>Système et sauvegardes</h1><div class="tuiles">${Object.entries(d.nombres).map(([k,v])=>tuile(k,v)).join("")}${tuile("Base",taille(d.base))}${tuile("Pièces jointes",taille(d.documents))}${tuile("Disque libre",taille(d.disque_libre),"",d.disque_libre<2e9?"ko":"")}</div>
  <div class="grille"><div class="card"><h2>Tâches automatiques</h2><table><tbody>${Object.entries(d.taches).map(([k,t])=>`<tr><td>${esc(k)}</td><td><span class="badge ${t.ok?"ok":"ko"}">${esc(t.texte)}</span></td><td class="muted">${jma(t.date)}</td></tr>`).join("")||`<tr><td>${vide("Premier passage dans quelques secondes.")}</td></tr>`}</tbody></table></div>
  <div class="card"><h2>Sauvegardes</h2><p class="aide">Base et documents, dans ${esc(d.donnees)}/sauvegardes. Copiez-les aussi sur une autre machine (NAS). Restauration : <code>sudo mcie-itsm-restaurer ARCHIVE</code></p><ul class="puces">${d.sauvegardes.map(s=>`<li><a href="/api/sauvegarde/${esc(s.nom)}">${esc(s.nom)}</a><span class="muted">${taille(s.taille)}</span></li>`).join("")}</ul>${bouton("sauvegarder","Sauvegarder maintenant")}</div></div>
  <div class="card"><h2>Courriels envoyés</h2>${c.some(x=>x.etat==="erreur")?bouton("renvoyer","Réessayer les envois en échec",{},"sec mini"):""}<div class="defile" style="max-height:360px;overflow:auto"><table><tbody>${c.map(x=>`<tr><td>${jma(x.date)}</td><td>${esc(x.a)}</td><td>${esc(x.sujet)}</td><td><span class="badge ${({envoye:"ok",erreur:"ko"})[x.etat]||"warn"}">${({envoye:"envoyé",erreur:"échec",attente:"en attente"})[x.etat]}</span><div class="aide">${esc(x.erreur)}</div></td></tr>`).join("")||`<tr><td>${vide("Aucun.")}</td></tr>`}</tbody></table></div></div><p class="aide">MCIE ITSM ${esc(d.version)} · Python ${esc(d.python)}</p>`;};
A.sauvegarder=async()=>{dire((await post("admin/sauvegarder")).message);rendre();};
A.renvoyer=async()=>{await post("admin/renvoyer");rendre();};
P.api=async()=>{const l=await get("admin/jetons");return`<h1>Jetons d'API</h1><div class="card"><p>Un jeton permet à un outil (Zabbix, script…) d'utiliser MCIE ITSM avec les droits d'un compte. Choisissez un compte dédié, avec le profil le plus limité possible.</p><form data-a="jeton" class="barre"><input name="nom" required placeholder="Nom, ex. Zabbix" aria-label="Nom" style="width:200px"><div style="min-width:220px">${combo("utilisateur_id","utilisateur","","",{ph:"Compte utilisé",aria:"Compte"})}</div><button>Créer</button></form><div id="jeton"></div></div><div class="card"><table><tbody>${l.map(j=>`<tr><td>${esc(j.nom)}</td><td>${esc(j.login)}</td><td>créé le ${jma(j.cree)}</td><td>${j.vu?"utilisé le "+jma(j.vu):"jamais utilisé"}</td><td>${bouton("jetonSuppr","Supprimer",{i:j.id,confirmer:"Supprimer ce jeton ?"},"danger mini")}</td></tr>`).join("")||`<tr><td>${vide("Aucun jeton.")}</td></tr>`}</tbody></table></div><div class="card"><h2>Exemple : créer un ticket</h2><pre>curl --cacert itsm.crt -H "Authorization: Bearer VOTRE_JETON" -H "Content-Type: application/json" \\
  -d '{"titre":"Disque plein sur SRV01","type":"incident","urgence":4}' \\
  ${esc(location.origin)}/api/itil/ticket</pre></div>`;};
A.jeton=async(d,f)=>{verifierCombos(f);if(!d.utilisateur_id)throw new Error("Choisissez le compte utilisé par le jeton.");const r=await post("admin/jeton",d);await rendre();$("#jeton").innerHTML=`<div class="annonce warn"><b>Copiez ce jeton maintenant, il ne sera plus affiché :</b><p><code>${esc(r.jeton)}</code></p></div>`;};
A.jetonSuppr=async d=>{await post("admin/jeton_suppr",{id:d.i});rendre();};

/* ------------------------------------------------------------------ démarrage */
(async()=>{try{MOI=await get("moi");}catch(e){return connexion();}if(MOI.doit_changer)premiere();else coque();})();
