# -*- coding: utf-8 -*-
"""Socle MCIE : charge la description et l'API de l'application."""


def charger():
    from . import server  # noqa: F401  (les routes communes d'abord)
    import appli.schema  # noqa: F401
    import appli.api  # noqa: F401
