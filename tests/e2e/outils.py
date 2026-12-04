"""Outils partagés des tests de pages dans le navigateur."""
import time

PC, TELEPHONE = {"width": 1280, "height": 900}, {"width": 375, "height": 812}


def attendre(condition, delai=20):
    limite = time.monotonic() + delai
    while True:
        resultat = condition()
        if resultat:
            return resultat
        assert time.monotonic() < limite, "délai dépassé"
        time.sleep(0.1)


def dessine(page, selecteur):
    """Un graphique ECharts est monté dans l'élément et y a dessiné quelque chose."""
    return page.evaluate("""(s) => { const el = document.querySelector(s); const c = el && echarts.getInstanceByDom(el);
        return !!c && c.getOption().series.some((x) => (x.data || x.links || []).length > 0) && !!el.querySelector('canvas'); }""",
                         selecteur)


def series(page, selecteur):
    """Les séries du graphique ECharts de l'élément : [{nom, type, nombre de valeurs}]."""
    return page.evaluate("""(s) => echarts.getInstanceByDom(document.querySelector(s)).getOption().series
        .map((x) => ({nom: x.name || '', type: x.type, valeurs: (x.data || []).length}))""", selecteur)
