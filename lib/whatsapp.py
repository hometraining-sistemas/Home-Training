"""Lectura de la lista de inscripción pegada desde WhatsApp.

Es tolerante: acepta listas numeradas ("1. Juan", "2) Ana"), con viñetas o emojis, con encabezados
de bloque ("Bloque A", "A (08:00 - 09:30)" o solo el horario) y fecha opcional.
Si el formato real del gimnasio es distinto, este es el único archivo que hay que ajustar.
"""
import difflib
import hashlib
import re
import unicodedata
from datetime import date, datetime

MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
         "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
PALABRAS_IGNORADAS = ("lista", "inscrip", "recuerd", "cupo", "maximo", "máximo", "hasta las", "antes de", "horario",
                      "gracias", "buenas", "estimad", "reserva", "bloque", "home training", "hometraining")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def text_hash(text: str) -> str:
    return hashlib.sha256(norm(text).encode()).hexdigest()


def _detect_date(text: str, today: date):
    t = text.lower()
    m = re.search(r"\b(\d{1,2})\s+de\s+([a-záéíóú]+)(?:\s+(?:de\s+)?(\d{4}))?", t)
    if m and m.group(2) in MESES:
        try:
            return date(int(m.group(3) or today.year), MESES[m.group(2)], int(m.group(1)))
        except ValueError:
            pass
    for m in re.finditer(r"(?<![\d:])(\d{1,2})[/\-.](\d{1,2})(?:[/\-.](\d{2,4}))?(?![\d:])", t):
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        if 1 <= d <= 31 and 1 <= mo <= 12:
            yr = int(y) + 2000 if y and len(y) == 2 else int(y) if y else today.year
            try:
                return date(yr, mo, d)
            except ValueError:
                continue
    return None


_TIME = re.compile(r"(\d{1,2})[:.h](\d{2})\s*(?:-|–|—|a|hasta)\s*(\d{1,2})[:.h](\d{2})")
_BLOCK = re.compile(r"\bbloque\s*([a-z])\b", re.I)
_LEAD = re.compile(r"^\s*(?:[-•*·▪▫◦►>]+\s*)?(?:\d{1,2}\s*[\.\)\-:]\s*|\d{1,2}\s+(?=[^\d\W]))?")


def parse(text: str, blocks_by_start: dict | None = None, valid_blocks: set | None = None, today: date | None = None) -> dict:
    """blocks_by_start: {"08:00": "A", ...} para reconocer bloques por su horario."""
    today = today or date.today()
    blocks_by_start = blocks_by_start or {}
    valid_blocks = {b.upper() for b in (valid_blocks or set(blocks_by_start.values()))}
    entries, ignored, current = [], [], None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        line = re.sub(r"^\[?\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4},?\s+\d{1,2}:\d{2}(?::\d{2})?\]?\s*-?\s*", "", line)  # prefijo de chat exportado
        mb, mt = _BLOCK.search(line), _TIME.search(line)
        if mb or mt:
            nuevo = None
            if mb and mb.group(1).upper() in valid_blocks:
                nuevo = mb.group(1).upper()
            elif mt:
                nuevo = blocks_by_start.get(f"{int(mt.group(1)):02d}:{mt.group(2)}")
            if nuevo:
                current = nuevo
                continue
            if mb or mt:
                ignored.append(raw)
                continue
        m = _LEAD.match(line)
        name = line[m.end():] if m else line
        name = re.sub(r"\(.*?\)|\[.*?\]", " ", name)
        name = re.sub(r"[^\w\sñÑáéíóúÁÉÍÓÚüÜ'\-]", " ", name)
        name = re.sub(r"\s+", " ", name).strip(" -_.:")
        low = name.lower()
        if len(re.findall(r"[^\W\d_]", name)) < 2 or any(w in low for w in PALABRAS_IGNORADAS) \
                or low.startswith(("actividad", "escribe tu nombre", "fecha", "hora", "clase", "referencia")) or len(name.split()) > 5 or _detect_date(line, today) and not re.match(r"^\s*\d{1,2}\s*[\.\)]", line):
            ignored.append(raw)
            continue
        entries.append({"block": current, "name": name.title() if name.isupper() or name.islower() else name, "line": n})
    return {"date": _detect_date(text, today), "entries": entries, "ignored": ignored}


def match(name: str, students: list[dict]) -> dict:
    """Devuelve {"status": exact|match|ambiguous|suggested|none, "candidates": [student, ...]}."""
    n = norm(name)
    if not n:
        return {"status": "none", "candidates": []}
    idx = [(s, norm(s["nickname"]), norm(s["full_name"])) for s in students]
    exact = [s for s, a, f in idx if n in (a, f)]
    if len(exact) == 1:
        return {"status": "exact", "candidates": exact}
    if len(exact) > 1:
        return {"status": "ambiguous", "candidates": exact}
    toks = n.split()

    def cubre(texto):
        parts = texto.split()
        return all(any(p.startswith(t) for p in parts) for t in toks)
    parcial = [s for s, a, f in idx if cubre(a) or cubre(f)]
    if len(parcial) == 1:
        return {"status": "match", "candidates": parcial}
    if len(parcial) > 1:
        return {"status": "ambiguous", "candidates": parcial}
    nombres = {}
    for s, a, f in idx:
        nombres.setdefault(a, s)
        nombres.setdefault(f, s)
    cercanos = difflib.get_close_matches(n, list(nombres), n=3, cutoff=0.7)
    vistos, cands = set(), []
    for c in cercanos:
        s = nombres[c]
        if s["id"] not in vistos:
            vistos.add(s["id"])
            cands.append(s)
    return {"status": "suggested" if cands else "none", "candidates": cands}


DIAS_LARGO = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def build_message(fecha: date, blocks: list[dict], deadline: str = "19:00") -> str:
    """Mensaje para copiar y enviar al grupo. blocks: [{name, start_time, end_time, capacity}] de ese día."""
    out = [f"🏋️ *HOME TRAINING*", "Actividad: *OpenBox*",
           f"Inscripción para el *{DIAS_LARGO[fecha.weekday()]} {fecha:%d/%m/%Y}*",
           f"Escribe tu nombre en el bloque que prefieras, hasta las {deadline} del día anterior.", ""]
    for b in sorted(blocks, key=lambda x: x["start_time"]):
        out.append(f"*Bloque {b['name']}* ({str(b['start_time'])[:5]} - {str(b['end_time'])[:5]})")
        taken = list(b.get("taken") or [])
        out += [f"{i}. {taken[i - 1]}" if i <= len(taken) else f"{i}." for i in range(1, max(int(b["capacity"]), len(taken)) + 1)]
        out.append("")
    return "\n".join(out).strip()


_ACTIVITY = re.compile(r"^\s*(?:actividad|clase)\s*:\s*(.+)$", re.I)
_HOUR = re.compile(r"^\s*hora(?:rio)?\s*:\s*(\d{1,2}):([0-5]\d)\b", re.I)


def build_activity_message(name: str, starts_at: datetime, capacity: int) -> str:
    """Mensaje de una clase concreta; no contiene identificadores de la base de datos."""
    out = ["🚴 *HOME TRAINING*", f"Actividad: *{name}*",
           f"Fecha: *{starts_at:%d/%m/%Y}*", f"Hora: *{starts_at:%H:%M}*",
           "Escribe tu nombre en un cupo disponible.", ""]
    return "\n".join(out + [f"{i}." for i in range(1, capacity + 1)])


def parse_lists(text: str, blocks_by_start=None, valid_blocks=None, today=None) -> list[dict]:
    """Lee una o varias listas. Solo asigna OpenBox sin encabezado si hay bloques.

    Cada encabezado Actividad abre una lista independiente con fecha y horario propios.
    El resultado se revisa antes de guardar; una actividad desconocida nunca se adivina.
    """
    today = today or date.today()
    chunks, lines, activity = [], [], None
    for raw in text.splitlines():
        clean = raw.replace("*", "").strip()
        header = _ACTIVITY.match(clean)
        # El saludo de la siguiente lista no pertenece a los nombres de la anterior.
        if "home training" in norm(clean):
            continue
        if header:
            if lines and any(line.strip() for line in lines):
                chunks.append((activity, lines))
            activity, lines = header.group(1).strip(), []
        else:
            lines.append(raw)
    if lines:
        chunks.append((activity, lines))
    result = []
    for name, raw_lines in chunks:
        raw = "\n".join(raw_lines)
        hour = None
        for line in raw_lines:
            h = _HOUR.match(line.replace("*", ""))
            if h and int(h.group(1)) < 24:
                hour = f"{int(h.group(1)):02d}:{h.group(2)}"
        reading = parse(raw, blocks_by_start, valid_blocks, today)
        if not reading["entries"]:
            continue
        open_box = norm(name or "") in ("openbox", "open box")
        if name is None and any(e["block"] for e in reading["entries"]):
            name, open_box = "OpenBox", True
        result.append({**reading, "activity": name, "kind": "open_box" if open_box else "activity",
                       "time": hour, "raw_text": raw, "fingerprint": text_hash((name or "") + raw)})
    return result


def rank_students(query: str, students: list[dict]) -> list[dict]:
    """Ordena por coincidencia de nombre/apodo, prefijos y similitud, sin autoasignar."""
    text = norm(query)
    tokens = text.split()

    def score(student):
        values = [norm(student.get('nickname') or ''), norm(student.get('full_name') or '')]
        exact = any(text == value for value in values) if text else False
        prefix = any(value.startswith(text) for value in values) if text else False
        words = max((sum(any(part.startswith(token) for part in value.split()) for token in tokens)
                     for value in values), default=0)
        similarity = max((difflib.SequenceMatcher(None, text, value).ratio() for value in values), default=0)
        return (-int(exact), -words, -int(prefix), -similarity, norm(student.get('full_name') or ''))

    return sorted(students, key=score)
