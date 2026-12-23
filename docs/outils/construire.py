# -*- coding: utf-8 -*-
"""Construit la documentation d'une application MCIE, comme pour MCIE Mail : guides numérotés en Markdown (GitHub),
HTML autonome, PDF et texte, guide complet, manuels, annexes et rapport de projet.

    python3 docs/outils/construire.py [--sans-pdf]

Réglages : docs/outils/projet.json. Sources : docs/outils/sources/NN-nom.md et annexe-nom.md ({{VERSION}}), PROJET.md.
Sorties : docs/PREFIXE-*.md, docs/html/*.html (+ index.html), docs/pdf/*.pdf, docs/txt/*.txt.
"""
import base64, datetime, html as H, io, json, os, re, sys

import markdown

ICI = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.dirname(ICI)
RACINE = os.path.dirname(DOCS)
P = json.load(open(os.path.join(ICI, 'projet.json'), encoding='utf-8'))
NOM, PREFIXE, SLUG = P['nom'], P['prefixe'], P['slug']
_v = re.search(r'^VERSION="(.+)"', open(os.path.join(RACINE, SLUG, 'install.sh'), encoding='utf-8').read(), re.M)
VERSION = _v.group(1) if _v else re.search(r"^VERSION = '(.+)'", open(os.path.join(RACINE, SLUG, 'mcserver', 'core.py'), encoding='utf-8').read(), re.M).group(1)
MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']
AUJ = datetime.date.today()
DATE = '%d %s %d' % (AUJ.day, MOIS[AUJ.month - 1], AUJ.year)
CSS = open(os.path.join(ICI, 'style.css'), encoding='utf-8').read().replace('@@NOM@@', NOM)
COUV = P.get('couverture', 'accueil.png')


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
    L = ['<li class="n%s"><a href="#%s">%s</a></li>' % (n, i, re.sub('<[^>]+>', '', t)) for n, i, t in re.findall(r'<h([12])[^>]*? id="([^"]+)"[^>]*>(.*?)</h\1>', corps)]
    return '<ul class="sommaire">%s</ul>' % ''.join(L)


def cote(guides, annexes, manuels, actuel=''):
    li = ''.join('<li%s><a href="%s.html"><span class="mnum2">%s</span> %s</a></li>' % (
        ' class="ici"' if b == actuel else '', b, m['numero'], H.escape(m['titre'])) for b, m, _ in guides)
    an = ''.join('<li%s><a href="%s.html">%s</a></li>' % (' class="ici"' if b == actuel else '', b, H.escape(m['titre'])) for b, m, _ in annexes)
    ma = ''.join('<li%s><a href="%s.html">%s</a></li>' % (' class="ici"' if b == actuel else '', b, H.escape(m['titre'])) for b, m in manuels)
    return ('<ul class="guides"><li><a href="index.html"><b>Accueil de la documentation</b></a></li>'
            '<li><a href="%srapport-projet.html"><b>Rapport de projet</b></a></li><li><a href="%sguide-complet.html"><b>Guide complet</b></a></li>'
            '<li class="sep">Les guides</li>%s%s%s</ul>') % (PREFIXE, PREFIXE, li, '<li class="sep">Annexes</li>' + an if an else '',
                                                           '<li class="sep">Manuels</li>' + ma if ma else '')


def page(titre, sous, etiquette, corps, image_couv, nav='', bas=''):
    corps = re.sub(r'<h1[^>]*>.*?</h1>', '', corps, count=1)
    som = sommaire(corps)
    couv = ('<section class="couverture"><div class="bandeau"></div><div class="marque">%s pour Debian 13</div>'
            '<div class="num">%s</div><h1 class="titre">%s</h1><p class="sous">%s</p><img class="couv-img" alt="" src="%s">'
            '<div class="pied"><b>Version %s</b> — %s pour Debian 13 « trixie » · licence %s<br>'
            '%s — Serge Martins · Martins &amp; Cie · inframcie.fr · github.com/mcie-project/%s</div></section>'
            % (NOM, H.escape(etiquette), H.escape(titre), H.escape(sous), image(image_couv), VERSION, NOM, P.get('licence', 'MIT'), DATE, SLUG))
    return ('<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>%s — %s %s</title><style>%s</style></head><body><nav class="cote"><div class="cote-titre">%s %s<br>'
            '<small>pour Debian 13</small></div>%s<div class="cote-som">%s</div></nav><main data-titre="%s">%s<section class="som-page">'
            '<h2 class="nonum">Sommaire</h2>%s</section>%s%s<p class="haut"><a href="#">↑ Haut de page</a></p></main></body></html>'
            % (H.escape(titre), NOM, VERSION, CSS, NOM, VERSION, nav, som, H.escape(titre), couv, som, corps, bas))


def partie(m, t, pid):
    return '<section class="partie">%s</section>' % md_html(t, pid).replace('<h1 id="%s' % pid, '<h1 class="partie-titre" id="%s' % pid, 1)


def main():
    import glob
    for d in ('html', 'pdf', 'txt'):
        os.makedirs(os.path.join(DOCS, d), exist_ok=True)
    for f in glob.glob(os.path.join(DOCS, PREFIXE + '*.md')) + glob.glob(os.path.join(DOCS, '*', PREFIXE + '*.*')):
        os.remove(f)   # anciennes sorties (un guide renommé ne doit pas rester)
    src = os.path.join(ICI, 'sources')
    guides, annexes = [], []
    for n in sorted(os.listdir(src)):
        if not n.endswith('.md'):
            continue
        meta, t = lire(os.path.join(src, n))
        (annexes if n.startswith('annexe-') else guides).append((PREFIXE + n[:-3], meta, t))
    guides.sort(key=lambda g: int(g[1]['numero']))
    manuels = [(PREFIXE + x['cle'], x) for x in P.get('manuels', [])]
    tous = guides + annexes
    sorties = {}

    def ecrire_md(b, etiquette, t):
        ent = '> **%s %s** · %s · %s · [PDF](pdf/%s.pdf) · [HTML](html/%s.html)\n\n' % (NOM, VERSION, etiquette, DATE, b, b)
        open(os.path.join(DOCS, b + '.md'), 'w', encoding='utf-8').write(ent + t)
        open(os.path.join(DOCS, 'txt', b + '.txt'), 'w', encoding='utf-8').write(re.sub(r'!\[[^\]]*\]\([^)]*\)\n?', '', t))

    for i, (b, m, t) in enumerate(tous):
        annexe = b in [a[0] for a in annexes]
        etiquette = 'Annexe' if annexe else 'Guide %s' % m['numero']
        ecrire_md(b, etiquette, t)
        prec = tous[i - 1] if i else None
        suiv = tous[i + 1] if i + 1 < len(tous) else None
        nomg = lambda g: ('Annexe' if g in annexes else 'Guide %s' % g[1]['numero']) + ' : ' + H.escape(g[1]['titre'])  # noqa
        bas = '<nav class="nav-bas">%s%s</nav>' % (
            '<a class="prec" href="%s.html">← %s</a>' % (prec[0], nomg(prec)) if prec else '<span></span>',
            '<a class="suiv" href="%s.html">%s →</a>' % (suiv[0], nomg(suiv)) if suiv else '<a class="suiv" href="%sguide-complet.html">Guide complet →</a>' % PREFIXE)
        sorties[b] = page(m['titre'], m['sous'], etiquette, md_html(t), m.get('image', COUV), cote(guides, annexes, manuels, b), bas)
    # guide complet : tous les guides et les annexes
    tout = ''.join(partie(m, t, 'g%s-' % slug(b, '')) for b, m, t in tous)
    sorties[PREFIXE + 'guide-complet'] = page('Guide complet', 'Tous les guides de %s en un seul document' % NOM, 'Guides 0 à %d et annexes' % (len(guides) - 1),
                                              '<h1>x</h1>' + tout, COUV, cote(guides, annexes, manuels))
    # manuels : regroupements de guides par usage
    par_num = {m['numero']: (b, m, t) for b, m, t in guides}
    for b, x in manuels:
        choisis = [par_num[str(n)] for n in x['guides'] if str(n) in par_num] + [a for a in annexes if a[0][len(PREFIXE):] in x.get('annexes', [])]
        corps = ''.join(partie(m, t, 'm%s-' % slug(g, '')) for g, m, t in choisis)
        sorties[b] = page(x['titre'], x['sous'], 'Manuel', '<h1>x</h1>' + corps, x.get('image', COUV), cote(guides, annexes, manuels, b))
    # rapport de projet (PROJET.md)
    m, t = lire(os.path.join(RACINE, 'PROJET.md'))
    t = re.sub(r'\]\((docs/)?images/', '](images/', t)
    ecrire_md(PREFIXE + 'rapport-projet', 'Rapport de projet', t)
    sorties[PREFIXE + 'rapport-projet'] = page('Rapport de projet', 'Pourquoi %s, comment elle est construite, ce qu\'elle modifie sur Debian 13, comment l\'exploiter' % NOM,
                                               'Rapport de projet', md_html(t), COUV, cote(guides, annexes, manuels))
    for b, h in sorties.items():
        open(os.path.join(DOCS, 'html', b + '.html'), 'w', encoding='utf-8').write(h)
    carte = lambda b, titre, sous, md=True: ('<div class="carte"><h2><a href="%s.html">%s</a></h2><p>%s</p><p><a href="../pdf/%s.pdf">PDF</a>%s</p></div>'  # noqa
                                             % (b, H.escape(titre), H.escape(sous), b, ' · <a href="../%s.md">Markdown</a>' % b if md else ''))
    cartes = ''.join(carte(b, 'Guide %s — %s' % (m['numero'], m['titre']), m['sous']) for b, m, t in guides)
    cartes += ''.join(carte(b, 'Annexe — %s' % m['titre'], m['sous']) for b, m, t in annexes)
    cartes += ''.join(carte(b, x['titre'], x['sous'], False) for b, x in manuels)
    idx = ('<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
           '<title>Documentation %s %s</title><style>%s</style></head><body class="index"><nav class="cote"><div class="cote-titre">%s %s'
           '<br><small>pour Debian 13</small></div>%s</nav><main><section class="couverture"><div class="bandeau"></div><div class="marque">%s pour Debian 13'
           '</div><h1 class="titre">Documentation</h1><p class="sous">Version %s — %s. Guides en HTML (ce dossier), PDF (dossier pdf) et Markdown.</p>'
           '<img class="couv-img" alt="" src="%s"></section>%s%s%s</main></body></html>') % (
        NOM, VERSION, CSS, NOM, VERSION, cote(guides, annexes, manuels), NOM, VERSION, DATE, image(COUV),
        carte(PREFIXE + 'guide-complet', 'Guide complet', 'Tous les guides et les annexes en un seul document.', False),
        carte(PREFIXE + 'rapport-projet', 'Rapport de projet', 'Architecture, choix techniques, fichiers modifiés, sécurité, feuille de route.'), cartes)
    open(os.path.join(DOCS, 'html', 'index.html'), 'w', encoding='utf-8').write(idx)
    print('HTML :', len(sorties) + 1)
    if '--sans-pdf' not in sys.argv:
        import weasyprint
        for b, h in sorties.items():
            weasyprint.HTML(string=h, base_url=os.path.join(DOCS, 'html')).write_pdf(os.path.join(DOCS, 'pdf', b + '.pdf'))
            print('PDF :', b)


if __name__ == '__main__':
    main()
