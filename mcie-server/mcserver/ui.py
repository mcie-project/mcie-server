# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : habillage HTML (CSS, JS, composants) — même graphisme que MCIE Mail et que le menu de démarrage de l'ISO."""
import html

from .core import VERSION

CSS = r'''
:root{--bg:#f4f6fb;--card:#fff;--fg:#14202e;--muted:#5d6b7e;--line:#dde3ec;--acc:#2457ff;--acc2:#1a43d6;--acc-fg:#fff;--ok:#127a3d;--ko:#b3261e;--warn:#9a6200;--code:#eef2f8;--side:#0f1b33;--side-fg:#cfd9ee;--side-on:#2457ff}
@media(prefers-color-scheme:dark){:root{--bg:#0b111b;--card:#131b27;--fg:#e6edf7;--muted:#93a1b6;--line:#243044;--acc:#5b82ff;--acc2:#7c9aff;--acc-fg:#fff;--ok:#4cc486;--ko:#ff8a80;--warn:#f0b34a;--code:#0e1621;--side:#0a1220;--side-fg:#b7c4de;--side-on:#2f55d9}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
a{color:var(--acc)}.app{display:flex;min-height:100vh}
aside{flex:0 0 240px;background:var(--side);color:var(--side-fg);padding:16px 10px;position:sticky;top:0;height:100vh;overflow:auto}
aside .logo{font-weight:800;font-size:1.1rem;color:#fff;padding:4px 12px 2px}aside .ver{font-size:.78rem;opacity:.7;padding:0 12px 12px}
aside h6{margin:14px 12px 4px;font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;opacity:.6}
aside a{display:block;padding:7px 12px;border-radius:8px;color:var(--side-fg);text-decoration:none;margin-bottom:1px}
aside a:hover{background:rgba(255,255,255,.08)}aside a.on{background:var(--side-on);color:#fff}
.main{flex:1;min-width:0;padding:22px 26px;max-width:1180px}h1{font-size:1.45rem;margin:0 0 14px}h2{font-size:1.08rem;margin:0 0 10px}h3{font-size:.98rem;margin:14px 0 6px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin-bottom:16px}
label{display:block;font-weight:600;margin:12px 0 4px}.help{color:var(--muted);font-weight:400;font-size:.88rem}p.help{margin:4px 0}
input[type=text],input[type=password],input[type=email],input[type=number],select,textarea{width:100%;padding:9px 11px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg);font:inherit}
input:focus,select:focus,textarea:focus{outline:2px solid var(--acc);outline-offset:1px}textarea{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.9rem}
.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:0 16px}
.chk{display:flex;gap:8px;align-items:flex-start;font-weight:600;margin:10px 0}.chk input{width:auto;margin-top:5px}
button,.btn{display:inline-block;background:var(--acc);color:var(--acc-fg);border:0;border-radius:8px;padding:9px 16px;font:inherit;font-weight:600;cursor:pointer;text-decoration:none;margin:12px 6px 0 0}
button:hover,.btn:hover{background:var(--acc2)}button.sec{background:var(--code);color:var(--fg);border:1px solid var(--line)}button.sec:hover{background:var(--line)}button.danger{background:var(--ko);color:#fff}
button.mini{padding:4px 10px;margin:0;font-size:.85rem}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--muted);font-size:.8rem;text-transform:uppercase;letter-spacing:.04em}
form.inline{display:inline}form.inline button{margin:0}
pre,code{background:var(--code);border-radius:6px}pre{padding:12px;overflow:auto;max-height:460px;font-size:.82rem;white-space:pre-wrap;word-break:break-word}code{padding:1px 5px;word-break:break-all}
.ok{color:var(--ok);font-weight:700}.ko{color:var(--ko);font-weight:700}.warn{color:var(--warn);font-weight:700}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;background:var(--muted)}.dot.ok{background:var(--ok)}.dot.ko{background:var(--ko)}.dot.warn{background:var(--warn)}
.flash{padding:10px 14px;border-radius:8px;margin-bottom:10px;border:1px solid var(--line);background:var(--card);border-left-width:5px}.flash.ok{border-left-color:var(--ok)}.flash.ko{border-left-color:var(--ko)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}.stat{border:1px solid var(--line);border-radius:10px;padding:12px;background:var(--card)}.stat small{color:var(--muted);display:block}.stat b{font-size:1.25rem}
progress{width:100%;height:8px;margin-top:6px;border:0;border-radius:6px;overflow:hidden;appearance:none;-webkit-appearance:none;background:var(--code)}progress::-webkit-progress-bar{background:var(--code)}progress::-webkit-progress-value{background:var(--acc)}progress::-moz-progress-bar{background:var(--acc)}progress.hi::-webkit-progress-value{background:var(--ko)}progress.hi::-moz-progress-bar{background:var(--ko)}.lo{margin:14px 10px 0}
.steps{list-style:none;padding:0;margin:0}.steps li{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid var(--line);align-items:flex-start}.steps li:last-child{border:0}
.badge{display:inline-block;padding:1px 8px;border-radius:99px;font-size:.78rem;font-weight:700;border:1px solid var(--line);background:var(--code)}
.login{max-width:400px;margin:10vh auto}.login .card{padding:26px}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}.tabs a{padding:6px 12px;border-radius:99px;border:1px solid var(--line);text-decoration:none;color:var(--fg)}.tabs a.on{background:var(--acc);color:var(--acc-fg);border-color:var(--acc)}
.top{display:none}
.attente{display:flex;gap:14px;align-items:center;justify-content:space-between;flex-wrap:wrap;background:var(--card);border:1px solid var(--acc);border-radius:10px;padding:10px 14px;margin:0 0 14px}.attente button{margin:0}
.fichier{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.fichier input[type=file]{position:absolute;width:1px;height:1px;opacity:0;overflow:hidden}
.fichier .btn{margin:0;background:var(--code);color:var(--fg);border:1px solid var(--line)}.fichier .btn:hover{background:var(--line)}
.fichier input[type=file]:focus-visible+.btn{outline:2px solid var(--acc);outline-offset:1px}.fichier .nom{color:var(--muted);font-size:.9rem;word-break:break-all}
.mdp{position:relative;display:block}.mdp input{padding-right:46px!important}
.oeil{position:absolute;right:4px;top:50%;transform:translateY(-50%);margin:0;padding:6px 8px;background:transparent;color:var(--muted);border:0;border-radius:6px;line-height:0;cursor:pointer}
.oeil:hover{background:var(--code);color:var(--fg)}.oeil:focus-visible{outline:2px solid var(--acc)}.oeil svg{width:20px;height:20px}.oeil .barre{display:none}.oeil[aria-pressed=true] .barre{display:inline}
.accord{font-size:.88rem;margin:6px 0 0}.accord:empty{display:none}.accord.ok{color:var(--ok)}.accord.ko{color:var(--ko)}
.inl{display:inline-block}.gauche{text-align:left;margin-top:8px}.w40{width:40%}pre.hpre{max-height:640px}.retour{border-color:#ffc35a;background:rgba(255,195,90,.1)}aside a.off{opacity:.45}
.mods{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:14px}.mod{display:flex;flex-direction:column;background:rgba(8,18,38,.85);border:1px solid rgba(0,212,255,.18);border-radius:12px;padding:14px}
.mod h3{margin:0 0 4px;color:#fff;font-size:1rem}.mod p{margin:4px 0;color:var(--muted);font-size:.88rem;flex:1}.mod .ns{font-size:.76rem;color:#6f89b3}.mod.on{border-top:2px solid var(--ok)}
.mod .pied-mod{display:flex;gap:8px;align-items:center;justify-content:space-between;margin-top:8px}.mod form{margin:0}
.lien-mod{float:right;font-size:.85rem}.tbl td form{margin:0}.tbl td.act{white-space:nowrap;text-align:right}.qr svg{width:220px;height:220px;background:#fff;padding:8px;border-radius:8px}
details.ajout{margin-top:12px}details.ajout summary{cursor:pointer;color:var(--cyan);font-weight:600}
.premier-acces{border:1px solid rgba(255,195,90,.55);background:rgba(255,195,90,.08);border-radius:10px;padding:10px 14px;margin:0 0 14px}.premier-acces b{color:#ffc35a}.premier-acces table{width:auto;margin:6px 0}.premier-acces td{border:0;padding:2px 14px 2px 0}.premier-acces p{margin:4px 0 0;font-size:.85rem;color:var(--muted)}
.premiere{max-width:520px;margin:7vh auto}.premiere .card{padding:26px}.premiere .choix{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.premiere .ou{border-top:1px solid var(--line);margin-top:18px;padding-top:12px}
@media(max-width:900px){.card{overflow-x:auto}table{min-width:560px}.app{flex-direction:column}aside{flex:none;height:auto;position:static;display:flex;flex-wrap:wrap;gap:2px;padding:8px}aside h6{display:none}aside .ver{display:none}.main{padding:14px}}

/* ===== Thème « high-tech » MCIE Server (même graphisme que l'ISO) ===== */
:root{--bg:#060c18;--card:rgba(12,22,44,.88);--fg:#e4eeff;--muted:#8ea5c9;--line:#1b3156;--acc:#1f6bff;--acc2:#00b8e6;--acc-fg:#fff;--cyan:#00d4ff;--rouge:#d70a53;
--ok:#3ddc97;--ko:#ff5c7a;--warn:#ffc35a;--code:#0a1428;--side:rgba(4,9,20,.94);--side-fg:#b9cbe8;--side-on:#1f6bff}
html{background:#060c18}body{min-height:100vh}
body{background:
 radial-gradient(1200px 700px at 78% -10%,rgba(31,107,255,.28),transparent 60%),
 radial-gradient(900px 600px at -10% 110%,rgba(0,212,255,.12),transparent 60%),
 url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='240' height='240'%3E%3Cg fill='none' stroke='%2300d4ff' stroke-opacity='.10'%3E%3Cpath d='M0 40h80l20 20h60M120 0v40l40 40v60M240 160h-60l-20 20v60M40 240v-80l30-30h50'/%3E%3Ccircle cx='160' cy='60' r='3'/%3E%3Ccircle cx='160' cy='140' r='3'/%3E%3Ccircle cx='120' cy='130' r='3'/%3E%3Ccircle cx='180' cy='160' r='3'/%3E%3C/g%3E%3C/svg%3E"),
 linear-gradient(rgba(31,107,255,.06) 1px,transparent 1px) 0 0/32px 32px,
 linear-gradient(90deg,rgba(31,107,255,.06) 1px,transparent 1px) 0 0/32px 32px,#060c18;background-attachment:fixed;color:var(--fg)}
a{color:var(--cyan)}
aside{border-right:1px solid rgba(0,212,255,.18);box-shadow:4px 0 30px rgba(0,0,0,.35)}
.marque{display:flex;gap:10px;align-items:center;padding:4px 8px 6px}.marque svg{flex:0 0 46px;width:46px;height:46px;filter:drop-shadow(0 0 6px rgba(0,212,255,.55))}
.marque b{display:block;color:#fff;font-size:1.05rem;line-height:1.15;letter-spacing:.01em}.marque small{display:block;color:#8fd6ff;font-size:.74rem;margin-top:2px}
.deb{margin:2px 10px 10px;padding:4px 10px;border-radius:8px;background:rgba(215,10,83,.12);border:1px solid rgba(215,10,83,.45);color:#ff9fbf;font-size:.74rem}
.deb b{color:#ff3d7f;font-size:.9rem;margin-right:4px}
aside h6{color:#5fd8ff;opacity:.75}
aside a{border-left:3px solid transparent}aside a:hover{background:rgba(0,212,255,.08);color:#fff}
aside a.on{background:linear-gradient(90deg,rgba(31,107,255,.9),rgba(0,184,230,.55));border-left-color:var(--cyan);box-shadow:0 0 14px rgba(0,212,255,.35)}
.pile{margin:16px 10px 4px;font-size:.7rem;color:#6f89b3;line-height:1.5}
h1{font-size:1.5rem;margin:0 0 18px;padding-bottom:8px;border-bottom:1px solid transparent;border-image:linear-gradient(90deg,var(--cyan),rgba(31,107,255,.4),transparent) 1}
h2{color:#fff}h2::before{content:"";display:inline-block;width:8px;height:8px;margin:0 9px 2px 0;transform:rotate(45deg);background:var(--cyan);box-shadow:0 0 8px var(--cyan)}
.card{background:var(--card);border:1px solid rgba(0,212,255,.16);box-shadow:0 10px 30px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.03);backdrop-filter:blur(4px)}
input[type=text],input[type=password],input[type=email],input[type=number],select,textarea{background:rgba(4,10,22,.75);border-color:#24406b;color:var(--fg)}
input:focus,select:focus,textarea:focus{outline:2px solid var(--cyan);box-shadow:0 0 12px rgba(0,212,255,.35)}
button,.btn{background:linear-gradient(135deg,#1f6bff,#00a8e0);box-shadow:0 4px 16px rgba(31,107,255,.35)}button:hover,.btn:hover{background:linear-gradient(135deg,#3a80ff,#19c4f5)}
button.sec{background:rgba(10,20,40,.8);color:var(--fg);border:1px solid #2a4a7a;box-shadow:none}button.sec:hover{background:#13264a}
button.danger{background:linear-gradient(135deg,#d70a53,#ff3d7f)}
.oeil,.oeil:hover{background:transparent;box-shadow:none}.oeil:hover{background:rgba(0,212,255,.12)!important;color:#fff}
th{color:#6fcff5}td,th{border-bottom-color:#17294a}
.stat{background:rgba(8,18,38,.85);border:1px solid rgba(0,212,255,.18);border-top:2px solid var(--cyan)}.stat b{color:#fff}
.flash{background:var(--card)}.badge{background:rgba(0,212,255,.1);border-color:rgba(0,212,255,.35);color:#bfefff}
pre,code{background:#050b18;border:1px solid #142a4d}
.attente{background:rgba(31,107,255,.12);border-color:var(--cyan)}
.tabs a{border-color:#24406b}.tabs a.on{background:linear-gradient(135deg,#1f6bff,#00a8e0);border-color:transparent}
.dot.ok{box-shadow:0 0 8px var(--ok)}.dot.ko{box-shadow:0 0 8px var(--ko)}
/* écrans d'accueil (connexion, première connexion) */
.accueil{max-width:520px;margin:6vh auto 3vh;padding:0 14px}.accueil .card{padding:26px 28px;border-color:rgba(0,212,255,.35);box-shadow:0 0 40px rgba(0,212,255,.12),0 20px 50px rgba(0,0,0,.5)}
.entete{display:flex;align-items:center;gap:14px;margin-bottom:18px}.entete svg{width:72px;height:72px;flex:0 0 72px;filter:drop-shadow(0 0 10px rgba(0,212,255,.6))}
.entete .t{font-size:1.55rem;font-weight:800;color:#fff;line-height:1.1}.entete .s{color:#8fd6ff;font-size:.85rem;margin-top:4px}
.entete .d{margin-left:auto;text-align:right;color:#ff3d7f;font-weight:800;font-size:1.25rem;line-height:1}.entete .d small{display:block;color:#ff9fbf;font-weight:400;font-size:.72rem;margin-top:4px}
.trait{height:1px;background:linear-gradient(90deg,var(--cyan),rgba(31,107,255,.3),transparent);margin:0 0 14px}
.pastilles{display:flex;flex-wrap:wrap;gap:6px;justify-content:center;margin:16px auto 0;max-width:620px}
.pastilles span{padding:3px 11px;border-radius:99px;border:1px solid rgba(0,212,255,.45);background:rgba(6,20,44,.8);color:#cdeeff;font-size:.76rem;font-weight:600}
.pied{text-align:center;color:#6f89b3;font-size:.78rem;margin-top:10px}
'''

JS = r'''
document.addEventListener('submit',function(e){var m=e.target.getAttribute('data-confirm');if(m&&!window.confirm(m)){e.preventDefault();}});
var T=document.querySelector('[data-presets]');
if(T){var P=JSON.parse(T.getAttribute('data-presets'));T.addEventListener('change',function(){var p=P[T.value];if(!p)return;
 for(var k in p){var el=document.querySelector('[name="'+k+'"]');if(el&&(!el.value||el.getAttribute('data-auto')==='1')){el.value=p[k];el.setAttribute('data-auto','1');}}});}
var J=document.querySelector('[data-job]');
if(J){var nom=J.getAttribute('data-job');var out=document.getElementById('joblog');var st=document.getElementById('jobstate');
 function tick(){fetch('/api/job?nom='+encodeURIComponent(nom),{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(j){
  if(j.log!==undefined){out.textContent=j.log||'(vide)';out.scrollTop=out.scrollHeight;}st.textContent=j.etat||'';
  if(j.etat==='en cours'){setTimeout(tick,1500);}}).catch(function(){setTimeout(tick,4000)});}
 tick();}
var C=document.querySelector('[data-countdown]');
if(C){var fin=parseInt(C.getAttribute('data-countdown'),10);setInterval(function(){var r=Math.max(0,Math.round(fin-Date.now()/1000));C.textContent=r+' s';},500);}
document.querySelectorAll('.fichier input[type=file]').forEach(function(i){i.addEventListener('change',function(){
 var n=i.parentNode.querySelector('.nom');if(n){n.textContent=i.files.length?i.files[0].name:'aucun fichier choisi';}});});
// Petit œil : afficher / masquer chaque mot de passe
var OEIL='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/><path class="barre" d="M3 3l18 18"/></svg>';
document.querySelectorAll('input[type=password]').forEach(function(i){
 var w=document.createElement('span');w.className='mdp';i.parentNode.insertBefore(w,i);w.appendChild(i);
 var b=document.createElement('button');b.type='button';b.className='oeil';b.innerHTML=OEIL;b.setAttribute('aria-pressed','false');
 b.setAttribute('aria-label','Afficher le mot de passe');b.title='Afficher le mot de passe';w.appendChild(b);
 b.addEventListener('click',function(){var v=i.type==='password';i.type=v?'text':'password';b.setAttribute('aria-pressed',v?'true':'false');
  var t=v?'Masquer le mot de passe':'Afficher le mot de passe';b.setAttribute('aria-label',t);b.title=t;i.focus();});
 if(i.form){i.form.addEventListener('submit',function(){i.type='password';});}});
// Confirmation : les deux saisies sont-elles identiques ?
document.querySelectorAll('[data-repete]').forEach(function(c){var o=document.getElementById(c.getAttribute('data-repete'));if(!o)return;
 var m=document.createElement('p');m.className='accord';m.setAttribute('aria-live','polite');(c.closest('.f')||c.parentNode).appendChild(m);
 function maj(){if(!c.value){m.textContent='';m.className='accord';c.setCustomValidity('');return;}
  var ok=c.value===o.value;m.textContent=ok?'✓ Les deux mots de passe sont identiques.':'✗ Les deux mots de passe sont différents.';
  m.className='accord '+(ok?'ok':'ko');c.setCustomValidity(ok?'':'Les deux mots de passe sont différents.');}
 c.addEventListener('input',maj);o.addEventListener('input',maj);});
document.querySelectorAll('[data-longueur]').forEach(function(i){var n=parseInt(i.getAttribute('data-longueur'),10);
 var m=document.createElement('p');m.className='accord';(i.closest('.f')||i.parentNode).appendChild(m);
 i.addEventListener('input',function(){var l=i.value.length;if(!l){m.textContent='';m.className='accord';return;}
  m.textContent=l>=n?'✓ '+l+' caractères':'✗ '+l+' caractère'+(l>1?'s':'')+' sur '+n+' minimum';m.className='accord '+(l>=n?'ok':'ko');});});
var A=document.querySelector('[data-autorefresh]');if(A){setTimeout(function(){location.reload();},parseInt(A.getAttribute('data-autorefresh'),10)*1000);}
'''

EMBLEME = ('<svg viewBox="0 0 100 100" aria-hidden="true"><polygon points="50,4 90,27 90,73 50,96 10,73 10,27" fill="#07142b" stroke="#00d4ff" stroke-width="5"/>'
           '<polygon points="50,14 81,32 81,68 50,86 19,68 19,32" fill="none" stroke="#5a78ff" stroke-opacity=".7" stroke-width="2"/>'
           '<rect x="28" y="27" width="44" height="12" rx="3" fill="none" stroke="#fff" stroke-width="3.5"/>'
           '<rect x="28" y="43" width="44" height="12" rx="3" fill="none" stroke="#fff" stroke-width="3.5"/>'
           '<rect x="28" y="59" width="30" height="12" rx="3" fill="none" stroke="#fff" stroke-width="3.5"/>'
           '<circle cx="35" cy="33" r="2.2" fill="#00d4ff"/><circle cx="35" cy="49" r="2.2" fill="#00d4ff"/><circle cx="35" cy="65" r="2.2" fill="#00d4ff"/>'
           '<path d="M45 33h20M45 49h20" stroke="#8fd6ff" stroke-width="2.5" stroke-linecap="round"/>'
           '<path d="M61 57 h18 v9 l-9 9 l-9-9 z" fill="#d70a53" stroke="#fff" stroke-width="2"/>'
           '<path d="M65 64 l3.5 3.5 l6-7" fill="none" stroke="#fff" stroke-width="2.2"/></svg>')
PILE = ['Samba', 'nftables', 'dnsmasq', 'WireGuard', 'Apache', 'restic']


def entete():
    """En-tête des écrans d'accueil : même graphisme que le menu de démarrage de l'ISO."""
    return ('<div class="entete">%s<div><div class="t">MCIE Server</div><div class="s">version %s · serveur d\'infrastructure</div></div>'
            '<div class="d">debian<small>13 « trixie »</small></div></div><div class="trait"></div>') % (EMBLEME, VERSION)


def pied():
    return ('<div class="pastilles">%s</div><div class="pied">Administration web · Debian 13 · MARTINS CIE</div>'
            % ''.join('<span>%s</span>' % p for p in PILE))


MENU = [
    ('Pilotage', [('/', 'Tableau de bord'), ('/assistant', 'Assistant de démarrage'), ('/diagnostic', 'Diagnostic'), ('/centre', 'Centre logiciel')]),
    ('Système', [('/serveur', 'Réglages du serveur'), ('/reseau', 'Réseau'), ('/certificats', 'Certificats'), ('/services', 'Services'),
                 ('/stockage', 'Stockage et disques'), ('/ssh', 'SSH')]),
    ('Annuaire et fichiers', [('/utilisateurs', 'Utilisateurs et groupes'), ('/m/annuaire', 'Fournisseur de comptes'), ('/m/partages', 'Dossiers partagés')]),
    ('Réseau et sécurité', [('/m/parefeu', 'Pare-feu et passerelle'), ('/m/dhcpdns', 'DNS et DHCP'), ('/m/vpn', 'VPN'), ('/m/proxy', 'Proxy web et filtrage'),
                            ('/m/ips', 'Détection d\'intrusion'), ('/m/bouclier', 'Bouclier anti-menaces'), ('/m/fail2ban', 'fail2ban')]),
    ('Serveurs web et bases', [('/m/web', 'Apache (sites et proxy)'), ('/m/nginx', 'Nginx'), ('/m/tomcat', 'Tomcat (Java)'), ('/m/php', 'PHP 7.4 à 8.5'),
                               ('/m/bdd', 'MariaDB 11.8 et PostgreSQL'), ('/m/mariadb10', 'MariaDB 10.11'), ('/m/phpmyadmin', 'phpMyAdmin')]),
    ('Services', [('/m/ftp', 'FTP'), ('/m/ntp', 'Heure réseau (NTP)'),
                  ('/m/impression', 'Impression'), ('/m/chat', 'Messagerie instantanée'), ('/m/conteneurs', 'Conteneurs'), ('/m/messagerie', 'Messagerie (MCIE Mail)')]),
    ('Applications MCIE', [('/m/mcie_itsm', 'MCIE ITSM'), ('/m/mcie_supervision', 'MCIE Supervision'), ('/m/mcie_kanban', 'MCIE Kanban'),
                           ('/m/mcie_visio', 'MCIE Visio'), ('/m/mcie_cloud', 'MCIE Cloud')]),
    ('Autres applications', [('/m/glpi', 'GLPI'), ('/m/ocs', 'OCS Inventory'), ('/m/zabbix', 'Zabbix'), ('/m/kanboard', 'Kanboard'),
                      ('/m/nextcloud', 'Nextcloud Hub')]),
    ('Exploitation', [('/m/sauvegarde', 'Sauvegarde'), ('/m/antivirus', 'Antivirus'), ('/m/onduleur', 'Onduleur'), ('/m/snmp', 'SNMP'),
                      ('/m/supervision', 'Statistiques'), ('/mises-a-jour', 'Mises à jour'), ('/journaux', 'Journaux'), ('/appliquer', 'Appliquer')]),
    ('Administration', [('/securite', 'Comptes admin et 2FA'), ('/audit', 'Journal d\'audit')]),
    ('Aide', [('/documentation', 'Documentation et guides'), ('/mise-a-jour', 'Mise à jour (GitHub)')]),
]


def e(x):
    return html.escape(str(x if x is not None else ''), quote=True)


def page(titre, corps, actif, sess, flash=(), en_attente=False, retour=None, inactifs=()):
    fl = ''.join('<div class="flash %s">%s</div>' % ('ok' if ok else 'ko', e(t)) for ok, t in flash)
    if en_attente:
        fl += ('<div class="attente"><span>Des réglages ont changé depuis la dernière application.</span>'
               '<form method="post" action="/appliquer" data-confirm="Écrire la configuration et redémarrer les services ?">'
               '<input type="hidden" name="csrf" value="%s"><button>Appliquer maintenant</button></form></div>') % e(sess['csrf'])
    if retour:
        fl += ('<div class="attente retour"><span>Réseau ou pare-feu modifié : <b>gardez-vous ces réglages ?</b> Sans réponse, retour automatique '
               'à l\'état précédent dans <b data-countdown="%d">…</b>.</span><span><form method="post" action="/appliquer" class="inline">'
               '<input type="hidden" name="csrf" value="%s"><input type="hidden" name="do" value="confirmer"><button>Garder ces réglages</button></form> '
               '<form method="post" action="/appliquer" class="inline"><input type="hidden" name="csrf" value="%s"><input type="hidden" name="do" value="annuler">'
               '<button class="sec">Revenir en arrière</button></form></span></div>') % (int(retour['fin']), e(sess['csrf']), e(sess['csrf']))
    nav = ('<div class="marque">%s<div><b>MCIE Server</b><small>version %s</small></div></div>'
           '<div class="deb"><b>debian</b>13 « trixie »</div>') % (EMBLEME, VERSION)
    for groupe, items in MENU:
        nav += '<h6>%s</h6>' % e(groupe) + ''.join('<a href="%s"%s>%s</a>' % (
            u, ' class="on"' if u == actif else (' class="off"' if u[3:] in inactifs else ''), e(n)) for u, n in items)
    nav += '<div class="pile">%s</div>' % ' · '.join(PILE)
    nav += '<form method="post" action="/logout"><input type="hidden" name="csrf" value="%s"><button class="sec lo">Déconnexion (%s)</button></form>' % (e(sess['csrf']), e(sess.get('user', '')))
    return ('<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s · MCIE Server</title><link rel="stylesheet" href="/static/app.css"></head><body><div class="app"><aside>%s</aside>'
            '<div class="main"><h1>%s</h1>%s%s</div></div><script src="/static/app.js"></script></body></html>' % (e(titre), nav, e(titre), fl, corps))


def page_login(msg='', code=False, defaut=False):
    # Tant que le compte admin a le mot de passe initial, la page de connexion affiche les identifiants à utiliser.
    info = ('<div class="premier-acces"><b>Premier accès</b><table><tr><td>Identifiant</td><td><code>admin</code></td></tr>'
            '<tr><td>Mot de passe</td><td><code>admin</code></td></tr></table>'
            '<p>Dès la connexion, vous devrez choisir votre propre mot de passe (12 caractères minimum).</p></div>') if defaut else ''
    f = ('<div class="f"><label for="user">Identifiant</label><input type="text" id="user" name="user" autocomplete="username" autofocus></div>'
         '<div class="f"><label for="mdp">Mot de passe</label><input type="password" id="mdp" name="mdp" autocomplete="current-password"></div>'
         '<div class="f"><label for="code">Code à 6 chiffres <span class="help">— si la double authentification est activée</span></label>'
         '<input type="text" id="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="8"></div>')
    return ('<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Connexion · MCIE Server</title>'
            '<link rel="stylesheet" href="/static/app.css"></head><body><div class="accueil"><div class="card">%s%s%s<form method="post" action="/login">%s<button>Se connecter</button></form><p class="help">Version %s · portail d\'administration</p></div>%s</div><script src="/static/app.js"></script></body></html>'
            % (entete(), '<div class="flash ko">%s</div>' % e(msg) if msg else '', info, f, VERSION, pied()))


def page_premiere(sess, msg=''):
    """Première connexion : choisir un nouveau mot de passe (deux champs, petit œil) ou garder celui de l'installation."""
    jeton = '<input type="hidden" name="csrf" value="%s">' % e(sess['csrf'])
    changer = ('<form method="post" action="/premiere-connexion">%s<input type="hidden" name="do" value="changer">'
               '<div class="f"><label for="nouveau">Nouveau mot de passe <span class="help">— 12 caractères minimum</span></label>'
               '<input type="password" id="nouveau" name="nouveau" autocomplete="new-password" minlength="12" required autofocus data-longueur="12"></div>'
               '<div class="f"><label for="confirm">Répétez le nouveau mot de passe</label>'
               '<input type="password" id="confirm" name="confirm" autocomplete="new-password" minlength="12" required data-repete="nouveau"></div>'
               '<div class="choix"><button>Changer le mot de passe</button></div></form>') % jeton
    if sess.get('defaut'):
        garder = ('<p class="help ou">Le mot de passe initial « admin » est connu de tous : il doit être remplacé avant d\'utiliser '
                  'l\'administration.</p>')
    else:
        garder = ('<form method="post" action="/premiere-connexion" class="ou">%s<input type="hidden" name="do" value="garder">'
              '<p class="help">Vous préférez garder le mot de passe choisi pendant l\'installation ? Vous pourrez le changer plus tard dans '
              '« Administration › Comptes admin et 2FA ».</p><button class="sec">Garder le mot de passe actuel</button></form>') % jeton
    intro = ('Vous êtes connecté avec le compte <b>%s</b> et le <b>mot de passe initial « admin »</b>. Pour la sécurité du serveur, '
             'choisissez maintenant votre propre mot de passe.' if sess.get('defaut') else
             'C\'est votre première connexion avec le compte <b>%s</b>. Nous vous conseillons de choisir maintenant un mot de passe '
             'personnel, connu de vous seul.') % e(sess.get('user', ''))
    return ('<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Première connexion · MCIE Server</title><link rel="stylesheet" href="/static/app.css"></head><body>'
            '<div class="accueil premiere"><div class="card">%s<h2>Bienvenue : première connexion</h2>'
            '<p>%s</p><p class="help">Cliquez sur l\'œil pour voir ce que vous tapez.</p>%s%s%s</div>'
            '%s</div><script src="/static/app.js"></script></body></html>') % (
        entete(), intro, '<div class="flash ko">%s</div>' % e(msg) if msg else '', changer, garder, pied())


# ------------------------------------------------------------------ composants
def champ(nom, lib, val='', typ='text', aide='', ph='', **kw):
    extra = ''.join(' %s="%s"' % (k.replace('_', '-'), e(v)) for k, v in kw.items())
    return '<div class="f"><label for="%s">%s%s</label><input type="%s" id="%s" name="%s" value="%s" placeholder="%s"%s></div>' % (
        nom, e(lib), ' <span class="help">— %s</span>' % e(aide) if aide else '', typ, nom, nom, e(val), e(ph), extra)


def zone(nom, lib, val='', lignes=4, aide=''):
    return '<div class="f"><label for="%s">%s%s</label><textarea id="%s" name="%s" rows="%d">%s</textarea></div>' % (
        nom, e(lib), ' <span class="help">— %s</span>' % e(aide) if aide else '', nom, nom, lignes, e(val))


def liste(nom, lib, options, val, aide=''):
    o = ''.join('<option value="%s"%s>%s</option>' % (e(k), ' selected' if k == val else '', e(v)) for k, v in options)
    return '<div class="f"><label for="%s">%s%s</label><select id="%s" name="%s">%s</select></div>' % (nom, e(lib), ' <span class="help">— %s</span>' % e(aide) if aide else '', nom, nom, o)


def case(nom, lib, val, aide=''):
    return '<label class="chk"><input type="checkbox" name="%s" value="1"%s><span>%s%s</span></label>' % (
        nom, ' checked' if val else '', e(lib), '<br><span class="help">%s</span>' % e(aide) if aide else '')


def form(action, sess, corps, bouton='Enregistrer', confirm='', cls='', inline=False, fichiers=False):
    return '<form method="post" action="%s"%s%s%s><input type="hidden" name="csrf" value="%s">%s<button class="%s">%s</button></form>' % (
        action, ' class="inline"' if inline else '', ' data-confirm="%s"' % e(confirm) if confirm else '',
        ' enctype="multipart/form-data"' if fichiers else '', e(sess['csrf']), corps, cls, e(bouton))


def fichier(nom, lib, accept='', aide='', actuel=''):
    """Champ d'envoi de fichier avec un bouton « Parcourir… » (le formulaire doit avoir fichiers=True)."""
    return ('<div class="f"><label for="%s">%s%s</label><div class="fichier"><input type="file" id="%s" name="%s"%s>'
            '<label class="btn" for="%s">Parcourir…</label><span class="nom">%s</span></div></div>') % (
        nom, e(lib), ' <span class="help">— %s</span>' % e(aide) if aide else '', nom, nom, ' accept="%s"' % e(accept) if accept else '', nom,
        e('actuel : ' + actuel if actuel else 'aucun fichier choisi'))


def cache(**kv):
    return ''.join('<input type="hidden" name="%s" value="%s">' % (e(k), e(v)) for k, v in kv.items())


def bouton_action(action, sess, bouton, confirm='', cls='sec mini', **kv):
    return form(action, sess, cache(**kv), bouton, confirm, cls, inline=True)


def pastille(statut):
    return '<span class="dot %s"></span>' % statut


def jauge(pct):
    return '<progress class="%s" value="%d" max="100"></progress>' % ('hi' if pct >= 85 else '', max(0, min(pct, 100)))
