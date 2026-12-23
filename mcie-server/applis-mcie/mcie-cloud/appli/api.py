# -*- coding: utf-8 -*-
"""MCIE Cloud : assemble les modules et ajoute le diagnostic."""
import shutil

import appli
from mcsocle import core
from mcsocle.core import param

from . import dav, fichiers, organiseur


def _diag():
    a, b = fichiers.verifier()
    yield not a, "contenu des fichiers : " + ("%d fichier(s) absent(s) du disque" % a if a else "complet")
    if b:
        yield True, "%d fichier(s) sur le disque sans fiche (envoi interrompu, sans gravité)" % b
    yield True, "dossier réseau WebDAV " + ("actif sur /dav/" if param("dav_actif") else "désactivé")
    try:
        import PIL
        yield True, "miniatures : Pillow %s" % PIL.__version__
    except ImportError:
        yield False, "miniatures : python3-pil n'est pas installé"
    yield shutil.disk_usage(str(core.DATA)).free > 2e9, "place libre sur le disque"


appli.DIAGNOSTIC.append(_diag)
_ = (dav, organiseur)          # chaque module enregistre ses routes
