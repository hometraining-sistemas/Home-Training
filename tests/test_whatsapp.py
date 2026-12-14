import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from datetime import date
from lib.whatsapp import parse, match, text_hash

BLOQUES = {"08:00": "A", "09:30": "B", "11:00": "C"}
TODAY = date(2026, 10, 26)

LISTA1 = """🏋️ HOME TRAINING - Martes 27/10
Inscripción hasta las 19:00 de hoy

BLOQUE A (08:00 - 09:30)
1. Juan Pérez
2) ana
3 - MARIA LOPEZ ✅
4.
5.

Bloque B
1. Pedro
2. Luis (invitado)
"""
LISTA2 = """Lista 27 de octubre
08:00 - 09:30
- Juan
- Ana
11:00 - 12:30
- Sofía
"""

STUDENTS = [
    {"id": "1", "nickname": "Juan", "full_name": "Juan Andrés Pérez Soto"},
    {"id": "2", "nickname": "Ana", "full_name": "Ana Rojas"},
    {"id": "3", "nickname": "Mari", "full_name": "María López"},
    {"id": "4", "nickname": "Pedro", "full_name": "Pedro Gómez"},
    {"id": "5", "nickname": "Pedro R", "full_name": "Pedro Ramírez"},
]


def test_lista_numerada_con_bloques():
    r = parse(LISTA1, BLOQUES, today=TODAY)
    assert r["date"] == date(2026, 10, 27)
    nombres = [(e["block"], e["name"]) for e in r["entries"]]
    assert nombres == [("A", "Juan Pérez"), ("A", "Ana"), ("A", "Maria Lopez"), ("B", "Pedro"), ("B", "Luis")]


def test_lista_por_horario_y_fecha_en_texto():
    r = parse(LISTA2, BLOQUES, today=TODAY)
    assert r["date"] == date(2026, 10, 27)
    assert [(e["block"], e["name"]) for e in r["entries"]] == [("A", "Juan"), ("A", "Ana"), ("C", "Sofía")]


def test_match():
    assert match("Juan Pérez", STUDENTS)["status"] == "match"
    assert match("ana", STUDENTS)["status"] == "exact"
    assert match("Maria Lopez", STUDENTS)["candidates"][0]["id"] == "3"
    assert match("Pedro", STUDENTS)["status"] == "exact"          # coincide exacto con el apodo
    assert match("Pedr", STUDENTS)["status"] == "ambiguous"
    assert match("Jaun", STUDENTS)["status"] == "suggested"
    assert match("Zacarías", STUDENTS)["status"] == "none"


def test_misma_lista_mismo_hash():
    assert text_hash(LISTA1) == text_hash(LISTA1.replace("Pedro", "pedro  "))


def test_mensaje_generado_se_puede_leer_de_vuelta():
    from lib.whatsapp import build_message
    blocks = [{"name": "A", "start_time": "08:00:00", "end_time": "09:30:00", "capacity": 3},
              {"name": "B", "start_time": "09:30:00", "end_time": "11:00:00", "capacity": 3}]
    msg = build_message(date(2026, 10, 27), blocks)
    lleno = msg.replace("1.", "1. Juan", 1).replace("2.", "2. Ana", 1)
    r = parse(lleno, BLOQUES, today=TODAY)
    assert r["date"] == date(2026, 10, 27)
    assert [(e["block"], e["name"]) for e in r["entries"]] == [("A", "Juan"), ("A", "Ana")]
