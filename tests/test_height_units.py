"""Height display: always feet and inches (prime / double prime) with cm in parentheses, e.g. 4′8″ (142 cm), 6′1″ (185 cm),
everywhere a height is shown. Inches round to the nearest whole inch (half up), carrying 12″ to the next foot. Parsing reads
'162cm', 162, '1.62 m', feet/inches strings, full-width digits and the display form itself. Hand-entered heights are stored in cm.
Temp DB, no network. Run: python tests/test_height_units.py"""
import io, os, sys, tempfile
os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "films.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app, people as P
F = P.fmt_height
# parsing
assert P.parse_height_cm("162cm") == 162 and P.parse_height_cm("162 cm") == 162 and P.parse_height_cm(162) == 162
assert P.parse_height_cm("162") == 162 and P.parse_height_cm(162.4) == 162.4 and P.parse_height_cm("1.62 m") == 162
assert abs(P.parse_height_cm("5'4\"") - 162.56) < 1e-9 and abs(P.parse_height_cm("5 ft 4 in") - 162.56) < 1e-9
assert abs(P.parse_height_cm("5′4″") - 162.56) < 1e-9 and abs(P.parse_height_cm("64 in") - 162.56) < 1e-9 and P.parse_height_cm("6'") == 6 * 12 * 2.54
assert P.parse_height_cm("5′4″ (162 cm)") == 162 and P.parse_height_cm("5'4\" (163 cm)") == 163   # the display form
assert P.parse_height_cm("１６２ｃｍ") == 162                                                          # full-width digits
for bad in (None, "", "tall", "about 5 foot", "5", 0, 999, True, "162 lbs", "5 ft 13 in"): assert P.parse_height_cm(bad) is None, bad
# formatting: Kyle's examples, whatever units argument is passed
assert F("142cm") == "4′8″ (142 cm)" and F("185cm") == "6′1″ (185 cm)" and F("162cm") == "5′4″ (162 cm)"
assert F("162cm", "metric") == "5′4″ (162 cm)" and F("162cm", "imperial") == "5′4″ (162 cm)" and F(162, "both") == "5′4″ (162 cm)"
assert F("5'4\"") == "5′4″ (163 cm)" and F("5′4″ (162 cm)") == "5′4″ (162 cm)"
assert F(182) == "6′0″ (182 cm)"               # 71.65 in rounds to 72 -> 6'0", not 5'12"
assert F(181) == "5′11″ (181 cm)" and F(152.4) == "5′0″ (152 cm)" and F(30.48 * 6) == "6′0″ (183 cm)"
assert F(167.6) == "5′6″ (168 cm)"             # 65.98 in -> 66
assert F("tall") == "tall" and F(None) is None and F("") == ""
# storage: hand edits are stored in cm
assert P.clean_value("height", "5′4″ (162 cm)") == "162cm" and P.clean_value("height", "5'4\"") == "163cm"
assert P.clean_value("height", "170cm") == "170cm" and P.clean_value("height", "") is None and P.clean_value("height", "tall") == "tall"
# person page and edit: the display form, stored value unchanged; the old units setting no longer changes it
cl = app.app.test_client()
pid = cl.post("/api/people/new", data={"name": "Synthetic Person", "height": "142cm", "photo": (io.BytesIO(b"\x89PNG x"), "x.png")},
              content_type="multipart/form-data").json["id"]
pp = lambda: cl.get(f"/api/person/{pid}").json["person"]
assert pp()["height"] == "142cm" and pp()["height_display"] == "4′8″ (142 cm)"
for u in ("metric", "imperial", "both"):
    assert cl.put("/api/settings", json={"height_units": u}).status_code == 200
    assert pp()["height_display"] == "4′8″ (142 cm)"
assert cl.put("/api/settings", json={"height_units": "furlongs"}).status_code == 400
# edit profile: saving the displayed form stores cm and does not count as a change; typing feet/inches stores cm
assert cl.post(f"/api/person/{pid}/edit", json={"height": "4′8″ (142 cm)"}).status_code == 200
assert pp()["height"] == "142cm"
assert cl.post(f"/api/person/{pid}/edit", json={"height": "6'1\""}).status_code == 200 and pp()["height"] == "185cm"
assert pp()["height_display"] == "6′1″ (185 cm)"
html = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "index.html"), encoding="utf-8").read()
assert "s_hu" not in html and "k=='height'?(p.height?(p.height_display||p.height):'')" in html   # no units picker; edit field shows the display form
print("OK test_height_units")
