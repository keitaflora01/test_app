"""Chaque page Streamlit doit s'afficher sans exception, base vide puis base remplie."""
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from database import db
from modules import campaigns, feedback, testers, tracking

PAGES = ["dashboard", "testers_page", "campaigns_page", "templates_page", "tracking_page",
         "reports_page", "settings_page"]


def _page(module: str):
    import importlib
    importlib.import_module(f"ui.{module}").render()


def _fill():
    conn = db.connect()
    ids = [testers.add(conn, "Flora", "flora@example.com"), testers.add(conn, "", "x@example.com")]
    campaigns.create(conn, "Bêta", date.today(), ids)
    feedback.add(conn, ids[0], "Bug", "Bug critique", "Plantage", date.today())
    tracking.add_checkin(conn, ids[0], date.today(), "ok")
    conn.close()


@pytest.mark.parametrize("filled", [False, True])
@pytest.mark.parametrize("module", PAGES)
def test_page_sans_exception(module, filled):
    if filled:
        _fill()
    app = AppTest.from_function(_page, args=(module,), default_timeout=30).run()
    assert not app.exception, [e.value for e in app.exception]


def test_application_complete():
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not app.exception


def test_ajout_par_le_formulaire():
    app = AppTest.from_function(_page, args=("testers_page",), default_timeout=30).run()
    next(w for w in app.text_input if w.label == "Adresse e-mail").input("nouveau@example.com")
    next(b for b in app.button if b.label == "Ajouter le testeur").click().run()
    conn = db.connect()
    assert [r["email"] for r in testers.search(conn)] == ["nouveau@example.com"]
    conn.close()
