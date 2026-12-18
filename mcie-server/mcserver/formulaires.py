# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : formulaires et tableaux produits automatiquement à partir des descriptions de champs (modules.py)."""
import ipaddress

from .core import Invalide, mdp_aleatoire, valider
from .ui import case, champ, e, form, liste, zone


def widget(c, val, prefixe=''):
    nom = prefixe + c['cle']
    lib = c['lib'] + (' *' if c.get('requis') else '')
    t = c['typ']
    if t == 'bool':
        return case(nom, c['lib'], bool(val), c.get('aide', ''))
    if t == 'choix':
        return liste(nom, lib, c['choix'], val if val not in (None, '') else c['defaut'], c.get('aide', ''))
    if t in ('texte_long', 'domaines'):
        return zone(nom, lib, val or '', c.get('lignes', 4), c.get('aide', ''))
    if t == 'mdp':
        return champ(nom, lib, val or '', 'password', c.get('aide', ''), autocomplete='new-password')
    if t in ('entier', 'port'):
        return champ(nom, lib, '' if val in (None, '') else val, 'number', c.get('aide', ''))
    return champ(nom, lib, val if val is not None else '', 'text', c.get('aide', ''), ph=c.get('ph', ''))


def formulaire(champs, valeurs, prefixe=''):
    simples = [c for c in champs if c['typ'] != 'bool']
    cases = [c for c in champs if c['typ'] == 'bool']
    h = '<div class="row">%s</div>' % ''.join(widget(c, valeurs.get(c['cle']), prefixe) for c in simples if c['typ'] not in ('texte_long', 'domaines'))
    h += ''.join(widget(c, valeurs.get(c['cle']), prefixe) for c in simples if c['typ'] in ('texte_long', 'domaines'))
    h += ''.join(widget(c, valeurs.get(c['cle']), prefixe) for c in cases)
    return h


def lire_formulaire(champs, f, prefixe='', ancien=None):
    """Valide les champs envoyés ; un mot de passe laissé vide garde l'ancien."""
    out = {}
    for c in champs:
        brut = f.get(prefixe + c['cle'], '')
        if c['typ'] == 'mdp' and not brut and ancien is not None:
            out[c['cle']] = ancien.get(c['cle'], '')
            continue
        v = valider(c['typ'], brut, c['lib'], c.get('choix'), c.get('mini'), c.get('maxi'), vide=not c.get('requis'))
        out[c['cle']] = v
    return out


def tableau(spec, elements, sess, action, nom_liste, extra_cols=None, masquer=('mdp', 'pppoe_mdp', 'cle_publique')):
    """Tableau d'une liste + formulaire d'ajout replié ; chaque ligne a « Modifier » et « Supprimer »."""
    cols = [c for c in spec['champs'] if c['cle'] not in masquer and c['typ'] not in ('texte_long',)][:6]
    h = '<h3>%s</h3>' % e(spec['titre'])
    if elements:
        h += '<table class="tbl"><tr>%s%s<th></th></tr>' % (''.join('<th>%s</th>' % e(c['lib']) for c in cols),
                                                            ''.join('<th>%s</th>' % e(t) for t, _ in (extra_cols or [])))
        for el in elements:
            cel = []
            for c in cols:
                v = el.get(c['cle'], '')
                if c['typ'] == 'bool':
                    v = '✓' if v else '—'
                elif c['typ'] == 'choix':
                    v = dict((k, l) for k, l in c['choix']).get(v, v)
                cel.append('<td>%s</td>' % e(v))
            ex = ''.join('<td>%s</td>' % fn(el) for _, fn in (extra_cols or []))
            ident = el.get(spec['id'], '')
            mod = ('<details><summary class="btn sec mini inl">Modifier</summary><div class="card gauche">%s</div></details>'
                   % form(action, sess, '<input type="hidden" name="do" value="modifier"><input type="hidden" name="liste" value="%s">'
                          '<input type="hidden" name="ident" value="%s">%s' % (e(nom_liste), e(ident), formulaire(spec['champs'], el, 'x_')), 'Enregistrer'))
            sup = form(action, sess, '<input type="hidden" name="do" value="supprimer"><input type="hidden" name="liste" value="%s">'
                       '<input type="hidden" name="ident" value="%s">' % (e(nom_liste), e(ident)), 'Supprimer',
                       confirm='Supprimer « %s » ?' % ident, cls='danger mini', inline=True)
            h += '<tr>%s%s<td class="act">%s %s</td></tr>' % (''.join(cel), ex, mod, sup)
        h += '</table>'
    else:
        h += '<p class="help">Aucun élément.</p>'
    h += '<details class="ajout"><summary>Ajouter</summary>%s</details>' % form(
        action, sess, '<input type="hidden" name="do" value="ajouter"><input type="hidden" name="liste" value="%s">%s' % (
            e(nom_liste), formulaire(spec['champs'], {c['cle']: c['defaut'] for c in spec['champs']}, 'x_')), 'Ajouter')
    return h


def ip_libre(reseau, prises):
    n = ipaddress.ip_network(reseau, strict=False)
    hotes = n.hosts()
    next(hotes)  # la première adresse est celle du serveur
    for h in hotes:
        if str(h) not in prises:
            return str(h)
    raise Invalide('Plus d\'adresse libre dans %s.' % reseau)


def editer_liste(cfg_mod, spec, nom_liste, f, completer=None):
    """Ajout, modification ou suppression d'un élément de liste. Renvoie le message."""
    lst = cfg_mod['listes'].setdefault(nom_liste, [])
    do = f.get('do')
    ident = f.get('ident', '')
    if do == 'supprimer':
        avant = len(lst)
        lst[:] = [x for x in lst if str(x.get(spec['id'])) != ident]
        return '« %s » supprimé.' % ident if len(lst) < avant else 'Élément introuvable.'
    ancien = next((x for x in lst if str(x.get(spec['id'])) == ident), None) if do == 'modifier' else None
    el = lire_formulaire(spec['champs'], f, 'x_', ancien)
    for c in spec['champs']:
        if c['typ'] == 'mdp' and not el.get(c['cle']) and c['cle'] == 'mdp' and nom_liste in ('bases', 'comptes'):
            el[c['cle']] = mdp_aleatoire(16)
    if completer:
        completer(el, lst, ancien)
    cle = str(el.get(spec['id']))
    if any(str(x.get(spec['id'])) == cle for x in lst if x is not ancien):
        raise Invalide('« %s » existe déjà.' % cle)
    if ancien is not None:
        lst[lst.index(ancien)] = el
        return '« %s » modifié.' % cle
    lst.append(el)
    return '« %s » ajouté.' % cle
