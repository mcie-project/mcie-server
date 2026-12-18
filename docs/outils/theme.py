# -*- coding: utf-8 -*-
"""Thème « high-tech » de MCIE Server (même famille graphique que MCIE Mail) :
  - menu de démarrage de l'ISO : fond BIOS isolinux 640x480, fond UEFI GRUB 1024x768, sélection GRUB (select_*.png) ;
  - bandeau de l'installateur graphique Debian (800x75) ;
  - fonds d'écran du bureau Xfce (1920x1080, 1600x1200, 2560x1440) et de l'écran de connexion ;
  - icônes du menu Applications › MCIE Server (256, 128, 48 px).

    python3 docs/outils/theme.py            (depuis la racine du dépôt)
"""
import math, os, random, re, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.abspath(os.path.join(ICI, '..', '..'))
THEME = os.path.join(RACINE, 'iso', 'mcie', 'theme')
BUREAU = os.path.join(RACINE, 'mcie-server', 'bureau')
VERSION = re.search(r"^VERSION = '(.+)'", open(os.path.join(RACINE, 'mcie-server', 'mcserver', 'core.py'), encoding='utf-8').read(), re.M).group(1)
INTER = '/usr/share/fonts/opentype/inter/Inter-%s.otf'
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
SYMB = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
CYAN, BLEU, ROUGE = (0, 212, 255), (36, 87, 255), (215, 10, 83)


def f(poids, t):
    return ImageFont.truetype(INTER % poids, int(t))


def fond(L, H, graine=7):
    """Dégradé nuit + grille + pistes de circuit imprimé lumineuses."""
    im = Image.new('RGB', (L, H))
    d = ImageDraw.Draw(im)
    cx, cy = L * 0.72, H * 0.18
    for y in range(0, H, 2):
        for x in range(0, L, 4):
            r = math.hypot(x - cx, (y - cy) * 1.3) / max(L, H)
            k = max(0.0, 1 - r * 1.25)
            d.rectangle([x, y, x + 3, y + 1], fill=(int(6 + 18 * k), int(12 + 34 * k), int(28 + 70 * k)))
    calque = Image.new('RGBA', (L, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(calque)
    pas = max(16, L // 40)
    for x in range(0, L, pas):
        g.line([(x, 0), (x, H)], fill=(60, 130, 255, 18))
    for y in range(0, H, pas):
        g.line([(0, y), (L, y)], fill=(60, 130, 255, 18))
    rnd = random.Random(graine)
    pistes = Image.new('RGBA', (L, H), (0, 0, 0, 0))
    p = ImageDraw.Draw(pistes)
    w = max(1, L // 400)
    for _ in range(24):
        x, y = rnd.randrange(0, L // pas) * pas, rnd.randrange(0, H // pas) * pas
        pts = [(x, y)]
        for _ in range(rnd.randint(2, 5)):
            dx, dy = rnd.choice([(1, 0), (0, 1), (1, 1), (-1, 0), (0, -1), (1, -1)])
            n = rnd.randint(2, 7) * pas
            x, y = x + dx * n, y + dy * n
            pts.append((x, y))
        col = CYAN if rnd.random() < 0.6 else (90, 120, 255)
        p.line(pts, fill=col + (150,), width=w, joint='curve')
        ex, ey = pts[-1]
        rr = w * 3
        p.ellipse([ex - rr, ey - rr, ex + rr, ey + rr], outline=col + (220,), width=w)
    halo = pistes.filter(ImageFilter.GaussianBlur(w * 4))
    im = Image.alpha_composite(im.convert('RGBA'), calque)
    im = Image.alpha_composite(im, halo)
    return Image.alpha_composite(im, pistes)


def hexagone(d, cx, cy, r, couleur, largeur):
    pts = [(cx + r * math.cos(math.radians(60 * i + 30)), cy + r * math.sin(math.radians(60 * i + 30))) for i in range(6)]
    d.polygon(pts, outline=couleur, width=largeur)


def embleme(im, cx, cy, r):
    """Hexagone lumineux + baie de serveurs (trois unités, voyants cyan) + bouclier rouge : « serveur protégé »."""
    c = Image.new('RGBA', im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    w = max(2, int(r / 15))
    hexagone(d, cx, cy, r, CYAN + (255,), w)
    hexagone(d, cx, cy, r * 0.8, (90, 120, 255, 160), max(1, w // 2))
    uw, uh, esp = r * 0.92, r * 0.25, r * 0.07
    x0 = cx - uw / 2
    y0 = cy - (3 * uh + 2 * esp) / 2 - r * 0.04
    for i in range(3):
        y = y0 + i * (uh + esp)
        larg = uw if i < 2 else uw * 0.62
        d.rounded_rectangle([x0, y, x0 + larg, y + uh], max(2, int(r / 16)), outline=(255, 255, 255, 255), width=w)
        rv = uh * 0.17
        d.ellipse([x0 + uh * 0.45 - rv, y + uh / 2 - rv, x0 + uh * 0.45 + rv, y + uh / 2 + rv], fill=CYAN + (255,))
        if i < 2:
            d.line([(x0 + uw * 0.38, y + uh / 2), (x0 + uw * 0.82, y + uh / 2)], fill=(143, 214, 255, 255), width=max(1, w - 1))
    sx, sy, s = cx + r * 0.42, cy + r * 0.36, r * 0.36
    d.polygon([(sx - s / 2, sy - s / 2), (sx + s / 2, sy - s / 2), (sx + s / 2, sy), (sx, sy + s * 0.62), (sx - s / 2, sy)], fill=ROUGE + (255,), outline=(255, 255, 255, 255))
    d.line([(sx - s * 0.2, sy - s * 0.02), (sx - s * 0.03, sy + s * 0.16), (sx + s * 0.24, sy - s * 0.24)], fill=(255, 255, 255, 255), width=max(1, w - 1))
    im.alpha_composite(c.filter(ImageFilter.GaussianBlur(r / 6)))
    im.alpha_composite(c)


def puce(d, x, y, texte, police, h):
    w = d.textlength(texte, font=police) + h
    d.rounded_rectangle([x, y, x + w, y + h], h // 2, fill=(10, 30, 60, 210), outline=CYAN + (170,), width=max(1, h // 18))
    d.text((x + w / 2, y + h / 2), texte, font=police, fill=(210, 240, 255, 255), anchor='mm')
    return x + w + h * 0.35


# Zone du menu (proportions communes au fond et au thème GRUB)
MENU = (0.17, 0.265, 0.83, 0.825)


def ecran(L, H, nom):
    """Fond du menu de démarrage : en-tête (application + Debian), panneau sombre pour la liste, pied explicatif."""
    k = L / 640
    im = fond(L, H)
    voile = Image.new('RGBA', im.size, (0, 0, 0, 0))
    vd = ImageDraw.Draw(voile)
    vd.rectangle([0, 0, L, 124 * k], fill=(4, 10, 24, 170))
    vd.rectangle([0, H - 72 * k, L, H], fill=(4, 10, 24, 170))
    im.alpha_composite(voile)
    embleme(im, int(52 * k), int(56 * k), int(36 * k))
    d = ImageDraw.Draw(im)
    d.text((100 * k, 28 * k), 'MCIE Server', font=f('Bold', 30 * k), fill=(255, 255, 255))
    d.text((102 * k, 66 * k), 'ISO %s  ·  serveur d\'infrastructure Debian 13' % VERSION, font=f('Regular', 12.5 * k), fill=(150, 215, 255))
    d.text((L - 22 * k, 26 * k), 'debian', font=f('Bold', 28 * k), fill=ROUGE, anchor='ra')
    d.text((L - 22 * k, 62 * k), '13 « trixie » · net install', font=f('Regular', 12 * k), fill=(255, 190, 210), anchor='ra')
    d.line([(22 * k, 100 * k), (L - 22 * k, 100 * k)], fill=CYAN, width=max(1, int(k)))
    d.text((22 * k, 108 * k), 'Samba · nftables · dnsmasq · WireGuard · Apache · restic  —  le successeur de NethServer 7',
           font=f('Regular', 10.5 * k), fill=(170, 200, 230))
    pan = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(pan).rounded_rectangle([MENU[0] * L if L > 700 else 20 * k, MENU[1] * H if L > 700 else 130 * k,
                                           MENU[2] * L if L > 700 else 620 * k, MENU[3] * H if L > 700 else 400 * k],
                                          int(10 * k), fill=(3, 8, 20, 185), outline=CYAN + (110,), width=max(1, int(k)))
    im.alpha_composite(pan)
    y = H - 62 * k
    pol = f('Bold', 10 * k)
    x = 22 * k
    for t in ['① Debian 13', '② Serveur ou bureau', '③ Domaine + modules', '④ https://IP:10990']:
        x = puce(d, x, y, t, pol, int(20 * k))
    d.text((22 * k, H - 30 * k), 'Entrée : installer   ·   ↑ ↓ : choisir   ·   aucun disque n\'est effacé sans votre accord',
           font=f('Regular', 10 * k), fill=(150, 170, 200))
    d.text((L - 22 * k, H - 30 * k), 'MARTINS CIE', font=f('Bold', 10 * k), fill=(110, 140, 190), anchor='ra')
    im.convert('RGB').save(os.path.join(THEME, nom))


def selection_grub():
    """Barre de sélection du menu GRUB (« boîte » en 9 morceaux : select_c.png, select_n.png…)."""
    h = 30
    c = Image.new('RGBA', (8, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    for y in range(h):
        a = int(150 - 60 * abs(y - h / 2) / (h / 2))
        d.line([(0, y), (8, y)], fill=(31, 107, 255, a))
    c.save(os.path.join(THEME, 'select_c.png'))
    bord = Image.new('RGBA', (4, h), (0, 0, 0, 0))
    ImageDraw.Draw(bord).rectangle([0, 0, 3, h], fill=CYAN + (255,))
    bord.save(os.path.join(THEME, 'select_w.png'))
    Image.new('RGBA', (4, h), (0, 212, 255, 90)).save(os.path.join(THEME, 'select_e.png'))
    for n in ('n', 's', 'nw', 'ne', 'sw', 'se'):
        Image.new('RGBA', (4 if 'w' in n or 'e' in n else 8, 1), (0, 212, 255, 120)).save(os.path.join(THEME, 'select_%s.png' % n))


def bandeau(L=800, H=75):
    im = fond(L, H, graine=3)
    voile = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(voile).rectangle([0, 0, L, H], fill=(4, 10, 24, 150))
    im.alpha_composite(voile)
    embleme(im, 40, H // 2, 26)
    d = ImageDraw.Draw(im)
    d.text((80, 14), 'MCIE Server %s' % VERSION, font=f('Bold', 24), fill='white')
    d.text((82, 46), 'Debian 13 · serveur d\'infrastructure : fichiers, annuaire, pare-feu, VPN, web, sauvegarde', font=f('Regular', 11.5), fill=(150, 215, 255))
    d.text((L - 16, 14), 'debian', font=f('Bold', 24), fill=ROUGE, anchor='ra')
    d.text((L - 16, 46), '13 « trixie »', font=f('Regular', 11.5), fill=(255, 190, 210), anchor='ra')
    d.line([(0, H - 2), (L, H - 2)], fill=CYAN, width=2)
    im.convert('RGB').save(os.path.join(THEME, 'bandeau-installateur.png'))


def fond_ecran(L=1920, H=1080, hote='serveur.inframcie.fr', nom=None, sortie=None):
    """Fond d'écran du bureau Xfce (contenu dans la zone 4:3 centrale, marge pour les icônes)."""
    k = H / 1080
    im = fond(L, H, graine=11)
    voile = Image.new('RGBA', im.size, (0, 0, 0, 0))
    vd = ImageDraw.Draw(voile)
    vd.rectangle([0, 0, L, H], fill=(4, 10, 24, 105))
    vd.rectangle([0, H - 120 * k, L, H], fill=(4, 10, 24, 150))
    im.alpha_composite(voile)
    x0 = (L - H * 4 / 3) / 2 + 150 * k
    xr = L - (L - H * 4 / 3) / 2 - 40 * k
    pan0 = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(pan0).rounded_rectangle([x0 - 40 * k, 170 * k, xr + 30 * k, 760 * k], int(28 * k), fill=(3, 8, 20, 150))
    im.alpha_composite(pan0.filter(ImageFilter.GaussianBlur(18 * k)))
    cx, cy = x0 + 150 * k, 330 * k
    embleme(im, int(cx), int(cy), int(118 * k))
    d = ImageDraw.Draw(im)
    tx = cx + 175 * k
    d.text((tx, cy - 112 * k), 'MCIE Server', font=f('Bold', 104 * k), fill=(255, 255, 255))
    d.text((tx + 4 * k, cy + 22 * k), 'Fichiers · Annuaire · Pare-feu · VPN · Web · Debian 13', font=f('Regular', 32 * k), fill=(150, 215, 255))
    d.text((tx + 4 * k, cy + 70 * k), hote, font=f('Bold', 30 * k), fill=CYAN)
    d.text((xr, 70 * k), 'debian', font=f('Bold', 56 * k), fill=ROUGE, anchor='ra')
    d.text((xr, 138 * k), '13 « trixie »', font=f('Regular', 24 * k), fill=(255, 190, 210), anchor='ra')
    d.line([(x0, cy + 135 * k), (xr, cy + 135 * k)], fill=CYAN, width=max(1, int(2 * k)))
    court = hote.split('.')[0]
    cartes = [('Administration', 'MCIE Server', 'https://%s:10990' % hote),
              ('Partages', 'Dossiers partagés (SMB)', '\\\\%s\\' % court),
              ('Guides', 'MCIE Server (PDF)', '/usr/share/doc/mcie-server')]
    gap = 28 * k
    w = (xr - x0 - 2 * gap) / 3
    y = cy + 175 * k
    h = 150 * k
    pan = Image.new('RGBA', im.size, (0, 0, 0, 0))
    pd = ImageDraw.Draw(pan)
    for i in range(3):
        x = x0 + i * (w + gap)
        pd.rounded_rectangle([x, y, x + w, y + h], int(16 * k), fill=(3, 10, 26, 200), outline=CYAN + (140,), width=max(1, int(2 * k)))
    im.alpha_composite(pan)
    d = ImageDraw.Draw(im)
    for i, (t, s, u) in enumerate(cartes):
        x = x0 + i * (w + gap) + 26 * k
        d.text((x, y + 22 * k), t, font=f('Bold', 34 * k), fill=(255, 255, 255))
        d.text((x, y + 68 * k), s, font=f('Regular', 22 * k), fill=(170, 200, 230))
        d.text((x, y + 104 * k), u, font=ImageFont.truetype(MONO, int(17 * k)), fill=(150, 215, 255))
    d.text((x0, H - 72 * k), 'Applications  ›  MCIE Server   ·   Administration, Utilisateurs, Partages, Diagnostic, Guides',
           font=f('Regular', 24 * k), fill=(170, 200, 230))
    d.text((xr, H - 72 * k), 'MARTINS CIE', font=f('Bold', 24 * k), fill=(110, 140, 190), anchor='ra')
    im.convert('RGB').save(os.path.join(sortie or BUREAU, nom or 'mcie-server-fond-%dx%d.png' % (L, H)))


def icone(nom, taille=256, variante='admin', sortie=None):
    im = Image.new('RGBA', (taille, taille), (0, 0, 0, 0))
    r0 = taille * 0.46
    ImageDraw.Draw(im).polygon([(taille / 2 + r0 * math.cos(math.radians(60 * i + 30)), taille / 2 + r0 * math.sin(math.radians(60 * i + 30))) for i in range(6)], fill=(7, 20, 43, 255))
    c = Image.new('RGBA', im.size, (0, 0, 0, 0))
    embleme(c, taille // 2, taille // 2, int(taille * 0.44))
    im.alpha_composite(c)
    d = ImageDraw.Draw(im)
    if variante != 'admin':
        r = taille * 0.2
        cx, cy = taille * 0.24, taille * 0.76
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(10, 30, 60, 255), outline=CYAN + (255,), width=max(2, taille // 64))
        lettre = {'reparer': '⚒', 'rapport': 'i', 'diagnostic': '✓', 'guides': '?', 'utilisateurs': '☺', 'partages': '⇄'}.get(variante, '•')
        d.text((cx, cy), lettre, font=ImageFont.truetype(SYMB, int(r * 1.15)), fill=(255, 255, 255), anchor='mm')
    im.save(os.path.join(sortie or BUREAU, nom))


if __name__ == '__main__':
    os.makedirs(THEME, exist_ok=True)
    os.makedirs(BUREAU, exist_ok=True)
    ecran(640, 480, 'fond-640x480.png')
    ecran(1024, 768, 'fond-1024x768.png')
    selection_grub()
    bandeau()
    for L, H in ((1920, 1080), (1600, 1200), (2560, 1440)):
        fond_ecran(L, H)
    for v in ('admin', 'utilisateurs', 'partages', 'diagnostic', 'guides', 'reparer', 'rapport'):
        icone('mcies-%s.png' % v, 256, v)
        for t in (128, 48):
            icone('mcies-%s-%d.png' % (v, t), t, v)
    print('thème ISO :', sorted(os.listdir(THEME)))
    print('bureau :', sorted(x for x in os.listdir(BUREAU) if x.endswith('.png')))
    sys.exit(0)
