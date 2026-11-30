"""Dashboard / Home reset returns People search to a name search, with a visible
loading or error / no-match message (static/index.html contracts)."""
from pathlib import Path

HTML = Path(__file__).resolve().parents[1].joinpath("static", "index.html").read_text(encoding="utf-8")


def _fn(name):
    i = HTML.find(f"function {name}(")
    if i < 0:
        i = HTML.find(f"async function {name}(")
    assert i >= 0, name
    j = HTML.find("\nfunction ", i + 1)
    k = HTML.find("\nasync function ", i + 1)
    ends = [x for x in (j, k) if x > i]
    return HTML[i : min(ends) if ends else i + 8000]


def test_reset_search_clears_people_list_modes():
    body = _fn("resetView")
    assert "S.ppFav=false" in body and "S.ppBuilt=false" in body and "S.ppUnop=false" in body
    assert "localStorage.ppFav='0'" in body and "localStorage.ppBuilt='0'" in body
    assert "resetView()" in _fn("resetSearch")
    assert "resetView()" in _fn("dashHome") and "resetView()" in _fn("goHome")


def test_load_shows_searching_when_leaving_dashboard():
    body = _fn("load")
    assert "leavingDash=S.page==='dash'" in body
    assert "Searching people" in body
    assert "$('count').textContent=searching?'Searching…':'Loading…'" in body


def test_people_search_error_and_no_match_are_visible():
    sp = _fn("searchPeople")
    assert "S.peopleError=e.message||String(e)" in sp
    sec = _fn("peopleSection")
    assert "Could not search people:" in sec
    assert "No people ${S.peopleLib?'credited in this folder':'in your library'} match." in sec
