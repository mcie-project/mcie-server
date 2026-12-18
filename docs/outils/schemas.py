# -*- coding: utf-8 -*-
"""Schémas SVG des guides MCIE Server (docs/images/*.svg)."""
import html
import os

ICI = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ICI, '..', 'images')
NAVY, BLEU, TEAL, ORANGE, GRIS, CYAN = '#1F3A5F', '#2F6FB0', '#0E7C86', '#D9731A', '#5F6B7A', '#00A8D6'
VERT, ROUGE, BLEU2, ORANGE2 = '#1E8E4E', '#C0392B', '#2F6FB0', '#D9731A'


def svg(w, h, corps, titre):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" font-family="Inter, DejaVu Sans, Arial, sans-serif">'
            '<title>%s</title><rect width="100%%" height="100%%" fill="#ffffff"/>'
            '<defs><marker id="f" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M0 0L10 5L0 10z" fill="%s"/></marker></defs>%s</svg>') % (w, h, w, h, html.escape(titre), GRIS, corps)


def boite(x, y, w, h, titre, lignes=(), coul=NAVY, fond='#F4F6F9', taille=15):
    s = '<rect x="%d" y="%d" width="%d" height="%d" rx="10" fill="%s" stroke="%s" stroke-width="2"/>' % (x, y, w, h, fond, coul)
    s += '<rect x="%d" y="%d" width="%d" height="30" rx="10" fill="%s"/><rect x="%d" y="%d" width="%d" height="12" fill="%s"/>' % (x, y, w, coul, x, y + 18, w, coul)
    s += '<text x="%d" y="%d" fill="#fff" font-size="%d" font-weight="700" text-anchor="middle">%s</text>' % (x + w / 2, y + 21, taille, html.escape(titre))
    for i, l in enumerate(lignes):
        s += '<text x="%d" y="%d" fill="#1D2430" font-size="12.5" text-anchor="middle">%s</text>' % (x + w / 2, y + 50 + i * 18, html.escape(l))
    return s


def fleche(x1, y1, x2, y2, lib='', coul=GRIS):
    s = '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="2" marker-end="url(#f)"/>' % (x1, y1, x2, y2, coul)
    if lib:
        s += '<text x="%d" y="%d" fill="%s" font-size="12" text-anchor="middle">%s</text>' % ((x1 + x2) / 2, (y1 + y2) / 2 - 6, GRIS, html.escape(lib))
    return s


def architecture():
    c = boite(330, 20, 340, 92, 'Navigateur (zone verte, VPN)', ['https://serveur.inframcie.fr:10990', 'admin + double authentification'], BLEU)
    c += fleche(500, 112, 500, 150, 'HTTPS')
    c += boite(240, 150, 520, 110, 'Portail MCIE Server (mcie-server-admin)', ['Python 3 · config.json · génération → vérification → application',
                                                                            'retour arrière automatique (réseau, pare-feu) · audit · alertes'], NAVY)
    mods = [('Annuaire', ['Samba · AD DC', 'LDAP Synology']), ('Fichiers', ['Samba SMB', 'corbeille']), ('Réseau', ['nftables · NAT', 'dnsmasq']),
            ('VPN', ['WireGuard', 'OpenVPN']), ('Web', ['Apache · PHP', 'Let\'s Encrypt']), ('Bases', ['MariaDB', 'PostgreSQL']),
            ('Sécurité', ['fail2ban · Suricata', 'bouclier · ClamAV']), ('Exploitation', ['restic · NUT', 'SNMP · vnStat'])]
    for i, (t, l) in enumerate(mods):
        x = 20 + i * 122
        c += boite(x, 310, 112, 92, t, l, TEAL, taille=13)
        c += '<line x1="%d" y1="262" x2="%d" y2="306" stroke="%s" stroke-width="1.5" stroke-dasharray="4 3"/>' % (x + 56, x + 56, GRIS)
    c += boite(20, 430, 470, 64, 'Debian 13 « trixie » — paquets officiels', ['systemd · apt · unattended-upgrades'], ORANGE, '#FCEEDF')
    c += boite(510, 430, 470, 64, 'Applications (Podman, dernières versions)', ['GLPI · OCS Inventory · Zabbix · Kanboard · Nextcloud + Office'], BLEU)
    return svg(1000, 510, c, 'Architecture de MCIE Server')


def application():
    etapes = [('1. Générer', ['config.json', '→ fichiers'], NAVY), ('2. Écrire', ['atomique', 'original .avant-mcie'], BLEU),
              ('3. Vérifier', ['nft -c, testparm', 'apachectl…'], TEAL), ('4. Redémarrer', ['services', 'commandes finales'], VERT)]
    c = ''
    for i, (t, l, col) in enumerate(etapes):
        x = 20 + i * 245
        c += boite(x, 30, 200, 92, t, l, col)
        if i < 3:
            c += fleche(x + 200, 76, x + 243, 76)
    c += fleche(610, 122, 610, 190, 'erreur', ROUGE)
    c += boite(460, 190, 300, 72, 'Ancien fichier remis', ['message : ligne refusée'], ROUGE, '#FBECEA')
    c += boite(20, 190, 400, 92, 'Réseau / pare-feu : retour arrière', ['copie de l\'état précédent', 'sans confirmation sous 3 min → retour seul'], ORANGE, '#FCEEDF')
    c += fleche(120, 122, 120, 188)
    return svg(1000, 300, c, 'Application sûre des réglages')


def zones():
    c = '<circle cx="500" cy="190" r="70" fill="#F4F6F9" stroke="%s" stroke-width="3"/>' % NAVY
    c += '<text x="500" y="186" font-size="16" font-weight="700" text-anchor="middle" fill="%s">MCIE Server</text>' % NAVY
    c += '<text x="500" y="206" font-size="12" text-anchor="middle" fill="%s">pare-feu nftables</text>' % GRIS
    z = [(110, 40, 'VERT · réseau local', ['postes, NAS 192.168.0.2', 'portail, SSH, Samba, DNS'], VERT),
         (690, 40, 'ROUGE · Internet', ['box / modem PPPoE', 'NAT, redirections'], ROUGE),
         (110, 260, 'BLEU · invités', ['Wi-Fi public', 'Internet seulement'], BLEU2),
         (690, 260, 'ORANGE · DMZ', ['serveurs exposés', 'pas d\'accès au vert'], ORANGE2)]
    for x, y, t, l, col in z:
        c += boite(x, y, 200, 90, t, l, col)
    c += fleche(310, 90, 440, 160, 'tout') + fleche(560, 160, 688, 90, 'NAT')
    c += fleche(310, 300, 440, 220) + fleche(560, 220, 688, 300)
    c += '<text x="500" y="330" font-size="12" text-anchor="middle" fill="%s">VPN WireGuard / OpenVPN = zone verte</text>' % GRIS
    return svg(1000, 370, c, 'Les quatre zones')


def iso():
    c = boite(20, 30, 240, 110, 'ISO Debian 13 net install', ['officielle, vérifiée', 'BIOS + UEFI'], GRIS)
    c += fleche(260, 85, 330, 85, 'construire-iso.sh')
    c += boite(330, 20, 330, 250, 'ISO MCIE Server', ['initrd : preseed.cfg (français)', 'bandeau MCIE de l\'installateur',
                                                     'menu MCIE : thème GRUB, isolinux', 'entrées serveur / bureau Xfce', '/mcie : questions, late, premier démarrage',
                                                     '/mcie/mcie-server-X.Y.Z + guides PDF', 'reponses.cfg (facultatif)'], NAVY)
    c += fleche(660, 85, 730, 85, 'clé USB')
    c += boite(730, 30, 250, 110, 'Serveur installé', ['premier démarrage :', 'install.sh + profil'], VERT)
    c += fleche(855, 140, 855, 190)
    c += boite(730, 190, 250, 80, 'https://IP:10990', ['admin / admin → à changer'], TEAL)
    return svg(1000, 290, c, 'Contenu de l\'ISO MCIE Server')


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    for nom, fn in (('01-architecture.svg', architecture), ('02-application.svg', application), ('03-zones.svg', zones), ('04-iso.svg', iso)):
        open(os.path.join(OUT, nom), 'w', encoding='utf-8').write(fn())
    print('schémas :', sorted(x for x in os.listdir(OUT) if x.endswith('.svg')))
