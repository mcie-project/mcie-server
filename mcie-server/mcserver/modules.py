# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : catalogue des modules (équivalents Debian 13 des modules de NethServer 7).

Chaque module est décrit de façon déclarative :
  - paquets Debian, services systemd, ports ouverts (et zones autorisées) ;
  - réglages (formulaire) et listes (tableaux d'éléments) : l'interface web et la validation
    sont produites automatiquement à partir de ces descriptions ;
  - le fichier gen.py fabrique les fichiers de configuration, apply.py les vérifie et les applique.

Champ : (clé, libellé, type, défaut, aide, options)  — types : voir core.valider().
"""
import copy, re

ZONES = [('vert', 'Vert — réseau local (LAN)'), ('rouge', 'Rouge — Internet (WAN)'),
         ('bleu', 'Bleu — invités / Wi-Fi'), ('orange', 'Orange — DMZ (serveurs exposés)')]
ZONES_ACCES = [('vert', 'réseau local (vert)'), ('vert+bleu', 'réseau local et invités'), ('tous', 'tout le monde (Internet compris)')]


# PHP : Debian 13 fournit la 8.4 ; les autres versions viennent du dépôt d'Ondřej Surý (packages.sury.org), ajouté seulement si on les choisit
VERSIONS_PHP = ['7.4', '8.0', '8.1', '8.2', '8.3', '8.4', '8.5']
PHP_DEBIAN = '8.4'
PHP_FIN = {'7.4': 'fin de support : nov. 2022', '8.0': 'fin de support : nov. 2023', '8.1': 'fin de support : déc. 2025',
           '8.2': 'sécurité jusqu\'à déc. 2026', '8.3': 'sécurité jusqu\'à déc. 2027', '8.4': 'version de Debian 13, sécurité jusqu\'à déc. 2028',
           '8.5': 'sécurité jusqu\'à déc. 2029'}
CHOIX_PHP = [('', 'sans PHP'), ('defaut', 'version par défaut')] + [(v, 'PHP %s' % v) for v in VERSIONS_PHP]
EXT_PHP = ['fpm', 'cli', 'common', 'mysql', 'curl', 'gd', 'intl', 'mbstring', 'xml', 'zip', 'bcmath', 'opcache']


def paquets_php(r):
    p = []
    plus = [x for x in re.split(r'[\s,;]+', (r.get('extensions') or '').lower()) if re.match(r'^[a-z0-9][a-z0-9-]{0,30}$', x)]
    for v in versions_php(r):
        # json est séparé seulement en 7.4 ; en 8.5, opcache fait partie du cœur de PHP
        ext = [x for x in EXT_PHP if not (v == '8.5' and x == 'opcache')] + (['json'] if v == '7.4' else []) + plus
        p += ['php%s-%s' % (v, x) for x in dict.fromkeys(ext)]
    return p


def versions_php(r):
    return [v for v in VERSIONS_PHP if r.get('v' + v.replace('.', ''))]


# Applications MCIE embarquées dans MCIE Server : (clé du module, dossier, titre, port du portail, résumé)
APPLIS_MCIE = [
    ('mcie_itsm', 'mcie-itsm', 'MCIE ITSM', 10980, 'assistance (tickets, incidents, demandes), parc informatique, inventaire avec GLPI Agent, '
     'contrats, licences, base de connaissances, catalogue de services ; inspiré de GLPI.'),
    ('mcie_supervision', 'mcie-supervision', 'MCIE Supervision', 10970, 'supervision des serveurs, du réseau et des sites (ping, TCP, HTTP, SNMP, '
     'agent MCIE ou Zabbix), problèmes, alertes, graphiques, cartes, disponibilité ; inspiré de Zabbix.'),
    ('mcie_kanban', 'mcie-kanban', 'MCIE Kanban', 10960, 'projets en tableaux Kanban : tâches, sous-tâches, échéances, chronomètre, '
     'automatismes, analyses, lien public ; inspiré de Kanboard.'),
    ('mcie_visio', 'mcie-visio', 'MCIE Visio', 10950, 'visioconférence dans le navigateur : réunions planifiées, invités par lien, partage d\'écran, '
     'tchat, tableau blanc, sondages, relais coturn ; inspiré de Jitsi Meet.'),
    ('mcie_cloud', 'mcie-cloud', 'MCIE Cloud', 10940, 'fichiers et partages, liens publics, versions, corbeille, dossier réseau WebDAV, '
     'agendas, contacts, tâches et notes ; inspiré de Nextcloud.'),
]


def C(cle, lib, typ='texte', defaut='', aide='', **opts):
    return {'cle': cle, 'lib': lib, 'typ': typ, 'defaut': defaut, 'aide': aide, **opts}


CATALOGUE = [
    # ------------------------------------------------------------------ fichiers et annuaire
    {'cle': 'annuaire', 'titre': 'Utilisateurs et groupes', 'groupe': 'Annuaire et fichiers', 'icone': 'utilisateurs',
     'ns7': 'Users and groups (OpenLDAP / Samba Active Directory)',
     'resume': 'Comptes et groupes : comptes locaux (Linux + Samba), contrôleur de domaine Active Directory (Samba AD DC) '
               'ou annuaire distant (LDAP du NAS Synology, Active Directory existant).',
     'paquets': ['samba', 'smbclient', 'ldap-utils', 'acl', 'attr'],
     'paquets_mode': {'ad': ['samba-ad-dc', 'krb5-user', 'winbind', 'libnss-winbind', 'libpam-winbind'],
                      'distant': ['winbind', 'krb5-user', 'libnss-winbind', 'libpam-winbind']},
     'services_mode': {'local': ['smbd'], 'ad': ['samba-ad-dc'], 'distant': ['smbd', 'winbind']},
     'ports_mode': {'ad': [('53', 'tcp+udp', 'DNS de l\'annuaire'), ('88', 'tcp+udp', 'Kerberos'), ('135', 'tcp', 'RPC'),
                           ('389', 'tcp+udp', 'LDAP'), ('445', 'tcp', 'SMB'), ('464', 'tcp+udp', 'Kerberos (mot de passe)'),
                           ('636', 'tcp', 'LDAPS'), ('3268-3269', 'tcp', 'Catalogue global'), ('49152-65535', 'tcp', 'RPC dynamique')]},
     'zones': 'vert+bleu',
     'reglages': [
         C('mode', 'Fournisseur de comptes', 'choix', 'local', 'local : comptes Linux + Samba (simple) ; ad : ce serveur devient '
           'contrôleur de domaine Active Directory ; distant : comptes d\'un annuaire existant (Synology, AD)',
           choix=[('local', 'Comptes locaux (Linux + Samba)'), ('ad', 'Contrôleur de domaine Active Directory (Samba AD DC)'),
                  ('distant', 'Annuaire distant (LDAP Synology ou Active Directory existant)')]),
         C('realm', 'Domaine Active Directory (realm)', 'texte', '', 'ex. ad.inframcie.fr — un sous-domaine dédié, jamais le domaine public'),
         C('netbios', 'Nom NetBIOS du domaine', 'texte', '', 'ex. INFRAMCIE (15 caractères max., majuscules)'),
         C('groupe_admins', 'Groupe des administrateurs du domaine', 'texte', 'domain admins'),
         C('uri', 'Annuaire distant : adresse', 'texte', '', 'ldap://192.168.0.2 ou ldaps://nas.inframcie.fr'),
         C('base_dn', 'Annuaire distant : base DN', 'texte', '', 'ex. dc=inframcie,dc=fr'),
         C('bind_dn', 'Annuaire distant : compte de lecture (bind DN)', 'texte', '', 'ex. uid=root,cn=users,dc=inframcie,dc=fr'),
         C('bind_mdp', 'Annuaire distant : mot de passe de lecture', 'mdp', ''),
         C('starttls', 'Annuaire distant : chiffrer (StartTLS)', 'bool', False),
         C('shell', 'Accès shell (SSH) des nouveaux comptes locaux', 'choix', 'non', '', choix=[('non', 'non (fichiers seulement)'), ('oui', 'oui (/bin/bash)')]),
         C('mdp_min', 'Longueur minimale des mots de passe', 'entier', 10, '', mini=8, maxi=64),
     ],
     'listes': {}},

    {'cle': 'partages', 'titre': 'Dossiers partagés', 'groupe': 'Annuaire et fichiers', 'icone': 'dossier',
     'ns7': 'Shared folders (Samba)',
     'resume': 'Partages réseau Windows / macOS / Linux (SMB) avec droits par groupe, corbeille réseau, accès invité, '
               'quotas d\'affichage et dossiers personnels.',
     'paquets': ['samba', 'samba-vfs-modules', 'acl'], 'services': ['smbd'],
     'ports': [('139', 'tcp', 'NetBIOS'), ('445', 'tcp', 'SMB')], 'zones': 'vert+bleu',
     'reglages': [
         C('workgroup', 'Groupe de travail (si comptes locaux)', 'texte', 'MCIE'),
         C('homes', 'Dossier personnel de chaque utilisateur', 'bool', True, 'partage [homes] visible par son seul propriétaire'),
         C('smb_min', 'Version SMB minimale', 'choix', 'SMB2_10', 'SMB1 est toujours refusé (sécurité)', choix=[('SMB2_10', 'SMB 2.1'), ('SMB3', 'SMB 3')]),
         C('chiffrement', 'Chiffrement SMB', 'choix', 'if_required', '', choix=[('if_required', 'si le client le demande'), ('desired', 'souhaité'), ('required', 'obligatoire (SMB 3)')]),
         C('macos', 'Optimisations macOS (vfs fruit)', 'bool', True),
     ],
     'listes': {'partages': {'titre': 'Dossiers partagés', 'id': 'nom', 'champs': [
         C('nom', 'Nom du partage', 'nom', '', 'ex. comptabilite', requis=True),
         C('description', 'Description', 'texte', ''),
         C('chemin', 'Dossier sur le serveur', 'chemin', '', 'vide : /srv/partages/NOM'),
         C('groupe', 'Groupe propriétaire', 'texte', '', 'ex. compta ; vide : utilisateurs du domaine'),
         C('ecriture', 'Lecture et écriture', 'texte', '', 'utilisateurs ou @groupes, séparés par des virgules ; vide : le groupe propriétaire'),
         C('lecture', 'Lecture seule', 'texte', '', 'utilisateurs ou @groupes'),
         C('invite', 'Accès invité (sans mot de passe)', 'bool', False),
         C('corbeille', 'Corbeille réseau (.corbeille)', 'bool', True),
         C('visible', 'Visible dans le voisinage réseau', 'bool', True),
         C('versions', 'Versions précédentes (instantanés Btrfs/LVM)', 'bool', False),
     ]}}},

    # ------------------------------------------------------------------ réseau et sécurité
    {'cle': 'parefeu', 'titre': 'Pare-feu et passerelle', 'groupe': 'Réseau et sécurité', 'icone': 'parefeu', 'actif_defaut': True,
     'ns7': 'Firewall / gateway (Shorewall), port forward, rules, zones, traffic shaping',
     'resume': 'Pare-feu nftables par zones (vert, rouge, bleu, orange), passerelle Internet avec NAT, redirections de ports, '
               'règles entre zones, limitation de débit ; application avec retour arrière automatique.',
     'paquets': ['nftables'], 'services': ['nftables'],
     'reglages': [
         C('passerelle', 'Ce serveur est la passerelle Internet du réseau', 'bool', False, 'active le routage IPv4/IPv6 et le NAT (masquerade) sur les interfaces rouges'),
         C('ping', 'Répondre au ping depuis Internet', 'bool', True),
         C('journal', 'Journaliser les paquets refusés', 'bool', True, 'visible dans Journaux (préfixe MCIE-REFUS)'),
         C('bleu_internet', 'Zone bleue : accès Internet seulement', 'bool', True, 'les invités ne voient pas le réseau vert'),
         C('orange_vers_vert', 'Zone orange (DMZ) : accès au réseau vert', 'bool', False),
         C('limite_ssh', 'Limiter les connexions SSH (anti force brute)', 'bool', True, '10 nouvelles connexions par minute et par adresse'),
     ],
     'listes': {
         'ouverts': {'titre': 'Services ouverts sur ce serveur (en plus des modules)', 'id': 'nom', 'champs': [
             C('nom', 'Nom', 'nom', '', 'ex. web-test', requis=True),
             C('ports', 'Ports', 'ports', '', 'ex. 8080 ou 5000-5010', requis=True),
             C('proto', 'Protocole', 'choix', 'tcp', '', choix=[('tcp', 'TCP'), ('udp', 'UDP'), ('tcp+udp', 'TCP et UDP')]),
             C('acces', 'Accessible depuis', 'choix', 'vert', '', choix=ZONES_ACCES + [('reseaux', 'réseaux ci-dessous')]),
             C('reseaux', 'Réseaux autorisés', 'cidrs', '', 'si « réseaux ci-dessous » : ex. 203.0.113.0/24'),
         ]},
         'redirections': {'titre': 'Redirections de ports (Internet → réseau local)', 'id': 'nom', 'champs': [
             C('nom', 'Nom', 'nom', '', 'ex. nas-web', requis=True),
             C('port_ext', 'Port externe', 'ports', '', 'ex. 8443', requis=True),
             C('proto', 'Protocole', 'choix', 'tcp', '', choix=[('tcp', 'TCP'), ('udp', 'UDP'), ('tcp+udp', 'TCP et UDP')]),
             C('ip', 'Adresse interne', 'ip4', '', 'ex. 192.168.0.2', requis=True),
             C('port_int', 'Port interne', 'ports', '', 'vide : même port'),
             C('source', 'Sources autorisées', 'cidrs', '', 'vide : tout Internet'),
         ]},
         'regles': {'titre': 'Règles de trafic entre zones (traversant le serveur)', 'id': 'nom', 'champs': [
             C('nom', 'Nom', 'nom', '', requis=True),
             C('source', 'Source', 'texte', 'vert', 'zone (vert, bleu, orange, rouge), adresse ou réseau'),
             C('destination', 'Destination', 'texte', 'rouge', 'zone, adresse ou réseau'),
             C('proto', 'Protocole', 'choix', 'tous', '', choix=[('tous', 'tous'), ('tcp', 'TCP'), ('udp', 'UDP'), ('tcp+udp', 'TCP et UDP'), ('icmp', 'ICMP')]),
             C('ports', 'Ports de destination', 'ports', ''),
             C('action', 'Action', 'choix', 'accepter', '', choix=[('accepter', 'accepter'), ('rejeter', 'rejeter (avec réponse)'), ('abandonner', 'abandonner (silencieux)')]),
         ]},
         'debits': {'titre': 'Limitation de débit (par adresse du réseau local)', 'id': 'nom', 'champs': [
             C('nom', 'Nom', 'nom', '', requis=True),
             C('reseau', 'Adresse ou réseau', 'cidr', '', 'ex. 192.168.0.50 ou 192.168.0.128/25', requis=True),
             C('mbits', 'Débit maximal descendant (Mbit/s)', 'entier', 20, '', mini=1, maxi=100000),
         ]},
     }},

    {'cle': 'dhcpdns', 'titre': 'DNS et DHCP', 'groupe': 'Réseau et sécurité', 'icone': 'dns',
     'ns7': 'DNS, DHCP and PXE server (dnsmasq)',
     'resume': 'Serveur DNS local (cache, noms des machines, transferts conditionnels vers le NAS) et serveur DHCP '
               '(plages, réservations par adresse MAC), démarrage réseau PXE/TFTP.',
     'paquets': ['dnsmasq'], 'services': ['dnsmasq'],
     'ports': [('53', 'tcp+udp', 'DNS'), ('67', 'udp', 'DHCP'), ('69', 'udp', 'TFTP (PXE)')], 'zones': 'vert+bleu',
     'reglages': [
         C('dns', 'Serveur DNS du réseau local', 'bool', True, 'automatiquement désactivé si Samba AD est le DNS du domaine'),
         C('cache', 'Taille du cache DNS', 'entier', 10000, '', mini=0, maxi=100000),
         C('dnssec', 'Valider DNSSEC', 'bool', False),
         C('bloquer_pub', 'Bloquer la publicité et le pistage (liste de domaines)', 'bool', False),
         C('domaine_local', 'Domaine local des machines', 'texte', '', 'vide : domaine du serveur ; ex. lan.inframcie.fr'),
         C('pxe', 'Démarrage réseau PXE (TFTP)', 'bool', False),
         C('pxe_fichier', 'Fichier de démarrage PXE', 'texte', 'pxelinux.0', 'dans /srv/tftp'),
     ],
     'listes': {
         'plages': {'titre': 'Serveur DHCP : plages d\'adresses', 'id': 'interface', 'champs': [
             C('interface', 'Interface', 'iface', '', 'ex. enp1s0 (zone verte ou bleue)', requis=True),
             C('debut', 'Première adresse', 'ip4', '', 'ex. 192.168.0.100', requis=True),
             C('fin', 'Dernière adresse', 'ip4', '', 'ex. 192.168.0.199', requis=True),
             C('bail', 'Durée du bail (heures)', 'entier', 24, '', mini=1, maxi=720),
             C('passerelle', 'Passerelle annoncée', 'ip4', '', 'vide : ce serveur s\'il est la passerelle, sinon la box'),
             C('dns', 'DNS annoncés', 'ips', '', 'vide : ce serveur'),
         ]},
         'reservations': {'titre': 'Réservations DHCP', 'id': 'nom', 'champs': [
             C('nom', 'Nom de la machine', 'hote', '', 'ex. imprimante-accueil', requis=True),
             C('mac', 'Adresse MAC', 'mac', '', requis=True),
             C('ip', 'Adresse IP', 'ip4', '', requis=True),
         ]},
         'hotes': {'titre': 'Noms DNS locaux', 'id': 'nom', 'champs': [
             C('nom', 'Nom', 'hote', '', 'ex. nas ou nas.inframcie.fr', requis=True),
             C('ip', 'Adresse IP', 'ip', '', requis=True),
         ]},
         'transferts': {'titre': 'Transferts conditionnels', 'id': 'domaine', 'champs': [
             C('domaine', 'Domaine', 'hote', '', 'ex. inframcie.fr', requis=True),
             C('serveur', 'Serveur DNS', 'ip', '', 'ex. 192.168.0.2 (NAS Synology)', requis=True),
         ]},
     }},

    {'cle': 'vpn', 'titre': 'VPN', 'groupe': 'Réseau et sécurité', 'icone': 'vpn',
     'ns7': 'VPN (OpenVPN roadwarrior and net2net, IPsec)',
     'resume': 'WireGuard (postes nomades et liaisons entre sites, configuration et QR code prêts à importer) et OpenVPN '
               '(postes nomades, fichier .ovpn tout-en-un, autorité de certification intégrée).',
     'paquets': ['wireguard-tools', 'qrencode', 'openvpn', 'easy-rsa'],
     'services_option': {'wireguard': ['wg-quick@wg0'], 'openvpn': ['openvpn-server@mcie']},
     'ports_option': {'wireguard': [('wg_port', 'udp', 'WireGuard')], 'openvpn': [('ovpn_port', 'proto', 'OpenVPN')]},
     'zones': 'tous',
     'reglages': [
         C('wireguard', 'WireGuard actif', 'bool', True),
         C('wg_port', 'WireGuard : port UDP', 'port', 51820),
         C('wg_reseau', 'WireGuard : réseau du tunnel', 'cidr', '10.99.0.0/24'),
         C('openvpn', 'OpenVPN actif', 'bool', False),
         C('ovpn_port', 'OpenVPN : port', 'port', 1194),
         C('proto', 'OpenVPN : protocole', 'choix', 'udp', '', choix=[('udp', 'UDP'), ('tcp', 'TCP')]),
         C('ovpn_reseau', 'OpenVPN : réseau du tunnel', 'cidr', '10.98.0.0/24'),
         C('point_acces', 'Adresse publique du serveur', 'texte', '', 'nom DNS ou IP publique ; vide : nom du serveur'),
         C('reseaux', 'Réseaux accessibles par le VPN', 'cidrs', '', 'vide : réseaux verts'),
         C('tout_le_trafic', 'Faire passer tout le trafic des postes par le VPN', 'bool', False),
         C('dns', 'DNS donné aux postes', 'ips', '', 'vide : ce serveur'),
     ],
     'listes': {
         'pairs': {'titre': 'WireGuard : postes et sites', 'id': 'nom', 'champs': [
             C('nom', 'Nom', 'nom', '', 'ex. portable-serge', requis=True),
             C('type', 'Type', 'choix', 'poste', '', choix=[('poste', 'poste nomade'), ('site', 'site distant (réseau)')]),
             C('ip', 'Adresse dans le tunnel', 'ip4', '', 'vide : attribuée automatiquement'),
             C('reseaux_distants', 'Réseaux du site distant', 'cidrs', '', 'site : ex. 192.168.20.0/24'),
             C('cle_publique', 'Clé publique du pair', 'texte', '', 'vide : MCIE Server crée les clés et la configuration à télécharger'),
             C('point_distant', 'Adresse du site distant', 'texte', '', 'site : nom ou IP:port (facultatif)'),
         ]},
         'clients_ovpn': {'titre': 'OpenVPN : postes nomades', 'id': 'nom', 'champs': [
             C('nom', 'Nom', 'nom', '', 'ex. portable-serge', requis=True),
             C('ip', 'Adresse fixe dans le tunnel', 'ip4', '', 'facultatif'),
         ]},
     }},

    {'cle': 'proxy', 'titre': 'Proxy web et filtrage', 'groupe': 'Réseau et sécurité', 'icone': 'proxy',
     'ns7': 'Web proxy (Squid) and web filter (ufdbGuard)',
     'resume': 'Proxy Squid avec cache, mode transparent (HTTP), filtrage par listes de domaines bloqués / autorisés '
               'et par plages horaires, rapports d\'accès.',
     'paquets': ['squid'], 'services': ['squid'],
     'ports': [('port', 'tcp', 'proxy web')], 'zones': 'vert+bleu',
     'reglages': [
         C('port', 'Port du proxy', 'port', 3128),
         C('transparent', 'Mode transparent (HTTP, port 80) pour les zones verte et bleue', 'bool', False, 'demande que ce serveur soit la passerelle'),
         C('cache_mo', 'Cache disque (Mo)', 'entier', 2000, '', mini=0, maxi=500000),
         C('filtrage', 'Filtrage par listes de domaines', 'bool', True),
         C('bloques', 'Domaines bloqués', 'domaines', '', 'un par ligne ; les sous-domaines sont bloqués aussi', lignes=6),
         C('autorises', 'Domaines toujours autorisés', 'domaines', '', 'un par ligne', lignes=4),
         C('horaires', 'Accès Internet autorisé seulement de … à …', 'texte', '', 'ex. 08:00-19:00 ; vide : toujours'),
         C('safesearch', 'Recherche sécurisée forcée (Google, Bing, YouTube)', 'bool', False, 'par le DNS local (module DNS et DHCP)'),
     ],
     'listes': {}},

    {'cle': 'ips', 'titre': 'Détection d\'intrusion (IPS)', 'groupe': 'Réseau et sécurité', 'icone': 'ips',
     'ns7': 'IPS (Suricata) + EveBox',
     'resume': 'Suricata : détection (IDS) ou blocage (IPS) des attaques sur le trafic qui traverse le serveur, '
               'règles mises à jour chaque jour, alertes affichées dans le portail.',
     'paquets': ['suricata', 'suricata-update', 'jq'], 'services': ['suricata'],
     'reglages': [
         C('mode', 'Mode', 'choix', 'ids', '', choix=[('ids', 'détection seule (IDS)'), ('ips', 'blocage (IPS, trafic traversant)')]),
         C('interfaces', 'Interfaces surveillées (IDS)', 'texte', '', 'vide : interfaces rouges ; ex. enp2s0'),
         C('sources', 'Jeux de règles', 'texte', 'et/open', 'ex. et/open, oisf/trafficid'),
     ],
     'listes': {}},

    {'cle': 'bouclier', 'titre': 'Bouclier anti-menaces', 'groupe': 'Réseau et sécurité', 'icone': 'bouclier',
     'ns7': 'Threat shield (IP and DNS blacklists)',
     'resume': 'Listes publiques d\'adresses malveillantes (FireHOL, Spamhaus DROP) chargées chaque jour dans le pare-feu : '
               'tout trafic venant de ces adresses ou allant vers elles est bloqué.',
     'paquets': ['curl', 'nftables'],
     'reglages': [
         C('sources', 'Listes utilisées', 'texte_long', 'https://iplists.firehol.org/files/firehol_level1.netset\n'
           'https://www.spamhaus.org/drop/drop.txt', 'une adresse par ligne', lignes=4),
         C('heure', 'Mise à jour quotidienne à', 'texte', '04:20'),
     ],
     'listes': {'exceptions': {'titre': 'Exceptions (jamais bloquées)', 'id': 'reseau', 'champs': [
         C('reseau', 'Adresse ou réseau', 'cidr', '', requis=True), C('motif', 'Motif', 'texte', '')]}}},

    {'cle': 'fail2ban', 'titre': 'fail2ban', 'groupe': 'Réseau et sécurité', 'icone': 'cadenas', 'actif_defaut': True,
     'ns7': 'Fail2ban',
     'resume': 'Bannit pour un temps les adresses qui échouent trop souvent à se connecter (SSH, portail MCIE, Samba, '
               'web, FTP, VPN), avec liste des adresses bannies et débannissement en un clic.',
     'paquets': ['fail2ban', 'python3-systemd'], 'services': ['fail2ban'],
     'reglages': [
         C('essais', 'Échecs avant bannissement', 'entier', 5, '', mini=2, maxi=50),
         C('fenetre', 'Fenêtre d\'observation (minutes)', 'entier', 10, '', mini=1, maxi=1440),
         C('duree', 'Durée du bannissement (minutes)', 'entier', 60, '', mini=1, maxi=100000),
         C('recidive', 'Récidivistes : bannissement d\'une semaine', 'bool', True),
         C('ignorer', 'Adresses jamais bannies', 'cidrs', '', 'en plus des réseaux de confiance'),
     ],
     'listes': {}},

    # ------------------------------------------------------------------ services
    {'cle': 'web', 'titre': 'Apache : serveur web et proxy inverse', 'groupe': 'Serveurs web et bases de données', 'icone': 'web',
     'ns7': 'Web server (Apache virtual hosts, PHP, Let\'s Encrypt) + Reverse proxy',
     'resume': 'Sites web Apache 2.4 (hôtes virtuels, PHP-FPM avec la version de PHP de votre choix par site, HTTPS Let\'s Encrypt automatique) '
               'et proxy inverse vers les applications du réseau (NAS, caméras, Nextcloud…), WebSocket compris.',
     'paquets': ['apache2', 'php-fpm', 'certbot'], 'services': ['apache2'],
     'ports': [('80', 'tcp', 'HTTP'), ('443', 'tcp', 'HTTPS')], 'zones': 'tous',
     'reglages': [
         C('http2', 'HTTP/2', 'bool', True),
         C('rediriger_https', 'Rediriger HTTP vers HTTPS', 'bool', True),
         C('hsts', 'En-tête HSTS (navigateurs : HTTPS obligatoire)', 'bool', False),
         C('page_defaut', 'Page d\'accueil par défaut', 'choix', 'mcie', '', choix=[('mcie', 'page MCIE Server'), ('vide', 'page vide')]),
     ],
     'listes': {
         'sites': {'titre': 'Sites web (hôtes virtuels)', 'id': 'nom', 'champs': [
             C('nom', 'Nom du site', 'fqdn', '', 'ex. www.inframcie.fr', requis=True),
             C('alias', 'Autres noms', 'fqdns', '', 'ex. inframcie.fr'),
             C('dossier', 'Dossier', 'chemin', '', 'vide : /var/www/vhosts/NOM'),
             C('php', 'PHP', 'choix', 'defaut', 'versions installées dans le module PHP', choix=CHOIX_PHP),
             C('https', 'HTTPS (Let\'s Encrypt si possible)', 'bool', True),
             C('acces', 'Accessible depuis', 'choix', 'tous', '', choix=ZONES_ACCES),
         ]},
         'proxys': {'titre': 'Proxy inverse', 'id': 'nom', 'champs': [
             C('nom', 'Nom public', 'fqdn', '', 'ex. nas.inframcie.fr', requis=True),
             C('cible', 'Adresse interne', 'url', '', 'ex. https://192.168.0.2:5001', requis=True),
             C('websocket', 'WebSocket', 'bool', True),
             C('verifier_cert', 'Vérifier le certificat de la cible', 'bool', False),
             C('acces', 'Accessible depuis', 'choix', 'tous', '', choix=ZONES_ACCES),
         ]},
     }},

    {'cle': 'bdd', 'titre': 'MariaDB 11.8 et PostgreSQL', 'groupe': 'Serveurs web et bases de données', 'icone': 'bdd',
     'ns7': 'MySQL / MariaDB, PostgreSQL (+ phpMyAdmin)',
     'resume': 'MariaDB 11.8 et PostgreSQL 17 de Debian 13 : création des bases et des comptes, accès réseau local facultatif, '
               'sauvegarde automatique avec le module Sauvegarde.',
     'paquets_option': {'mariadb': ['mariadb-server', 'mariadb-client'], 'postgresql': ['postgresql']},
     'services_option': {'mariadb': ['mariadb'], 'postgresql': ['postgresql']},
     'ports_option': {'mariadb_reseau': [('3306', 'tcp', 'MariaDB')], 'postgresql_reseau': [('5432', 'tcp', 'PostgreSQL')]},
     'zones': 'vert',
     'reglages': [
         C('mariadb', 'MariaDB', 'bool', True), C('mariadb_reseau', 'MariaDB accessible depuis le réseau local', 'bool', False),
         C('postgresql', 'PostgreSQL', 'bool', False), C('postgresql_reseau', 'PostgreSQL accessible depuis le réseau local', 'bool', False),
     ],
     'listes': {'bases': {'titre': 'Bases et comptes', 'id': 'nom', 'champs': [
         C('nom', 'Nom de la base', 'nom', '', 'lettres, chiffres, souligné', requis=True),
         C('moteur', 'Moteur', 'choix', 'mariadb', '', choix=[('mariadb', 'MariaDB'), ('postgresql', 'PostgreSQL')]),
         C('utilisateur', 'Compte', 'nom', '', 'vide : même nom que la base'),
         C('mdp', 'Mot de passe', 'mdp', '', 'vide : généré (affiché dans la liste)'),
         C('reseau', 'Connexion depuis le réseau local', 'bool', False),
     ]}}},

    {'cle': 'ftp', 'titre': 'FTP', 'groupe': 'Services', 'icone': 'ftp', 'ns7': 'FTP (vsftpd)',
     'resume': 'Serveur vsftpd : comptes de l\'annuaire local, enfermés dans leur dossier, FTPS (chiffré) obligatoire ou non, '
               'ports passifs dans la plage MCIE 10100-10120.',
     'paquets': ['vsftpd'], 'services': ['vsftpd'],
     'ports': [('21', 'tcp', 'FTP'), ('10100-10120', 'tcp', 'FTP passif')], 'zones': 'vert',
     'reglages': [
         C('acces', 'Accessible depuis', 'choix', 'vert', '', choix=ZONES_ACCES),
         C('ftps', 'FTPS obligatoire (chiffré)', 'bool', True),
         C('anonyme', 'Accès anonyme en lecture (/srv/ftp)', 'bool', False),
         C('utilisateurs', 'Comptes autorisés', 'texte', '', 'séparés par des virgules ; vide : tous les comptes locaux'),
     ],
     'listes': {}},

    {'cle': 'ntp', 'titre': 'Heure réseau (NTP)', 'groupe': 'Services', 'icone': 'horloge', 'actif_defaut': True,
     'ns7': 'Date and time / NTP server (chrony)',
     'resume': 'Chrony : horloge du serveur synchronisée, et serveur de temps pour les postes du réseau local '
               '(indispensable à Active Directory et Kerberos).',
     'paquets': ['chrony'], 'services': ['chrony'],
     'ports': [('123', 'udp', 'NTP')], 'zones': 'vert+bleu',
     'reglages': [
         C('serveur_lan', 'Servir l\'heure au réseau local', 'bool', True),
         C('sources', 'Serveurs de temps', 'texte', 'pool fr.pool.ntp.org iburst', 'une source par ligne, syntaxe chrony'),
     ],
     'listes': {}},

    {'cle': 'impression', 'titre': 'Impression', 'groupe': 'Services', 'icone': 'imprimante', 'ns7': 'Printers (CUPS + Samba)',
     'resume': 'CUPS : imprimantes partagées pour Linux et macOS (IPP) et pour Windows (Samba), administration CUPS depuis le réseau local.',
     'paquets': ['cups', 'cups-browsed', 'printer-driver-all'], 'services': ['cups'],
     'ports': [('631', 'tcp', 'IPP / CUPS')], 'zones': 'vert',
     'reglages': [C('partager', 'Partager les imprimantes', 'bool', True), C('admin_distante', 'Administration CUPS depuis le réseau local', 'bool', True)],
     'listes': {}},

    {'cle': 'chat', 'titre': 'Messagerie instantanée', 'groupe': 'Services', 'icone': 'chat', 'ns7': 'Chat (ejabberd XMPP)',
     'resume': 'Serveur XMPP Prosody : messagerie instantanée interne chiffrée, salons, compatible Conversations, Gajim, Monal.',
     'paquets': ['prosody'], 'services': ['prosody'],
     'ports': [('5222', 'tcp', 'XMPP clients'), ('5269', 'tcp', 'XMPP fédération')], 'zones': 'vert+bleu',
     'reglages': [C('domaine', 'Domaine XMPP', 'texte', '', 'vide : domaine du serveur'),
                  C('salons', 'Salons de discussion (conference.DOMAINE)', 'bool', True),
                  C('federation', 'Fédération avec les autres serveurs XMPP', 'bool', False)],
     'listes': {'comptes': {'titre': 'Comptes', 'id': 'nom', 'champs': [
         C('nom', 'Identifiant', 'nom', '', requis=True), C('mdp', 'Mot de passe', 'mdp', '', 'vide : généré')]}}},

    {'cle': 'conteneurs', 'titre': 'Conteneurs', 'groupe': 'Services', 'icone': 'conteneur', 'ns7': 'Docker (NethForge)',
     'resume': 'Podman (compatible Docker, sans démon root) pour faire tourner des applications en conteneurs ; '
               'liste, démarrage et arrêt depuis le portail.',
     'paquets': ['podman', 'podman-compose'], 'services': [], 'reglages': [], 'listes': {}},

    {'cle': 'messagerie', 'titre': 'Messagerie (MCIE Mail)', 'groupe': 'Services', 'icone': 'mail',
     'ns7': 'Email (Postfix, Dovecot, Rspamd), Webmail (Roundcube, WebTop, SOGo)',
     'resume': 'La messagerie est confiée à MCIE Mail (Postfix, Dovecot, Rspamd, webmail) : sur ce serveur ou sur un autre. '
               'Le portail MCIE Server le détecte et y donne accès.',
     'paquets': [], 'services': [],
     'reglages': [C('adresse', 'Adresse du portail MCIE Mail', 'url', '', 'ex. https://mail.inframcie.fr:10999 ; vide : détecté sur ce serveur')],
     'listes': {}},

    # ------------------------------------------------------------------ applications (conteneurs officiels, dernière version)
    {'cle': 'glpi', 'titre': 'GLPI (parc et assistance)', 'groupe': 'Autres applications', 'icone': 'appli', 'app': True,
     'ns7': '(application tierce)',
     'resume': 'GLPI, dernière version (image officielle glpi/glpi) : gestion du parc informatique, assistance (tickets), '
               'inventaire natif des postes, contrats, licences ; base MariaDB dédiée, tâches planifiées, mise à jour automatique.',
     'paquets': [], 'services': ['mcie-glpi-pod'], 'requiert': ['web', 'conteneurs'],
     'reglages': [C('nom', 'Adresse (nom DNS)', 'texte', '', 'vide : glpi.DOMAINE'),
                  C('acces', 'Accessible depuis', 'choix', 'vert', '', choix=ZONES_ACCES)],
     'listes': {}},

    {'cle': 'ocs', 'titre': 'OCS Inventory', 'groupe': 'Autres applications', 'icone': 'appli', 'app': True,
     'ns7': '(application tierce)',
     'resume': 'OCS Inventory NG, dernière version (image officielle) : inventaire matériel et logiciel automatique des postes '
               'Windows, Linux et macOS par agent, télédéploiement ; relié à GLPI par le plugin OCS.',
     'paquets': [], 'services': ['mcie-ocs-pod'], 'requiert': ['web', 'conteneurs'],
     'reglages': [C('nom', 'Adresse (nom DNS)', 'texte', '', 'vide : ocs.DOMAINE'),
                  C('acces', 'Accessible depuis', 'choix', 'vert', 'les agents des postes doivent pouvoir joindre cette adresse', choix=ZONES_ACCES)],
     'listes': {}},

    {'cle': 'zabbix', 'titre': 'Zabbix (supervision)', 'groupe': 'Autres applications', 'icone': 'appli', 'app': True,
     'ns7': '(application tierce)',
     'resume': 'Zabbix 8.0 LTS (images officielles) : supervision des serveurs, du réseau, du NAS, des imprimantes (agent, SNMP), '
               'tableaux de bord, alertes ; agent Zabbix (paquet Debian) installé sur ce serveur.',
     'paquets': ['zabbix-agent'], 'services': ['mcie-zabbix-pod', 'zabbix-agent'], 'requiert': ['web', 'conteneurs'],
     'ports': [('10051', 'tcp', 'Zabbix (agents actifs, proxys)')], 'zones': 'vert',
     'reglages': [C('nom', 'Adresse (nom DNS)', 'texte', '', 'vide : zabbix.DOMAINE'),
                  C('acces', 'Accessible depuis', 'choix', 'vert', '', choix=ZONES_ACCES),
                  C('version', 'Version de Zabbix', 'choix', '8.0', 'LTS : 5 ans de support', choix=[('8.0', '8.0 LTS (conseillée)'), ('7.0', '7.0 LTS')])],
     'listes': {}},

    {'cle': 'kanboard', 'titre': 'Kanboard (projets)', 'groupe': 'Autres applications', 'icone': 'appli', 'app': True,
     'ns7': '(application tierce)',
     'resume': 'Kanboard, dernière version (image officielle) : gestion de projets en tableaux Kanban, tâches, sous-tâches, '
               'échéances, rapports ; léger et simple.',
     'paquets': [], 'services': ['mcie-kanboard'], 'requiert': ['web', 'conteneurs'],
     'reglages': [C('nom', 'Adresse (nom DNS)', 'texte', '', 'vide : kanboard.DOMAINE'),
                  C('acces', 'Accessible depuis', 'choix', 'vert', '', choix=ZONES_ACCES)],
     'listes': {}},

    {'cle': 'nextcloud', 'titre': 'Nextcloud Hub (cloud amélioré)', 'groupe': 'Autres applications', 'icone': 'appli', 'app': True,
     'ns7': 'Nextcloud, Collabora Online',
     'resume': 'Nextcloud Hub, dernière version, en version renforcée : cache Redis, tâches de fond par cron, MariaDB dédiée, '
               'Nextcloud Office (Collabora) pour éditer les documents en ligne, agendas, contacts, Deck, notes, double authentification, '
               'français par défaut ; mises à jour automatiques et sauvegarde de la base.',
     'paquets': [], 'services': ['mcie-nextcloud-pod'], 'requiert': ['web', 'conteneurs'],
     'reglages': [C('nom', 'Adresse (nom DNS)', 'texte', '', 'vide : cloud.DOMAINE'),
                  C('acces', 'Accessible depuis', 'choix', 'tous', 'tout le monde : accès depuis Internet et les téléphones', choix=ZONES_ACCES),
                  C('office', 'Nextcloud Office (Collabora) : édition des documents en ligne', 'bool', True, 'adresse office.DOMAINE'),
                  C('nom_office', 'Adresse de Nextcloud Office', 'texte', '', 'vide : office.DOMAINE'),
                  C('quota', 'Quota par défaut des utilisateurs', 'texte', '20 GB', 'ex. 5 GB, 50 GB, none (illimité)'),
                  C('applis', 'Applications Nextcloud installées', 'texte', 'calendar, contacts, tasks, deck, notes, twofactor_totp, groupfolders',
                    'noms des applications de l\'App Store Nextcloud')],
     'listes': {}},


    # ------------------------------------------------------------------ serveurs web, Java, PHP et bases (2.0)
    {'cle': 'php', 'titre': 'PHP (versions 7.4 à 8.5)', 'groupe': 'Serveurs web et bases de données', 'icone': 'web',
     'ns7': 'PHP 7.x (Software Collections)',
     'resume': 'Plusieurs versions de PHP côte à côte, chacune avec son PHP-FPM : 8.4 de Debian 13, et 7.4, 8.0, 8.1, 8.2, 8.3, 8.5 '
               'depuis le dépôt d\'Ondřej Surý (ajouté seulement si vous en cochez une). Chaque site Apache ou Nginx choisit sa version.',
     'paquets_fn': paquets_php, 'services_fn': lambda r: ['php%s-fpm' % v for v in versions_php(r)],
     'reglages': [C('v' + v.replace('.', ''), 'PHP %s (%s)' % (v, PHP_FIN[v]), 'bool', v == PHP_DEBIAN) for v in VERSIONS_PHP] + [
         C('defaut', 'Version par défaut', 'choix', PHP_DEBIAN, 'commande « php » et sites réglés sur « version par défaut »', choix=[(v, 'PHP %s' % v) for v in VERSIONS_PHP]),
         C('extensions', 'Extensions supplémentaires', 'texte', '', 'ex. ldap soap pgsql apcu redis imagick (installées pour chaque version)'),
         C('memoire', 'memory_limit', 'texte', '256M'), C('envoi', 'upload_max_filesize et post_max_size', 'texte', '64M'),
         C('duree', 'max_execution_time (secondes)', 'entier', 120, mini=10, maxi=3600)],
     'listes': {}},

    {'cle': 'nginx', 'titre': 'Nginx', 'groupe': 'Serveurs web et bases de données', 'icone': 'web', 'ns7': '(nouveau)',
     'resume': 'Serveur web Nginx 1.26 de Debian 13 : sites statiques ou PHP (version au choix), proxy inverse avec WebSocket, HTTPS. '
               'Avec Apache sur la même machine, Nginx écoute sur d\'autres ports (8081 et 8444 par défaut).',
     'paquets': ['nginx'], 'services': ['nginx'],
     'ports': [('port_http', 'tcp', 'HTTP'), ('port_https', 'tcp', 'HTTPS')], 'zones': 'tous',
     'reglages': [C('port_http', 'Port HTTP', 'port', 8081, '80 seulement si Apache n\'est pas installé'),
                  C('port_https', 'Port HTTPS', 'port', 8444, '443 seulement si Apache n\'est pas installé'),
                  C('rediriger_https', 'Rediriger HTTP vers HTTPS', 'bool', True)],
     'listes': {'sites': {'titre': 'Sites Nginx', 'id': 'nom', 'champs': [
         C('nom', 'Nom du site', 'fqdn', '', 'ex. app.inframcie.fr', requis=True),
         C('alias', 'Autres noms', 'fqdns', ''),
         C('dossier', 'Dossier', 'chemin', '', 'vide : /var/www/nginx/NOM'),
         C('cible', 'ou proxy inverse vers', 'url', '', 'ex. http://127.0.0.1:3000 (vide : fichiers du dossier)'),
         C('php', 'PHP', 'choix', '', '', choix=CHOIX_PHP),
         C('https', 'HTTPS', 'bool', True),
         C('acces', 'Accessible depuis', 'choix', 'tous', '', choix=ZONES_ACCES),
     ]}}},

    {'cle': 'tomcat', 'titre': 'Apache Tomcat', 'groupe': 'Serveurs web et bases de données', 'icone': 'web', 'ns7': '(nouveau)',
     'resume': 'Serveur d\'applications Java Tomcat 10.1 ou 11 de Debian 13 (OpenJDK 21) : déposez vos fichiers .war ou utilisez '
               'le gestionnaire web. Publié en HTTPS par Apache sous son propre nom (tomcat.DOMAINE).',
     'paquets_fn': lambda r: ['tomcat%s' % r.get('version', '10')] + (['tomcat%s-admin' % r.get('version', '10')] if r.get('gestionnaire') else []),
     'services_fn': lambda r: ['tomcat%s' % r.get('version', '10')], 'requiert': ['web'],
     'reglages': [C('version', 'Version', 'choix', '10', '', choix=[('10', 'Tomcat 10.1 (Jakarta EE 10)'), ('11', 'Tomcat 11 (Jakarta EE 11)')]),
                  C('nom', 'Adresse (nom DNS)', 'texte', '', 'vide : tomcat.DOMAINE'),
                  C('acces', 'Accessible depuis', 'choix', 'vert', '', choix=ZONES_ACCES),
                  C('port', 'Port interne (127.0.0.1)', 'port', 8080),
                  C('memoire', 'Mémoire maximale de Java (Mo)', 'entier', 768, mini=128, maxi=65536),
                  C('gestionnaire', 'Gestionnaire web (Manager et Host Manager)', 'bool', True)],
     'listes': {}},

    {'cle': 'mariadb10', 'titre': 'MariaDB 10.11 LTS', 'groupe': 'Serveurs web et bases de données', 'icone': 'bdd', 'ns7': 'MariaDB 10 (Software Collections)',
     'resume': 'MariaDB 10.11 LTS (support jusqu\'en février 2028) pour les applications qui ne fonctionnent pas encore avec la 11.8 de Debian 13 : '
               'image officielle MariaDB en conteneur, mise à jour de sécurité chaque nuit, port 3307 pour cohabiter avec la 11.8.',
     'paquets': [], 'services': ['mcie-mariadb10-db'], 'requiert': ['conteneurs'], 'quadlet': True,
     'ports_option': {'reseau': [('port', 'tcp', 'MariaDB 10.11')]}, 'zones': 'vert',
     'reglages': [C('port', 'Port', 'port', 3307, '3306 seulement si MariaDB 11.8 n\'est pas installé'),
                  C('reseau', 'Accessible depuis le réseau local', 'bool', False)],
     'listes': {'bases': {'titre': 'Bases et comptes', 'id': 'nom', 'champs': [
         C('nom', 'Nom de la base', 'nom', '', 'lettres, chiffres, souligné', requis=True),
         C('utilisateur', 'Compte', 'nom', '', 'vide : même nom que la base'),
         C('mdp', 'Mot de passe', 'mdp', '', 'vide : généré (affiché dans la liste)')]}}},

    {'cle': 'phpmyadmin', 'titre': 'phpMyAdmin', 'groupe': 'Serveurs web et bases de données', 'icone': 'bdd', 'ns7': 'phpMyAdmin',
     'resume': 'phpMyAdmin 5.2 de Debian 13 pour gérer MariaDB 11.8 et MariaDB 10.11 depuis le navigateur : https://SERVEUR/phpmyadmin, '
               'en HTTPS seulement, réservé aux zones choisies.',
     'paquets': ['phpmyadmin', 'dbconfig-no-thanks'], 'services': [], 'requiert': ['web', 'php'],
     'reglages': [C('acces', 'Accessible depuis', 'choix', 'vert', '', choix=ZONES_ACCES)],
     'listes': {}},

    # ------------------------------------------------------------------ applications MCIE embarquées (2.0)
    # ------------------------------------------------------------------ exploitation
    {'cle': 'sauvegarde', 'titre': 'Sauvegarde', 'groupe': 'Exploitation', 'icone': 'sauvegarde', 'actif_defaut': True,
     'ns7': 'Backup (configuration + data: Duplicity, Restic, rsync; USB, NFS, CIFS, SFTP, S3, B2, WebDAV)',
     'resume': 'Sauvegarde restic chiffrée, dédupliquée et incrémentale : configuration, dossiers partagés, sites, bases de données ; '
               'vers un disque USB, un NAS (SFTP, SMB monté), un serveur REST ou S3 ; rétention, vérification, restauration.',
     'paquets': ['restic', 'rsync', 'cifs-utils'], 'services': [],
     'reglages': [
         C('destination', 'Destination', 'texte', '/srv/sauvegardes/restic', 'dossier (disque USB monté), sftp:sauve@nas:/volume1/mcie, '
           'rest:https://…, s3:https://…/compartiment'),
         C('mdp', 'Mot de passe du dépôt (chiffrement)', 'mdp', '', 'vide : généré et gardé dans /etc/mcie-server/restic.mdp — notez-le ailleurs !'),
         C('heure', 'Sauvegarde quotidienne à', 'texte', '02:30'),
         C('dossiers', 'Dossiers sauvegardés', 'texte_long', '/etc\n/srv\n/home\n/var/www\n/var/lib/mcie-server\n/root', '', lignes=6),
         C('exclusions', 'Exclusions', 'texte_long', '*.tmp\n/srv/sauvegardes\n**/.corbeille', '', lignes=3),
         C('bdd', 'Exporter les bases de données avant la sauvegarde', 'bool', True),
         C('jours', 'Garder : sauvegardes quotidiennes', 'entier', 7, '', mini=0, maxi=365),
         C('semaines', 'Garder : hebdomadaires', 'entier', 4, '', mini=0, maxi=520),
         C('mois', 'Garder : mensuelles', 'entier', 12, '', mini=0, maxi=240),
         C('verifier', 'Vérification hebdomadaire du dépôt (restic check)', 'bool', True),
         C('alerte', 'Prévenir par e-mail en cas d\'échec', 'bool', True),
     ],
     'listes': {}},

    {'cle': 'antivirus', 'titre': 'Antivirus', 'groupe': 'Exploitation', 'icone': 'antivirus', 'ns7': 'Antivirus (ClamAV)',
     'resume': 'ClamAV : signatures mises à jour plusieurs fois par jour, analyse planifiée des dossiers partagés '
               'et des sites, mise en quarantaine, rapport par e-mail.',
     'paquets': ['clamav', 'clamav-daemon', 'clamav-freshclam'], 'services': ['clamav-freshclam', 'clamav-daemon'],
     'reglages': [
         C('dossiers', 'Dossiers analysés', 'texte_long', '/srv/partages\n/home\n/var/www', '', lignes=4),
         C('jour', 'Analyse hebdomadaire le', 'choix', 'Sun', '', choix=[('Mon', 'lundi'), ('Tue', 'mardi'), ('Wed', 'mercredi'), ('Thu', 'jeudi'), ('Fri', 'vendredi'), ('Sat', 'samedi'), ('Sun', 'dimanche')]),
         C('heure', 'à', 'texte', '03:15'),
         C('quarantaine', 'Mettre les fichiers infectés en quarantaine', 'bool', True, '/var/lib/mcie-server/quarantaine'),
     ],
     'listes': {}},

    {'cle': 'onduleur', 'titre': 'Onduleur (UPS)', 'groupe': 'Exploitation', 'icone': 'onduleur', 'ns7': 'UPS (NUT)',
     'resume': 'NUT : surveillance de l\'onduleur (USB ou réseau), arrêt propre du serveur sur batterie faible, '
               'serveur NUT pour les autres machines (NAS Synology compris).',
     'paquets': ['nut'], 'services_mode': {'standalone': ['nut-server', 'nut-monitor'], 'netserver': ['nut-server', 'nut-monitor'], 'netclient': ['nut-monitor']},
     'ports_mode': {'netserver': [('3493', 'tcp', 'NUT')]}, 'zones': 'vert',
     'reglages': [
         C('mode', 'Mode', 'choix', 'standalone', '', choix=[('standalone', 'onduleur branché sur ce serveur'),
           ('netserver', 'branché ici, partagé sur le réseau'), ('netclient', 'onduleur d\'un autre serveur NUT')]),
         C('pilote', 'Pilote', 'texte', 'usbhid-ups', 'usbhid-ups (USB, la plupart), blazer_usb, nutdrv_qx, snmp-ups…'),
         C('port', 'Port', 'texte', 'auto'),
         C('nom', 'Nom de l\'onduleur', 'nom', 'ups'),
         C('serveur', 'Serveur NUT distant (mode client)', 'texte', '', 'ex. ups@192.168.0.2'),
         C('utilisateur', 'Compte NUT', 'nom', 'monuser', 'monuser : celui attendu par les NAS Synology'),
         C('mdp', 'Mot de passe NUT', 'mdp', 'secret', 'secret : celui attendu par les NAS Synology'),
         C('batterie', 'Arrêter le serveur à (% de batterie)', 'entier', 20, '', mini=5, maxi=90),
     ],
     'listes': {}},

    {'cle': 'snmp', 'titre': 'SNMP', 'groupe': 'Exploitation', 'icone': 'snmp', 'ns7': 'SNMP (net-snmp)',
     'resume': 'Agent SNMP en lecture seule pour les outils de supervision (Zabbix, LibreNMS, PRTG…) ; v2c ou v3 chiffré.',
     'paquets': ['snmpd'], 'services': ['snmpd'], 'ports': [('161', 'udp', 'SNMP')], 'zones': 'vert',
     'reglages': [C('communaute', 'Communauté (v2c, lecture seule)', 'nom', 'public'),
                  C('reseaux', 'Réseaux autorisés', 'cidrs', '', 'vide : réseaux verts'),
                  C('lieu', 'Emplacement', 'texte', ''), C('contact', 'Contact', 'texte', ''),
                  C('v3_utilisateur', 'Compte SNMP v3 (facultatif)', 'texte', ''), C('v3_mdp', 'Mot de passe v3 (8 caractères min.)', 'mdp', '')],
     'listes': {}},

    {'cle': 'supervision', 'titre': 'Statistiques et bande passante', 'groupe': 'Exploitation', 'icone': 'graphique', 'actif_defaut': True,
     'ns7': 'Statistics (collectd), Bandwidth monitor (ntopng), Report',
     'resume': 'vnStat : consommation réseau par interface (heure, jour, mois) ; graphiques de charge, mémoire, disques et '
               'températures dans le tableau de bord ; rapport mensuel par e-mail.',
     'paquets': ['vnstat', 'lm-sensors', 'smartmontools'], 'services': ['vnstat'],
     'reglages': [C('rapport', 'Rapport mensuel par e-mail', 'bool', False), C('smart', 'Surveillance SMART des disques', 'bool', True)],
     'listes': {}},

    {'cle': 'majauto', 'titre': 'Mises à jour automatiques', 'groupe': 'Exploitation', 'icone': 'maj', 'actif_defaut': True,
     'ns7': 'Software center (automatic updates, yum-cron)',
     'resume': 'unattended-upgrades : correctifs de sécurité Debian installés chaque nuit, redémarrage automatique facultatif, '
               'rapport par e-mail.',
     'paquets': ['unattended-upgrades', 'apt-listchanges', 'needrestart'], 'services': [],
     'reglages': [C('toutes', 'Installer aussi les mises à jour non liées à la sécurité', 'bool', False),
                  C('redemarrer', 'Redémarrer automatiquement si nécessaire', 'bool', False),
                  C('heure_redemarrage', 'à', 'texte', '04:00'),
                  C('nettoyer', 'Supprimer les paquets devenus inutiles', 'bool', True)],
     'listes': {}},
]
for _c, _s, _t, _p, _r in APPLIS_MCIE:
    CATALOGUE.insert(next(i for i, m in enumerate(CATALOGUE) if m['groupe'] == 'Autres applications'), {
        'cle': _c, 'titre': _t, 'groupe': 'Applications MCIE', 'icone': 'appli', 'mcie': _s, 'port_mcie': _p, 'ns7': '(application MCIE)',
        'resume': '%s : %s Installée depuis MCIE Server, sans connexion à GitHub ; portail https://SERVEUR:%d.' % (_t, _r, _p),
        'paquets': [], 'services': [_s] + (['%s-relais' % _s] if _c == 'mcie_visio' else []),
        'ports': [(str(_p), 'tcp', 'portail')] + ([('3478', 'tcp+udp', 'relais vidéo'), ('49160-49400', 'udp', 'vidéo relayée')] if _c == 'mcie_visio' else []),
        'zones': 'vert',
        'reglages': [C('acces', 'Accessible depuis', 'choix', 'vert', 'qui peut ouvrir le portail', choix=ZONES_ACCES),
                     C('organisation', 'Organisation', 'texte', '', 'vide : celle du serveur ; utilisée à la première installation')] + (
            [C('ip_publique', 'Adresse IP publique', 'ip4', '', 'pour des participants sur Internet, derrière une box ; puis « Mettre à jour »')] if _c == 'mcie_visio' else []),
        'listes': {}})
MCIE_PAR_CLE = {c: s for c, s, _t, _p, _r in APPLIS_MCIE}

PAR_CLE = {m['cle']: m for m in CATALOGUE}
GROUPES = []
for _m in CATALOGUE:
    if _m['groupe'] not in GROUPES:
        GROUPES.append(_m['groupe'])


def valeurs_defaut(m):
    return {c['cle']: c['defaut'] for c in m['reglages']}


def completer(cfg):
    """Ajoute à la configuration les modules et réglages manquants (nouvelle version, nouveau module)."""
    mods = cfg.setdefault('modules', {})
    for m in CATALOGUE:
        d = mods.setdefault(m['cle'], {})
        d.setdefault('actif', bool(m.get('actif_defaut')))
        d.setdefault('installe', False)
        r = d.setdefault('reglages', {})
        for k, v in valeurs_defaut(m).items():
            r.setdefault(k, copy.deepcopy(v))
        l = d.setdefault('listes', {})
        for k in m['listes']:
            l.setdefault(k, [])
    for el in mods.get('web', {}).get('listes', {}).get('sites', []):
        if isinstance(el.get('php'), bool):
            el['php'] = 'defaut' if el['php'] else ''
    return cfg


def reglage(cfg, mod, cle, defaut=None):
    return cfg['modules'].get(mod, {}).get('reglages', {}).get(cle, defaut)


def actif(cfg, mod):
    return bool(cfg['modules'].get(mod, {}).get('actif'))


def liste(cfg, mod, nom):
    return cfg['modules'].get(mod, {}).get('listes', {}).get(nom, [])


def _option_actives(m, r):
    return [o for o in (m.get('paquets_option') or {}) if r.get(o)]


def paquets(m, r):
    """Paquets Debian nécessaires au module avec ses réglages actuels."""
    p = list(m.get('paquets', []))
    if m.get('paquets_fn'):
        p += m['paquets_fn'](r)
    p += (m.get('paquets_mode') or {}).get(r.get('mode'), [])
    for o, lst in (m.get('paquets_option') or {}).items():
        if r.get(o):
            p += lst
    return sorted(set(p))


def services(m, r):
    s = list(m.get('services', []))
    if m.get('services_fn'):
        s += m['services_fn'](r)
    s += (m.get('services_mode') or {}).get(r.get('mode'), [])
    for o, lst in (m.get('services_option') or {}).items():
        if r.get(o):
            s += lst
    return list(dict.fromkeys(s))


def ports(m, r):
    """Ports ouverts par le module : liste de (ports, proto, libellé, zones)."""
    out = []
    lst = list(m.get('ports', [])) + list((m.get('ports_mode') or {}).get(r.get('mode'), []))
    for o, l2 in (m.get('ports_option') or {}).items():
        if r.get(o):
            lst += l2
    zones = r.get('acces') or m.get('zones', 'vert')
    for p, proto, lib in lst:
        if not str(p)[0].isdigit():
            p = str(r.get(p, ''))
        if proto == 'proto':
            proto = r.get('proto', 'udp')
        if p:
            out.append((str(p), proto, lib, zones))
    return out


def avec_dependances(cles):
    """Ajoute les modules requis (ex. une application demande « Serveur web » et « Conteneurs »), sans doublon, dépendances d'abord."""
    out = []
    for c in cles:
        for d in PAR_CLE[c].get('requiert', []) if c in PAR_CLE else []:
            if d not in out:
                out.append(d)
        if c not in out:
            out.append(c)
    return out
