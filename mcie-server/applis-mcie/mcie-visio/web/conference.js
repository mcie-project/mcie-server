/* MCIE Visio : la conférence (WebRTC). Chaque participant est relié directement à tous les autres. */
"use strict";
var CONF=null;
const IC={micro:'<path d="M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5 11a7 7 0 0 0 14 0M12 18v3"/>',camera:'<path d="M3 7h12v10H3zM15 11l6-4v10l-6-4z"/>',ecran:'<path d="M3 4h18v12H3zM8 20h8M12 16v4M12 13V8M9.5 10L12 7.5 14.5 10"/>',main:'<path d="M8 13V6a1.5 1.5 0 0 1 3 0v5V4.500a1.500 1.500 0 0 1 3 0V11V6a1.500 1.500 0 0 1 3 0v8c0 4-2 7-6 7-3 0-4.500-1.500-6-4l-2-3.500c-.8-1.600 1-2.700 2.200-1.500z"/>',reac:'<circle cx="12" cy="12" r="9"/><path d="M8 14c1.500 3 6.500 3 8 0M9 9v.5M15 9v.5"/>',chat:'<path d="M4 5h16v11H9l-5 4z"/>',gens:'<circle cx="9" cy="8" r="3.500"/><path d="M3 20c0-7 12-7 12 0M16 5a3.500 3.500 0 0 1 0 6.500M18 14c2 1 3 3 3 6"/>',tableau:'<path d="M3 4h18v13H3zM7 13c2-6 4 2 6-3s2 1 4 0M8 21l2-4M16 21l-2-4"/>',notes:'<path d="M5 3h14v18H5zM8 8h8M8 12h8M8 16h5"/>',sondage:'<path d="M5 20V11M12 20V4M19 20v-6"/>',plus:'<path d="M5 12h.1M12 12h.1M19 12h.1"/>',quitter:'<path d="M3 14c5-5 13-5 18 0l-2 3-4-1.500V13a11 11 0 0 0-6 0v2.500L5 17z"/>'};
const ic=n=>`<svg viewBox="0 0 24 24" aria-hidden="true">${IC[n]}</svg>`;
const inits=n=>n.split(/\s+/).map(x=>x[0]||"").join("").slice(0,2).toUpperCase();
const garder=(k,v)=>{try{if(v===undefined)return localStorage.getItem("visio_"+k)||"";localStorage.setItem("visio_"+k,v);}catch(e){return"";}};

/* ------------------------------------------------------------------ préparation : caméra, micro, nom */
let PRE=null;
function arreterPre(){if(!PRE)return;clearInterval(PRE.t);PRE.ctx?.close();if(!PRE.donne)PRE.flux?.getTracks().forEach(t=>t.stop());PRE=null;}
async function medias(mic,cam,video=true){
  const a={deviceId:mic?{exact:mic}:undefined,echoCancellation:true,noiseSuppression:true,autoGainControl:true},v={deviceId:cam?{exact:cam}:undefined,width:{ideal:1280},height:{ideal:720},frameRate:{ideal:24,max:30}};
  if(!navigator.mediaDevices?.getUserMedia)throw new Error("Le navigateur n'autorise pas la caméra sur cette adresse : ouvrez le portail en https://");
  for(const c of[{audio:a,video:v},{audio:true,video:true},{audio:a},{video:v}])try{return await navigator.mediaDevices.getUserMedia(c);}catch(e){if(e.name==="NotAllowedError")throw new Error("Accès refusé à la caméra et au micro. Autorisez-les avec l'icône à gauche de l'adresse, puis rechargez la page. Vous pouvez aussi entrer sans.");}
  throw new Error("Aucun micro ni caméra trouvé. Vous pouvez entrer pour écouter et écrire.");
}
async function preparer(code){
  if(CONF&&CONF.code===code)return;arreterPre();
  const app=$("#app");app.innerHTML=`<div class="prep"><div class="card">${vide("Un instant…")}</div></div>`;
  let s;try{const r=await fetch("/api/salle/"+code);s=await r.json();if(!r.ok)throw new Error(s.erreur);}catch(e){app.innerHTML=`<div class="prep"><div class="card"><h1>Réunion introuvable</h1><p>${esc(e.message)}</p><a class="btn" href="#/">Accueil</a></div></div>`;return;}
  if(s.interdit){sessionStorage.setItem("apres","r/"+code);app.innerHTML=`<div class="prep"><div class="card"><h1>Connexion nécessaire</h1><p>Cette réunion n'accepte que les personnes qui ont un compte.</p><a class="btn" href="#/">Se connecter</a><p class="aide">Ouvrez ensuite de nouveau le lien de la réunion.</p></div></div>`;return;}
  document.title=s.nom+" · "+s.produit;
  app.innerHTML=`<div class="prep"><form class="card" data-a="confEntrer" data-code="${esc(code)}"><div class="entete"><img src="logo.svg" alt="" width="42"><div><h1 style="margin:0">${esc(s.nom)}</h1><small class="muted">${esc(s.organisation)}${s.debut?" · "+jma(s.debut):""}${s.present?` · ${s.present} personne(s) déjà là`:""}</small></div></div><div id="pmsg"></div><div class="deux"><div><div class="vig miroir" id="papercu"><video autoplay playsinline muted></video><div class="av"><span style="background:#3987e5">${esc(inits(s.moi||"?"))}</span></div></div><label>Votre micro</label><div class="niveau"><i></i></div></div>
  <div>${s.compte?`<p>Vous entrez en tant que <b>${esc(s.moi)}</b>.</p>`:`<label for="pn">Votre nom</label><input id="pn" name="nom" required maxlength="60" value="${esc(garder("nom"))}" autocomplete="name">`}${s.mdp?`<label for="pp">Mot de passe de la réunion</label><input id="pp" name="mdp" type="password" required autocomplete="off">`:""}
  <label for="pm">Micro</label><select id="pm" data-pre="m"></select><label for="pc">Caméra</label><select id="pc" data-pre="c"></select><label class="case" style="margin-top:12px"><input type="checkbox" name="micro" checked><span>Entrer avec le micro ouvert</span></label><label class="case"><input type="checkbox" name="camera" ${garder("sanscam")?"":"checked"}><span>Entrer avec la caméra</span></label>
  <div class="actions" style="margin-top:16px"><button>${s.attente?"Demander à entrer":"Entrer dans la réunion"}</button><a class="btn sec" href="#/">Retour</a></div>${s.attente?'<p class="aide">Un animateur doit accepter votre entrée.</p>':""}</div></div></form></div>`;
  PRE={code,s};PRE.pret=apercu(garder("mic"),garder("cam"));
}
async function apercu(mic,cam){
  const moi=PRE;clearInterval(moi.t);moi.ctx?.close();moi.ctx=null;moi.flux?.getTracks().forEach(t=>t.stop());moi.flux=null;
  try{moi.flux=await medias(mic,cam);$("#pmsg").innerHTML="";}catch(e){if(PRE===moi)$("#pmsg").innerHTML=`<div class="annonce warn">${esc(e.message)}</div>`;}
  if(PRE!==moi){moi.flux?.getTracks().forEach(t=>t.stop());return;}
  const v=$("#papercu"),f=moi.flux,l=await navigator.mediaDevices?.enumerateDevices().catch(()=>[])||[];if(PRE!==moi)return;
  v.classList.toggle("cam",!!f?.getVideoTracks().length);if(f)$("video",v).srcObject=f;
  for(const[z,k]of[["#pm","audioinput"],["#pc","videoinput"]]){const t=f?.getTracks().find(x=>x.kind===k.slice(0,5))?.getSettings().deviceId;$(z).innerHTML=optsel(l.filter(d=>d.kind===k&&d.deviceId).map((d,i)=>[d.deviceId,d.label||`Appareil ${i+1}`]),t)||'<option value="">Aucun</option>';}
  if(f?.getAudioTracks().length){moi.ctx=new AudioContext();const n=mesureur(moi.ctx,f);moi.t=setInterval(()=>{const b=$(".niveau i");if(b)b.style.width=Math.min(100,n()*260)+"%";},120);}
}
document.addEventListener("change",e=>{if(e.target.dataset.pre&&PRE)PRE.pret=apercu($("#pm").value,$("#pc").value);});
function mesureur(ctx,flux){const a=ctx.createAnalyser(),b=new Float32Array(512);a.fftSize=512;ctx.createMediaStreamSource(flux).connect(a);return()=>{a.getFloatTimeDomainData(b);let s=0;for(const x of b)s+=x*x;return Math.sqrt(s/b.length);};}
A.confEntrer=async(d,f)=>{
  await Promise.race([PRE?.pret,new Promise(r=>setTimeout(r,20000))]);       // la caméra peut encore s'ouvrir
  const code=f.dataset.code,r=await fetch("/api/salle/"+code,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({nom:d.nom||"",mdp:d.mdp||""})}),j=await r.json();
  if(!r.ok)throw new Error(j.erreur);
  if(d.nom)garder("nom",d.nom);garder("sanscam",d.camera?"":"1");if($("#pm").value)garder("mic",$("#pm").value);if($("#pc").value)garder("cam",$("#pc").value);
  const flux=PRE?.flux||null,s=PRE?.s;if(PRE)PRE.donne=true;arreterPre();
  CONF=new Conference(code,flux,{micro:!!d.micro,camera:!!d.camera},{nom:d.nom||"",mdp:d.mdp||""},s);CONF.ouvrir(j.ticket);
};

/* ------------------------------------------------------------------ conférence */
class Conference{
  constructor(code,flux,veut,acces,info){
    this.code=code;this.flux=flux||new MediaStream();this.veut=veut;this.acces=acces;this.info=info;this.pairs=new Map();this.gens=new Map();this.moi=null;this.volet="";this.nonLus=0;this.sondages=new Map();this.traits=[];this.notes="";this.messages=[];this.attente=[];this.outil="libre";this.coul="#00d4ff";this.ep=4;this.epingle=null;this.essais=0;this.niveaux=new Map();
    this.ctx=new AudioContext();this.minuterie=setInterval(()=>this.battre(),250);this.touche=e=>this.clavier(e);document.addEventListener("keydown",this.touche);document.addEventListener("keyup",this.touche);
    this.partir=()=>this.ws?.close();addEventListener("pagehide",this.partir);
  }
  get piste(){return{a:this.flux.getAudioTracks()[0]||null,v:this.flux.getVideoTracks()[0]||null};}
  ouvrir(ticket){
    const ws=this.ws=new WebSocket(`${location.protocol==="https:"?"wss":"ws"}://${location.host}/ws?ticket=${encodeURIComponent(ticket)}`);
    ws.onmessage=e=>{const m=JSON.parse(e.data);try{this["r_"+m.t]?.(m);}catch(x){console.error(x);}};
    ws.onclose=()=>{if(this.ws===ws&&!this.fini)this.renouer();};
  }
  async renouer(){
    for(const id of[...this.pairs.keys()])this.oterPair(id);this.gens.clear();
    if(this.essais++>7)return this.r_fin({texte:"La connexion au serveur est perdue."});
    this.avis("Connexion perdue. Nouvel essai…");await new Promise(r=>setTimeout(r,Math.min(8000,700*2**this.essais)));if(this.fini)return;
    try{const r=await fetch("/api/salle/"+this.code,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(this.acces)}),j=await r.json();if(!r.ok)return this.r_fin({texte:j.erreur});this.ouvrir(j.ticket);}catch(e){this.renouer();}
  }
  dire(t,o={}){if(this.ws?.readyState===1)this.ws.send(JSON.stringify({...o,t}));}
  /* --- messages du serveur */
  r_patienter(m){$("#app").innerHTML=`<div class="prep"><div class="card" style="text-align:center;max-width:480px"><h1>${esc(this.info?.nom||"Réunion")}</h1><p>${m.anime?"Votre demande est envoyée. Un animateur va vous faire entrer.":"L'animateur n'est pas encore arrivé. Vous entrerez dès qu'il vous aura accepté."}</p>${bouton("confQuitter","Annuler",{},"sec")}</div></div>`;}
  r_bienvenue(m){
    this.essais=0;this.moi=m.moi;this.jeton=m.jeton;this.nom=m.nom;this.debut=Date.now()-m.depuis*1000;this.traits=m.tableau;this.notes=m.notes;this.verrou=m.verrou;this.attente=m.attente;this.messages=m.messages;this.sondages=new Map(m.sondages.map(s=>[s.id,s]));
    this.glace=m.glace.map(g=>({...g,urls:g.urls.map(u=>u.replace("{HOTE}",location.hostname.includes(":")?`[${location.hostname.replace(/[[\]]/g,"")}]`:location.hostname))}));
    this.gens=new Map(m.gens.map(g=>[g.id,g]));this.gens.set(this.moi.id,this.moi);
    if(m.muet&&!this.dejaEntre)this.veut.micro=false;this.dejaEntre=true;
    this.etat={micro:this.veut.micro&&!!this.piste.a,camera:this.veut.camera&&!!this.piste.v,ecran:!!this.ecran,main:false,enregistre:!!this.enreg};this.appliquer();
    this.dessiner();this.avis("");
    for(const g of m.gens)this.creerPair(g.id,true);       // le dernier arrivé appelle les autres
    this.ctx.resume();
  }
  r_arrive({p}){this.gens.set(p.id,p);this.creerPair(p.id,false);this.vignettes();this.peindreVolet();this.avis(`${p.nom} est arrivé(e).`,3000);this.son(660);}
  r_part({id}){const g=this.gens.get(id);this.gens.delete(id);this.oterPair(id);this.vignettes();this.peindreVolet();if(g)this.avis(`${g.nom} est parti(e).`,3000);}
  r_fiche({p}){const a=this.gens.get(p.id);this.gens.set(p.id,p);if(p.id===this.moi.id){const an=this.moi.animateur;this.moi=p;this.etat.main=p.main;if(an!==p.animateur){this.avis(p.animateur?"Vous êtes maintenant animateur.":"Vous n'êtes plus animateur.",4000);this.barre();}}
    if(a&&!a.main&&p.main&&p.id!==this.moi.id){this.avis(`${p.nom} lève la main.`,4000);this.son(880);}if(a&&!a.enregistre&&p.enregistre)this.avis(`${p.nom} enregistre la réunion.`,6000);if(a&&!a.ecran&&p.ecran)this.epingle=null;this.vignettes();this.peindreVolet(true);}
  r_attente({l}){this.attente=l;this.demandes();}
  r_attente_plus({p}){this.attente.push(p);this.demandes();this.son(990);}
  r_attente_moins({id}){this.attente=this.attente.filter(a=>a.id!==id);this.demandes();}
  r_couper({quoi,par}){if(this.etat[quoi]){this.regler(quoi,false);this.avis(`${par} a coupé votre ${quoi==="micro"?"micro":"caméra"}.`,5000);}}
  r_erreur({texte}){dire(texte,1);}
  r_verrou({oui,par}){this.verrou=oui;this.avis(oui?`${par} a verrouillé la réunion.`:`${par} a rouvert la réunion.`,4000);this.peindreVolet(true);}
  r_reaction({nom,e}){const z=$(".reac");if(!z)return;const d=document.createElement("div");d.style.left=10+Math.random()*75+"%";d.innerHTML=`${esc(e)}<small>${esc(nom)}</small>`;z.append(d);setTimeout(()=>d.remove(),3400);}
  r_chat(m){this.messages.push(m);if(this.volet!=="chat"&&m.de!==this.moi.id){this.nonLus++;this.barre();this.son(520);if(m.texte)this.avis(`${m.nom} : ${m.texte.slice(0,80)}`,4000);}else this.peindreVolet();}
  r_sondage({s}){const n=!this.sondages.has(s.id);this.sondages.set(s.id,s);if(n&&!this.moi.animateur){this.volet="sondage";this.barre();}this.peindreVolet();}
  r_plume({id,nom}){this.plume=id;this.plumeNom=nom;const t=$("#notes");if(t){t.readOnly=!!id&&id!==this.moi.id;$("#plume").textContent=!id?"Libre : cliquez pour écrire.":id===this.moi.id?"Vous écrivez.":`${nom} écrit…`;}}
  r_notes({texte}){this.notes=texte;const t=$("#notes");if(t)t.value=texte;}
  r_trait({d}){if(!this.traits.some(o=>o.id===d.id))this.traits.push(d);this.peindreTableau();}
  r_trait_moins({id}){this.traits=this.traits.filter(o=>o.id!==id);this.peindreTableau();}
  r_tableau({l,par}){this.traits=l;this.peindreTableau();this.avis(`${par} a effacé le tableau.`,3000);}
  r_montrer({par}){if(!$(".tblanc"))this.tableau();this.avis(`${par} montre le tableau blanc.`,3000);}
  r_fin({texte}){this.fermer();$("#app").innerHTML=`<div class="prep"><div class="card" style="text-align:center;max-width:480px"><h1>${esc(texte)}</h1><div class="actions" style="justify-content:center">${bouton("confRevenir","Revenir dans la réunion",{code:this.code},"sec")}<a class="btn" href="#/">Accueil</a></div></div></div>`;CONF=null;}

  /* --- liaisons WebRTC : 4 canaux fixes (micro, caméra, écran, son de l'écran), jamais renégociés */
  creerPair(id,appelle){
    const pc=new RTCPeerConnection({iceServers:this.glace,bundlePolicy:"max-bundle"}),p={pc,appelle,cand:[],flux:{m:new MediaStream(),e:new MediaStream()},id,etat:"…"};this.pairs.set(id,p);
    if(appelle){for(const k of["audio","video","video","audio"])pc.addTransceiver(k,{direction:"sendrecv"});this.brancher(p);}
    pc.onicecandidate=e=>{if(e.candidate)this.dire("signal",{a:id,d:{c:e.candidate}});};
    pc.ontrack=e=>{const i=pc.getTransceivers().indexOf(e.transceiver);(i<2?p.flux.m:p.flux.e).addTrack(e.track);if(i===0)this.ecouter(id,e.track);this.vignettes();};
    pc.onconnectionstatechange=()=>{p.etat=pc.connectionState;if(this.pairs.get(id)!==p)return;clearTimeout(p.relance);
      if(p.etat==="connected"){p.essais=0;this.debits();}
      if(["failed","disconnected"].includes(p.etat))p.relance=setTimeout(()=>{if(this.pairs.get(id)===p&&pc.connectionState!=="connected"&&appelle&&(p.essais=(p.essais||0)+1)<6)this.offrir(p,true);},p.etat==="failed"?300:4000);
      this.vignettes();};
    if(appelle)this.offrir(p);
  }
  async offrir(p,relance){try{await p.pc.setLocalDescription(await p.pc.createOffer({iceRestart:!!relance}));this.dire("signal",{a:p.id,d:{s:p.pc.localDescription}});}catch(e){console.warn(e.message);}}
  async r_signal({de,d}){
    const p=this.pairs.get(de);if(!p)return;const pc=p.pc;
    if(d.s){await pc.setRemoteDescription(d.s);
      if(d.s.type==="offer"){for(const t of pc.getTransceivers())t.direction="sendrecv";this.brancher(p);await pc.setLocalDescription(await pc.createAnswer());this.dire("signal",{a:de,d:{s:pc.localDescription}});}
      for(const c of p.cand.splice(0))await pc.addIceCandidate(c).catch(()=>{});}
    else if(d.c){if(pc.remoteDescription)await pc.addIceCandidate(d.c).catch(()=>{});else p.cand.push(d.c);}
  }
  brancher(p){const t=p.pc.getTransceivers();if(t.length<4)return;const {a,v}=this.piste,e=this.ecran,l=[a,v,e?.getVideoTracks()[0]||null,e?.getAudioTracks()[0]||null];t.forEach((x,i)=>x.sender.replaceTrack(l[i]||null).catch(()=>{}));}
  rebrancher(){for(const p of this.pairs.values())this.brancher(p);this.debits();}
  /* plus il y a de monde, moins chaque image envoyée est lourde */
  debits(){const n=this.pairs.size,kb=n<=1?1800:n<=2?1100:n<=4?600:350,red=n<=2?1:n<=4?1.5:2.5;for(const p of this.pairs.values()){const t=p.pc.getTransceivers();for(const[i,b,r]of[[1,kb,red],[2,n<=3?2500:1400,1]]){const s=t[i]?.sender;if(!s?.track)continue;const q=s.getParameters();if(!q.encodings?.length)continue;q.encodings[0].maxBitrate=b*1000;q.encodings[0].scaleResolutionDownBy=r;s.setParameters(q).catch(()=>{});}}}
  oterPair(id){const p=this.pairs.get(id);if(!p)return;clearTimeout(p.relance);p.pc.onconnectionstatechange=p.pc.ontrack=null;p.pc.close();this.pairs.delete(id);this.niveaux.delete(id);$(`[data-son="${id}"]`)?.remove();$(`[data-sonecran="${id}"]`)?.remove();this.debits();}
  ecouter(id,piste){try{this.niveaux.set(id,mesureur(this.ctx,new MediaStream([piste])));}catch(e){}}

  /* --- micro, caméra, écran */
  appliquer(){const {a,v}=this.piste;if(a)a.enabled=this.etat.micro;if(v)v.enabled=this.etat.camera;if(a&&!this.niveaux.has(this.moi?.id)&&this.moi)this.ecouter(this.moi.id,a);if(this.moi)Object.assign(this.moi,this.etat);this.dire("etat",this.etat);}
  async regler(quoi,oui){
    const k=quoi==="micro"?"a":"v";
    if(oui&&(!this.piste[k]||this.piste[k].readyState==="ended")){       // l'appareil n'était pas ouvert : on le demande maintenant
      const f=await medias(garder("mic"),garder("cam")),n=k==="a"?f.getAudioTracks()[0]:f.getVideoTracks()[0];f.getTracks().forEach(t=>t!==n&&t.stop());if(!n)throw new Error(k==="a"?"Aucun micro trouvé.":"Aucune caméra trouvée.");if(this.piste[k])this.flux.removeTrack(this.piste[k]);this.flux.addTrack(n);this.niveaux.delete(this.moi.id);this.rebrancher();}
    this.etat[quoi]=oui;
    if(quoi==="camera"&&!oui&&this.piste.v){this.piste.v.stop();this.flux.removeTrack(this.piste.v);this.rebrancher();}       // le voyant de la caméra s'éteint vraiment
    this.appliquer();this.barre();this.vignettes();
  }
  async partager(){
    if(this.ecran){this.ecran.getTracks().forEach(t=>t.stop());this.ecran=null;}
    else{if(!navigator.mediaDevices?.getDisplayMedia)throw new Error("Ce navigateur ne permet pas de partager l'écran.");try{this.ecran=await navigator.mediaDevices.getDisplayMedia({video:{frameRate:{ideal:12,max:24}},audio:true});}catch(e){if(e.name==="NotAllowedError")return;throw e;}
      const v=this.ecran.getVideoTracks()[0];v.contentHint="detail";v.onended=()=>{if(this.ecran)this.partager();};}
    this.etat.ecran=!!this.ecran;this.rebrancher();this.appliquer();this.barre();this.vignettes();
  }
  async changer(mic,cam){const f=await medias(mic,this.etat.camera?cam:"",this.etat.camera),a=f.getAudioTracks()[0],v=f.getVideoTracks()[0];if(a){this.piste.a?.stop();if(this.piste.a)this.flux.removeTrack(this.piste.a);this.flux.addTrack(a);this.niveaux.delete(this.moi.id);}if(v&&this.etat.camera){this.piste.v?.stop();if(this.piste.v)this.flux.removeTrack(this.piste.v);this.flux.addTrack(v);}else v?.stop();garder("mic",mic);garder("cam",cam);this.rebrancher();this.appliquer();this.vignettes();}
  async enregistrer(){
    if(this.enreg){this.enreg.stop();return;}
    let f;try{f=await navigator.mediaDevices.getDisplayMedia({video:{frameRate:24},audio:true,preferCurrentTab:true,selfBrowserSurface:"include"});}catch(e){return;}
    const d=this.ctx.createMediaStreamDestination();if(f.getAudioTracks().length)this.ctx.createMediaStreamSource(new MediaStream(f.getAudioTracks())).connect(d);else for(const p of this.pairs.values())if(p.flux.m.getAudioTracks().length)this.ctx.createMediaStreamSource(p.flux.m).connect(d);
    if(this.piste.a)this.ctx.createMediaStreamSource(new MediaStream([this.piste.a])).connect(d);
    const type=["video/webm;codecs=vp9,opus","video/webm","video/mp4"].find(t=>MediaRecorder.isTypeSupported(t)),l=[],r=this.enreg=new MediaRecorder(new MediaStream([f.getVideoTracks()[0],...d.stream.getAudioTracks()]),{mimeType:type,videoBitsPerSecond:2500000});
    r.ondataavailable=e=>e.data.size&&l.push(e.data);f.getVideoTracks()[0].onended=()=>r.state!=="inactive"&&r.stop();
    r.onstop=()=>{f.getTracks().forEach(t=>t.stop());this.enreg=null;if(this.etat){this.etat.enregistre=false;this.appliquer();}const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(l,{type}));a.download=`reunion-${this.code}-${isoJour(new Date())}.${type.includes("mp4")?"mp4":"webm"}`;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000);if($(".conf"))this.barre();};
    r.start(2000);this.etat.enregistre=true;this.appliquer();this.barre();this.avis("L'enregistrement est annoncé à tous. Il sera téléchargé sur cet ordinateur à la fin.",6000);
  }

  /* --- affichage */
  dessiner(){
    $("#app").innerHTML=`<div class="conf"><div class="haut"><img src="logo.svg" alt="" width="26"><b>${esc(this.nom)}</b><span class="muted" id="hor"></span><span id="etats"></span><span class="esp"></span><span id="avis" class="muted" role="status"></span>${bouton("confLien","Inviter",{},"sec mini")}</div><div class="milieu"><div class="scene" id="scene"><div class="grand" id="grand"></div><div class="grille-v" id="vigs"></div><div class="reac"></div></div><div class="volet" id="volet" hidden></div></div><div class="bas" id="barre"></div><div id="demandes"></div><div id="sons"></div></div>`;
    this.barre();this.vignettes();this.demandes();this.peindreVolet();
  }
  barre(){
    const z=$("#barre");if(!z)return;const e=this.etat,b=(a,i,t,c="",x="")=>`<button type="button" data-a="${a}" class="${c}" aria-pressed="${c==="actif"}">${ic(i)}${t}${x}</button>`,v=(n,i,t,x="")=>`<button type="button" data-a="confVolet" data-v="${n}" class="${this.volet===n?"actif":""}">${ic(i)}${t}${x}</button>`;
    z.innerHTML=b("confMicro","micro",e.micro?"Micro":"Micro coupé",e.micro?"":"non")+b("confCamera","camera",e.camera?"Caméra":"Caméra coupée",e.camera?"":"non")+b("confEcran","ecran",e.ecran?"Arrêter":"Écran",e.ecran?"actif":"")+b("confMain","main",e.main?"Baisser":"Main",e.main?"actif":"")+b("confReac","reac","Réagir")+v("chat","chat","Tchat",this.nonLus?`<span class="nb rouge">${this.nonLus}</span>`:"")+v("gens","gens","Personnes",`<span class="nb">${this.gens.size}</span>`)+b("confTableau","tableau","Tableau",$(".tblanc")?"actif":"")+v("notes","notes","Notes")+v("sondage","sondage","Sondages")+b("confPlus","plus","Plus",this.enreg?"actif":"")+b("confQuitter","quitter","Quitter","quitter");
  }
  vignettes(){
    const z=$("#vigs");if(!z)return;const l=[...this.gens.values()].sort((a,b)=>(a.id===this.moi.id)-(b.id===this.moi.id));
    for(const g of l){
      const moi=g.id===this.moi.id,p=this.pairs.get(g.id);let v=$(`[data-vig="${g.id}"]`,z);
      if(!v){v=document.createElement("div");v.dataset.vig=g.id;v.innerHTML=`<video autoplay playsinline muted></video><div class="av"><span></span></div><div class="coin"></div><div class="nom"></div><button type="button" class="sec mini menu-v" data-a="confEpingle" data-i="${g.id}">Agrandir</button>`;}
      if(z.children[l.indexOf(g)]!==v)z.insertBefore(v,z.children[l.indexOf(g)]||null);
      const f=moi?this.flux:p?.flux.m,vid=$("video",v),cam=g.camera&&!!f?.getVideoTracks().length;v.className="vig"+(cam?" cam":"")+(moi?" miroir":"")+(v.classList.contains("parle")?" parle":"");
      if(f&&vid.srcObject!==f)vid.srcObject=f;const s=$(".av span",v);s.textContent=inits(g.nom);s.style.background=g.couleur;
      $(".nom",v).innerHTML=`${g.micro?"":'<b title="micro coupé" style="color:#ff8fa5">🔇</b>'}<span>${esc(g.nom)}${moi?" (vous)":""}</span>${g.animateur?" ★":""}`;$(".coin",v).innerHTML=(g.main?"✋":"")+(g.ecran?"🖥️":"");
      const c=!moi&&p&&!["connected"].includes(p.etat);let q=$(".liaison",v);if(c&&!q){q=document.createElement("div");q.className="liaison";v.append(q);}if(q){if(c)q.textContent=p.etat==="failed"?"liaison impossible":"liaison…";else q.remove();}
      if(!moi&&p)for(const[k,fl]of[["son",p.flux.m],["sonecran",p.flux.e]])if(fl.getAudioTracks().length&&!$(`[data-${k}="${g.id}"]`)){const a=document.createElement("audio");a.autoplay=true;a.dataset[k]=g.id;a.srcObject=fl;$("#sons").append(a);a.play?.().catch(()=>{});}
    }
    for(const v of[...z.children])if(!this.gens.has(v.dataset.vig))v.remove();
    const n=l.length;z.style.setProperty("--col",innerWidth<760?(n>2?2:1):n===1?1:n<=4?2:n<=9?3:4);
    const e=l.find(g=>g.ecran&&g.id!==this.moi.id)||l.find(g=>g.ecran),ep=this.gens.get(this.epingle),t=ep||e,gd=$("#grand"),k=t?t.id+(ep?"c":"e"):"";$("#scene").classList.toggle("focus",!!t);
    if(gd.dataset.k!==k){gd.dataset.k=k;gd.innerHTML=t?`<video autoplay playsinline muted></video><div class="qui-e"></div>`:"";}
    if(t){const f=ep?(t.id===this.moi.id?this.flux:this.pairs.get(t.id)?.flux.m):t.id===this.moi.id?this.ecran:this.pairs.get(t.id)?.flux.e,v=$("video",gd);if(f&&v.srcObject!==f)v.srcObject=f;$(".qui-e",gd).innerHTML=`${esc(ep?t.nom:"Écran de "+t.nom)} ${ep?bouton("confEpingle","Réduire",{i:t.id},"sec mini"):""}`;}
    $("#etats").innerHTML=(l.some(g=>g.enregistre)?badge("● enregistrement","ko")+" ":"")+(this.verrou?badge("verrouillée","warn"):"");
    const nb=$('[data-v="gens"] .nb');if(nb)nb.textContent=n;
  }
  battre(){
    if(!this.moi||!$(".conf"))return;const s=Math.floor((Date.now()-this.debut)/1000);$("#hor").textContent=`${s>=3600?Math.floor(s/3600)+":":""}${String(Math.floor(s%3600/60)).padStart(2,"0")}:${String(s%60).padStart(2,"0")}`;
    for(const[id,f]of this.niveaux){const g=this.gens.get(id);$(`[data-vig="${id}"]`)?.classList.toggle("parle",!!g?.micro&&f()>.018);}
  }
  avis(t,ms){const z=$("#avis");if(!z)return;z.textContent=t;clearTimeout(this.avT);if(ms)this.avT=setTimeout(()=>{if($("#avis"))$("#avis").textContent="";},ms);}
  son(f){if(garder("sanssons"))return;try{const o=this.ctx.createOscillator(),g=this.ctx.createGain();o.frequency.value=f;g.gain.setValueAtTime(.05,this.ctx.currentTime);g.gain.exponentialRampToValueAtTime(.0001,this.ctx.currentTime+.25);o.connect(g).connect(this.ctx.destination);o.start();o.stop(this.ctx.currentTime+.26);}catch(e){}}
  demandes(){const z=$("#demandes");if(!z)return;const l=this.attente;z.innerHTML=this.moi.animateur&&l.length?`<div class="demande"><b>${l.length===1?esc(l[0].nom)+" demande à entrer":l.length+" personnes demandent à entrer"}</b>${l.length===1?bouton("confAnime","Accepter",{q:"admettre",i:l[0].id},"mini")+bouton("confAnime","Refuser",{q:"refuser",i:l[0].id},"sec mini"):bouton("confAnime","Tout accepter",{q:"admettre",i:""},"mini")+bouton("confVoirGens","Voir la liste",{},"sec mini")}</div>`:"";if(this.volet==="gens")this.peindreVolet(true);}
  peindreVolet(doux){
    const z=$("#volet");if(!z)return;z.hidden=!this.volet;if(!this.volet)return;const T={chat:"Tchat",gens:"Personnes",notes:"Notes communes",sondage:"Sondages"},an=this.moi.animateur;
    if(z.dataset.v!==this.volet||!z.innerHTML){z.dataset.v=this.volet;z.innerHTML=`<div class="t">${T[this.volet]}<span class="esp"></span>${bouton("confVolet","✕",{v:""},"x")}</div><div class="c" id="vc"></div>`;
      if(this.volet==="chat")z.insertAdjacentHTML("beforeend",`<form class="env" data-a="confChat"><select name="a" id="ca" aria-label="Destinataire"></select><textarea name="texte" rows="2" placeholder="Votre message (Entrée pour envoyer)" aria-label="Message"></textarea><div class="barre" style="margin:0"><button>Envoyer</button><label class="btn sec" style="margin:0">Fichier<input type="file" id="cf" hidden></label></div></form>`);
      if(this.volet==="notes"){$("#vc").innerHTML=`<p class="aide" id="plume"></p><textarea id="notes" style="height:calc(100% - 60px);min-height:200px" aria-label="Notes communes"></textarea>`;$("#notes").value=this.notes;this.r_plume({id:this.plume,nom:this.plumeNom});}
      if(this.volet==="sondage"&&an)z.insertAdjacentHTML("beforeend",`<form class="env" data-a="confSondage"><input name="question" placeholder="Nouvelle question" required aria-label="Question"><textarea name="options" rows="3" placeholder="Une réponse par ligne" required aria-label="Réponses"></textarea><label class="case"><input type="checkbox" name="multi"><span>Plusieurs réponses possibles</span></label><button>Lancer le sondage</button></form>`);}
    const c=$("#vc");
    if(this.volet==="chat"){this.nonLus=0;const o=$("#ca"),v=o.value;o.innerHTML=optsel([...this.gens.values()].filter(g=>g.id!==this.moi.id).map(g=>[g.id,"À "+g.nom+" seulement"]),v,"À tout le monde");if(doux)return;c.innerHTML=this.messages.map(m=>`<div class="msg ${m.prive||m.prive_a?"prive":""}"><small>${esc(m.nom)} · ${jma(m.date).slice(11)}${m.prive?" · message privé":m.prive_a?" · privé, à "+esc(m.prive_a):""}</small>${m.fichier?fichierR(m.fichier):riche(m.texte)}</div>`).join("")||vide("Aucun message.");c.scrollTop=c.scrollHeight;}
    if(this.volet==="gens"){const ouv=$$("details[open]",c).map(x=>x.dataset.g);c.innerHTML=(an?`<div class="barre" style="margin:0 0 6px">${bouton("confAnime","Couper tous les micros",{q:"tous_muets"},"sec mini")}${bouton("confAnime",this.verrou?"Rouvrir":"Verrouiller",{q:"verrou",o:this.verrou?"":"1"},"sec mini")}</div>${this.attente.map(a=>`<div class="pers"><span class="n">${esc(a.nom)} ${badge("attend","warn")}</span>${bouton("confAnime","Accepter",{q:"admettre",i:a.id},"mini")}${bouton("confAnime","Refuser",{q:"refuser",i:a.id},"sec mini")}</div>`).join("")}`:"")+[...this.gens.values()].map(g=>`<div class="pers"><i class="p" style="background:${esc(g.couleur)}"></i><span class="n">${esc(g.nom)}${g.id===this.moi.id?" (vous)":""} ${g.animateur?badge("anime"):""}${g.invite?badge("invité","gris"):""}<br><small class="muted">${g.micro?"micro ouvert":"micro coupé"}, ${g.camera?"caméra active":"sans caméra"}${g.main?", ✋ lève la main":""}</small></span>${an&&g.id!==this.moi.id?`<details data-g="${g.id}" ${ouv.includes(g.id)?"open":""}><summary class="aide">Animer</summary>${g.micro?bouton("confAnime","Couper le micro",{q:"muet",i:g.id},"sec mini"):""}${g.camera?bouton("confAnime","Couper la caméra",{q:"camera",i:g.id},"sec mini"):""}${g.main?bouton("confAnime","Baisser la main",{q:"baisser",i:g.id},"sec mini"):""}${bouton("confAnime",g.animateur?"Retirer l'animation":"Nommer animateur",{q:"animateur",i:g.id},"sec mini")}${bouton("confAnime","Exclure",{q:"exclure",i:g.id,confirmer:`Exclure ${g.nom} ?`},"danger mini")}</details>`:""}</div>`).join("");}
    if(this.volet==="sondage"){if(doux)return;c.innerHTML=[...this.sondages.values()].reverse().map(s=>`<form class="card" style="padding:12px" data-a="confVote" data-i="${s.id}"><b>${esc(s.question)}</b> ${s.ouvert?"":badge("clos","gris")}<p class="aide">${s.votants} vote(s)</p>${s.resultats?resultats(s.options,s.resultats,s.votants):""}${s.ouvert&&!s.mien?s.options.map((o,i)=>`<label class="case"><input type="${s.multi?"checkbox":"radio"}" name="v" value="${i}"><span>${esc(o)}</span></label>`).join("")+'<div class="actions"><button class="mini">Voter</button></div>':s.mien?`<p class="aide">Votre choix : ${s.mien.map(i=>esc(s.options[i])).join(", ")}</p>`:""}${s.ouvert&&an?bouton("confClore","Clore",{i:s.id},"sec mini"):""}</form>`).join("")||vide(an?"Posez une question ci-dessous.":"Aucun sondage.");}
  }
  clavier(e){
    if(!this.moi||/INPUT|TEXTAREA|SELECT/.test(e.target.tagName))return;
    if(e.code==="Space"){e.preventDefault();if(e.type==="keydown"&&!e.repeat&&!this.etat.micro&&this.piste.a){this.presse=true;this.regler("micro",true);}else if(e.type==="keyup"&&this.presse){this.presse=false;this.regler("micro",false);}return;}
    if(e.type!=="keydown"||e.ctrlKey||e.metaKey||e.altKey||e.repeat)return;const k=e.key.toLowerCase();
    if(k==="m")A.confMicro().catch(x=>dire(x.message,1));if(k==="v")A.confCamera().catch(x=>dire(x.message,1));if(k==="h")A.confMain();
  }
  /* --- tableau blanc */
  tableau(){
    const s=$("#scene");if($(".tblanc")){$(".tblanc").remove();this.barre();return;}
    const d=document.createElement("div");d.className="tblanc";const O=[["libre","Crayon"],["ligne","Ligne"],["fleche","Flèche"],["rect","Rectangle"],["rond","Ovale"],["texte","Texte"],["gomme","Gomme"]];
    d.innerHTML=`<div class="o">${O.map(([k,t])=>bouton("tbOutil",t,{o:k},k===this.outil?"":"sec")).join("")}<input type="color" id="tbc" value="${this.coul}" aria-label="Couleur" style="width:44px;padding:2px"><input type="range" id="tbe" min="2" max="24" value="${this.ep}" aria-label="Épaisseur" style="width:90px">${bouton("tbDefaire","Annuler mon trait",{},"sec")}${this.moi.animateur?bouton("tbVider","Tout effacer",{confirmer:"Effacer le tableau pour tout le monde ?"},"sec")+bouton("tbMontrer","Montrer à tous",{},"sec"):""}${bouton("tbImage","Image",{},"sec")}<span class="esp" style="flex:1"></span>${bouton("confTableau","Fermer",{},"sec")}</div><svg viewBox="0 0 1600 900" id="tbs"></svg>`;
    s.append(d);this.peindreTableau();this.barre();const svg=$("#tbs");$("#tbc").oninput=e=>this.coul=e.target.value;$("#tbe").oninput=e=>this.ep=+e.target.value;
    const pt=e=>{const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());return[Math.round(p.x*10)/10,Math.round(p.y*10)/10];};let t=null;
    svg.onpointerdown=async e=>{const p=pt(e);if(this.outil==="gomme"){t={gomme:1};return this.gommer(e);}if(this.outil==="texte"){e.preventDefault();const x=await demander("Texte sur le tableau","Texte","Placer");return this.dire("trait",{d:{id:this.idT(),o:"texte",c:this.coul,w:this.ep,p,x:x.replace(/\n/g," ")}});}svg.setPointerCapture(e.pointerId);t={id:this.idT(),o:this.outil,c:this.coul,w:this.ep,p:this.outil==="libre"?p:[...p,...p]};};
    svg.onpointermove=e=>{if(!t)return;if(t.gomme)return this.gommer(e);const p=pt(e);if(t.o==="libre"){const n=t.p.length;if(Math.hypot(p[0]-t.p[n-2],p[1]-t.p[n-1])>3&&n<5900)t.p.push(...p);}else t.p.splice(2,2,...p);this.peindreTableau(t);};
    svg.onpointerup=()=>{if(t&&!t.gomme){this.traits.push({...t,par:this.moi.id});this.dire("trait",{d:t});this.peindreTableau();}t=null;};
  }
  idT(){return Math.random().toString(36).slice(2,12);}
  gommer(e){const i=document.elementFromPoint(e.clientX,e.clientY)?.dataset?.id;if(i&&i!==this.gommeI){this.gommeI=i;this.dire("trait_moins",{id:i});}}
  peindreTableau(plus){const s=$("#tbs");if(s)s.innerHTML=[...this.traits,...(plus?[plus]:[])].map(dessinTrait).join("");}
  /* --- fin */
  fermer(){this.fini=true;clearInterval(this.minuterie);document.removeEventListener("keydown",this.touche);document.removeEventListener("keyup",this.touche);removeEventListener("pagehide",this.partir);if(this.enreg&&this.enreg.state!=="inactive")this.enreg.stop();this.ws?.close();for(const id of[...this.pairs.keys()])this.oterPair(id);this.flux.getTracks().forEach(t=>t.stop());this.ecran?.getTracks().forEach(t=>t.stop());this.ecran=null;this.moi=null;setTimeout(()=>this.ctx.close().catch(()=>{}),500);}
  quitter(va=true){this.fermer();CONF=null;if(va){location.hash="#/";}}
}
A.confMicro=()=>CONF.regler("micro",!CONF.etat.micro);
A.confCamera=()=>CONF.regler("camera",!CONF.etat.camera);
A.confEcran=()=>CONF.partager();
A.confMain=()=>{CONF.etat.main=!CONF.moi.main;CONF.appliquer();CONF.barre();CONF.vignettes();};
A.confReac=()=>{if($(".choix-r"))return $(".choix-r").remove();const d=document.createElement("div");d.className="choix-r";d.innerHTML=["👍","👏","❤️","😂","😮","🎉","✅","❌"].map(e=>bouton("confEmo",e,{e})).join("");$(".conf").append(d);};
A.confEmo=d=>{CONF.dire("reaction",{e:d.e});$(".choix-r")?.remove();};
A.confVolet=d=>{CONF.volet=CONF.volet===d.v?"":d.v;if(CONF.plume===CONF.moi.id&&CONF.volet!=="notes")CONF.dire("plume_fin");CONF.peindreVolet();CONF.barre();};
A.confVoirGens=()=>{CONF.volet="gens";CONF.peindreVolet();CONF.barre();};
A.confTableau=()=>CONF.tableau();
A.confQuitter=()=>{if(CONF?.moi?.animateur&&CONF.gens.size>1&&!$(".modale"))return modale("Quitter la réunion",`<p>Vous animez cette réunion.</p><div class="actions">${bouton("confQuitter","Quitter, les autres restent")}${bouton("confFin","Terminer pour tous",{},"danger")}${bouton("fermer","Annuler",{},"sec")}</div>`);$(".modale")?.remove();CONF?.quitter();};
A.confFin=()=>{CONF.dire("animer",{quoi:"fin"});$(".modale")?.remove();};
A.confRevenir=d=>{preparer(d.code);};
A.confEpingle=d=>{CONF.epingle=CONF.epingle===d.i?null:d.i;CONF.vignettes();};
A.confAnime=d=>CONF.dire("animer",{quoi:d.q,a:d.i,oui:!!d.o});
A.confLien=()=>modale("Inviter quelqu'un",`<p>Envoyez ce lien. ${CONF.info?.mdp?"La réunion demande un mot de passe.":""}</p><div class="lienr"><code>${esc(lienR(CONF.code))}</code></div><div class="actions">${bouton("copier","Copier le lien",{t:lienR(CONF.code)})}${bouton("fermer","Fermer",{},"sec")}</div>`);
A.confChat=(d,f)=>{if(d.texte.trim())CONF.dire("chat",{texte:d.texte,a:d.a});f.elements.texte.value="";f.elements.texte.focus();};
A.confSondage=(d,f)=>{const o=d.options.split("\n").map(x=>x.trim()).filter(Boolean);if(o.length<2)throw new Error("Donnez au moins deux réponses.");CONF.dire("sondage",{question:d.question,options:o,multi:d.multi});f.reset();};
A.confVote=(d,f)=>{const v=$$("input:checked",f).map(x=>+x.value);if(!v.length)throw new Error("Choisissez une réponse.");CONF.dire("vote",{id:f.dataset.i,v});};
A.confClore=d=>CONF.dire("sondage_clore",{id:d.i});
A.confPlus=async()=>{const l=await navigator.mediaDevices.enumerateDevices(),o=(k,c)=>optsel(l.filter(d=>d.kind===k&&d.deviceId).map((d,i)=>[d.deviceId,d.label||`Appareil ${i+1}`]),c);modale("Réglages",`<form data-a="confReg"><label for="rm">Micro</label><select id="rm" name="mic">${o("audioinput",CONF.piste.a?.getSettings().deviceId)}</select><label for="rc">Caméra</label><select id="rc" name="cam">${o("videoinput",CONF.piste.v?.getSettings().deviceId)}</select><label class="case" style="margin-top:10px"><input type="checkbox" name="sons" ${garder("sanssons")?"":"checked"}><span>Sons d'arrivée et de message</span></label><div class="actions"><button>Appliquer</button>${CONF.moi.animateur&&navigator.mediaDevices.getDisplayMedia&&window.MediaRecorder?bouton("confEnreg",CONF.enreg?"Arrêter l'enregistrement":"Enregistrer la réunion…",{},"sec"):""}${bouton("fermer","Fermer",{},"sec")}</div></form><p class="aide">Clavier : M micro, V caméra, H main, Espace maintenu pour parler. ★ = animateur.</p>`);};
A.confReg=async d=>{garder("sanssons",d.sons?"":"1");$(".modale").remove();await CONF.changer(d.mic,d.cam);};
A.confEnreg=async()=>{$(".modale")?.remove();await CONF.enregistrer();};
A.tbOutil=d=>{CONF.outil=d.o;$$('[data-a="tbOutil"]').forEach(b=>b.className=b.dataset.o===d.o?"":"sec");};
A.tbDefaire=()=>{const o=CONF.traits.filter(x=>x.par===CONF.moi.id).pop();if(o)CONF.dire("trait_moins",{id:o.id});};
A.tbVider=()=>CONF.dire("tableau_vider");A.tbMontrer=()=>CONF.dire("tableau_montrer");
A.tbImage=()=>new Promise((ok,ko)=>{const s=$("#tbs").cloneNode(true);s.setAttribute("xmlns","http://www.w3.org/2000/svg");s.setAttribute("width",1600);s.setAttribute("height",900);const i=new Image();i.onload=()=>{const c=document.createElement("canvas");c.width=1600;c.height=900;const x=c.getContext("2d");x.fillStyle="#0d1830";x.fillRect(0,0,1600,900);x.drawImage(i,0,0);const a=document.createElement("a");a.href=c.toDataURL("image/png");a.download="tableau.png";a.click();ok();};i.onerror=()=>ko(new Error("Image impossible."));i.src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(new XMLSerializer().serializeToString(s));});
document.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey&&e.target.name==="texte"&&e.target.closest('[data-a="confChat"]')){e.preventDefault();e.target.form.requestSubmit();}});
document.addEventListener("focusin",e=>{if(e.target.id==="notes"&&CONF&&CONF.plume!==CONF.moi.id)CONF.dire("plume");});
document.addEventListener("focusout",e=>{if(e.target.id==="notes"&&CONF?.moi&&CONF.plume===CONF.moi.id){CONF.dire("notes",{texte:e.target.value});CONF.dire("plume_fin");}});
let notesT=0;document.addEventListener("input",e=>{if(e.target.id==="notes"&&CONF){CONF.notes=e.target.value;clearTimeout(notesT);notesT=setTimeout(()=>CONF?.dire("notes",{texte:e.target.value}),350);}});
document.addEventListener("change",async e=>{if(e.target.id!=="cf"||!e.target.files[0])return;const f=e.target.files[0];e.target.value="";CONF.avis("Envoi du fichier…");try{const r=await fetch(`/partage?code=${CONF.code}&nom=${encodeURIComponent(f.name)}`,{method:"POST",headers:{"X-Participant":CONF.jeton},body:f});if(!r.ok)throw new Error((await r.json()).erreur);CONF.avis("");}catch(x){dire(x.message,1);}});
