# -*- coding: utf-8 -*-
"""Construit les guides MCIE Server : Markdown (GitHub), HTML autonome et PDF.

    python3 docs/outils/construire.py [--sans-pdf]

Sources : docs/outils/sources/*.md ({{VERSION}}), PROJET.md (rapport de projet) ; images : docs/images/.
Sorties : docs/*.md, docs/html/*.html (+ index.html), docs/pdf/*.pdf, docs/txt/*.txt.
"""
import base64, datetime, html as H, io, os, re, sys

import markdown

ICI = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.dirname(ICI)
RACINE = os.path.dirname(DOCS)
VERSION = re.search(r"^VERSION = '(.+)'", open(os.path.join(RACINE, 'mcie-server', 'mcserver', 'core.py'), encoding='utf-8').read(), re.M).group(1)
MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']
AUJ = datetime.date.today()
DATE = '%d %s %d' % (AUJ.day, MOIS[AUJ.month - 1], AUJ.year)
PREFIXE = 'mcie-server-'
CSS = open(os.path.join(ICI, 'style.css'), encoding='utf-8').read()


def lire(chemin):
    t = open(chemin, encoding='utf-8').read().replace('{{VERSION}}', VERSION)
    meta = {}
    m = re.match(r'^---\n(.*?)\n---\n', t, re.S)
    if m:
        for l in m.group(1).splitlines():
            k, _, v = l.partition(':')
            meta[k.strip()] = v.strip()
        t = t[m.end():]
    return meta, t.strip() + '\n'


_CACHE = {}


def image(nom):
    if nom in _CACHE:
        return _CACHE[nom]
    chemin = os.path.join(DOCS, 'images', nom)
    if nom.endswith('.svg'):
        r = 'data:image/svg+xml;base64,' + base64.b64encode(open(chemin, 'rb').read()).decode()
    else:
        from PIL import Image
        im = Image.open(chemin).convert('RGB')
        if im.width > 1400:
            im = im.resize((1400, int(im.height * 1400 / im.width)))
        if im.height > 2600:
            im = im.crop((0, 0, im.width, 2600))
        b = io.BytesIO()
        im.save(b, 'JPEG', quality=82, optimize=True)
        r = 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()
    _CACHE[nom] = r
    return r


def slug(v, sep):
    import unicodedata
    v = unicodedata.normalize('NFKD', v).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', sep, v).strip(sep)


def md_html(t, pid=''):
    corps = markdown.markdown(t, extensions=['tables', 'fenced_code', 'toc', 'sane_lists', 'attr_list'],
                              extension_configs={'toc': {'permalink': False, 'slugify': slug}})
    corps = re.sub(r'<p><img alt="([^"]*)" src="images/([^"]+)" ?/?></p>',
                   lambda m: '<figure><img alt="%s" src="%s"><figcaption>%s</figcaption></figure>' % (m.group(1), image(m.group(2)), m.group(1)), corps)
    corps = corps.replace('<blockquote>', '<div class="encadre">').replace('</blockquote>', '</div>')
    corps = corps.replace('<table>', '<div class="tw"><table>').replace('</table>', '</table></div>')
    if pid:
        corps = re.sub(r' id="([^"]+)"', lambda m: ' id="%s%s"' % (pid, m.group(1)), corps)
        corps = re.sub(r'href="#([^"]+)"', lambda m: 'href="#%s%s"' % (pid, m.group(1)), corps)
    return corps


def sommaire(corps):
    L = ['<li class="n%s"><a href="#%s">%s</a></li>' % (n, i, re.sub('<[^>]+>', '', t)) for n, i, t in re.findall(r'<h([12]) id="([^"]+)">(.*?)</h\1>', corps)]
    return '<ul class="sommaire">%s</ul>' % ''.join(L)


def cote(guides, actuel=''):
    li = ''.join('<li%s><a href="%s.html"><span class="mnum2">%s</span> %s</a></li>' % (
        ' class="ici"' if b == actuel else '', b, m['numero'], H.escape(m['titre'])) for b, m, _ in guides)
    return ('<ul class="guides"><li><a href="index.html"><b>Accueil de la documentation</b></a></li>'
            '<li><a href="%srapport-projet.html"><b>Rapport de projet</b></a></li><li><a href="%sguide-complet.html"><b>Guide complet</b></a></li>'
            '<li class="sep">Les guides</li>%s</ul>') % (PREFIXE, PREFIXE, li)


def page(titre, sous, etiquette, corps, image_couv, nav='', bas=''):
    corps = re.sub(r'<h1[^>]*>.*?</h1>', '', corps, count=1)
    som = sommaire(corps)
    couv = ('<section class="couverture"><div class="bandeau"></div><div class="marque">MCIE Server pour Debian 13</div>'
            '<div class="num">%s</div><h1 class="titre">%s</h1><p class="sous">%s</p><img class="couv-img" alt="" src="%s">'
            '<div class="pied"><b>Version %s</b> — MCIE Server pour Debian 13 « trixie » · successeur libre de NethServer 7 · licence GPL-3.0<br>'
            '%s — Serge Martins · Martins &amp; Cie · inframcie.fr · github.com/mcie-project/mcie-server</div></section>'
            % (H.escape(etiquette), H.escape(titre), H.escape(sous), image(image_couv), VERSION, DATE))
    return ('<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>%s — MCIE Server %s</title><style>%s</style></head><body><nav class="cote"><div class="cote-titre">MCIE Server %s<br>'
            '<small>pour Debian 13</small></div>%s<div class="cote-som">%s</div></nav><main data-titre="%s">%s<section class="som-page">'
            '<h2 class="nonum">Sommaire</h2>%s</section>%s%s<p class="haut"><a href="#">↑ Haut de page</a></p></main></body></html>'
            % (H.escape(titre), VERSION, CSS, VERSION, nav, som, H.escape(titre), couv, som, corps, bas))


def main():
    for d in ('html', 'pdf', 'txt'):
        os.makedirs(os.path.join(DOCS, d), exist_ok=True)
    src = os.path.join(ICI, 'sources')
    guides = []
    for n in sorted(os.listdir(src), key=lambda x: int(x.split('-')[0])):
        if n.endswith('.md'):
            meta, t = lire(os.path.join(src, n))
            guides.append((PREFIXE + n[:-3], meta, t))
    sorties = {}
    for i, (b, m, t) in enumerate(guides):
        ent = '> **MCIE Server %s** · Guide %s · %s · [PDF](pdf/%s.pdf) · [HTML](html/%s.html)\n\n' % (VERSION, m['numero'], DATE, b, b)
        open(os.path.join(DOCS, b + '.md'), 'w', encoding='utf-8').write(ent + t)
        open(os.path.join(DOCS, 'txt', b + '.txt'), 'w', encoding='utf-8').write(re.sub(r'!\[[^\]]*\]\([^)]*\)\n?', '', t))
        prec = guides[i - 1] if i else None
        suiv = guides[i + 1] if i + 1 < len(guides) else None
        bas = '<nav class="nav-bas">%s%s</nav>' % (
            '<a class="prec" href="%s.html">← Guide %s : %s</a>' % (prec[0], prec[1]['numero'], H.escape(prec[1]['titre'])) if prec else '<span></span>',
            '<a class="suiv" href="%s.html">Guide %s : %s →</a>' % (suiv[0], suiv[1]['numero'], H.escape(suiv[1]['titre'])) if suiv else
            '<a class="suiv" href="%sguide-complet.html">Guide complet →</a>' % PREFIXE)
        sorties[b] = page(m['titre'], m['sous'], 'Guide %s' % m['numero'], md_html(t), m.get('image', '01-architecture.svg'), cote(guides, b), bas)
    # guide complet
    tout = ''.join('<section class="partie">%s</section>' % md_html(t, 'g%s-' % m['numero']).replace(
        '<h1 id="g%s-' % m['numero'], '<h1 class="partie-titre" id="g%s-' % m['numero'], 1).replace('">%s</h1>' % H.escape(m['titre']), '">%s. %s</h1>' % (m['numero'], H.escape(m['titre'])), 1)
        for b, m, t in guides)
    sorties[PREFIXE + 'guide-complet'] = page('Guide complet', 'Tous les guides de MCIE Server en un seul document : installation, portail, réseau, annuaire, '
                                              'services, sécurité, exploitation, ISO, correspondance NethServer 7', 'Guides 0 à %d' % (len(guides) - 1),
                                              '<h1>x</h1>' + tout, '01-architecture.svg', cote(guides))
    # rapport de projet (PROJET.md)
    m, t = lire(os.path.join(RACINE, 'PROJET.md'))
    t = re.sub(r'\]\((docs/)?images/', '](images/', t)
    sorties[PREFIXE + 'rapport-projet'] = page('Rapport de projet', 'Pourquoi MCIE Server, comment il est construit, ce qu\'il modifie sur Debian 13, '
                                               'comment l\'exploiter', 'Rapport de projet', md_html(t), '01-architecture.svg', cote(guides))
    for b, h in sorties.items():
        open(os.path.join(DOCS, 'html', b + '.html'), 'w', encoding='utf-8').write(h)
    cartes = ''.join('<div class="carte"><h2><a href="%s.html">Guide %s — %s</a></h2><p>%s</p><p><a href="../pdf/%s.pdf">PDF</a> · '
                     '<a href="../%s.md">Markdown</a></p></div>' % (b, m['numero'], H.escape(m['titre']), H.escape(m['sous']), b, b) for b, m, t in guides)
    idx = ('<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
           '<title>Documentation MCIE Server %s</title><style>%s</style></head><body class="index"><nav class="cote"><div class="cote-titre">MCIE Server %s'
           '<br><small>pour Debian 13</small></div>%s</nav><main><section class="couverture"><div class="bandeau"></div><div class="marque">MCIE Server pour Debian 13'
           '</div><h1 class="titre">Documentation</h1><p class="sous">Version %s — %s. Guides en HTML (ce dossier), PDF (dossier pdf) et Markdown.</p>'
           '<img class="couv-img" alt="" src="%s"></section><div class="carte"><h2><a href="%sguide-complet.html">Guide complet</a></h2><p>Tous les guides en un '
           'seul document.</p><p><a href="../pdf/%sguide-complet.pdf">PDF</a></p></div><div class="carte"><h2><a href="%srapport-projet.html">Rapport de projet</a>'
           '</h2><p>Architecture, choix techniques, fichiers modifiés, sécurité, feuille de route.</p><p><a href="../pdf/%srapport-projet.pdf">PDF</a></p></div>%s'
           '</main></body></html>') % (VERSION, CSS, VERSION, cote(guides), VERSION, DATE, image('captures/tableau-de-bord.png'),
                                       PREFIXE, PREFIXE, PREFIXE, PREFIXE, cartes)
    open(os.path.join(DOCS, 'html', 'index.html'), 'w', encoding='utf-8').write(idx)
    print('HTML :', len(sorties) + 1)
    if '--sans-pdf' not in sys.argv:
        import weasyprint
        for b, h in sorties.items():
            weasyprint.HTML(string=h, base_url=os.path.join(DOCS, 'html')).write_pdf(os.path.join(DOCS, 'pdf', b + '.pdf'))
            print('PDF :', b)


if __name__ == '__main__':
    main()
