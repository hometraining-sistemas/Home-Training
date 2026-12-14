"""Libros de Excel legibles: encabezados en español, fechas reales en hora de Chile y montos en pesos."""
from datetime import date, datetime, time
from io import BytesIO

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from lib.utils import TZ

HEADER_FILL = PatternFill('solid', fgColor='26351A')
HEADER_FONT = Font(bold=True, color='E6F6A8')
DATE_FORMAT = 'DD-MM-YYYY'
DATETIME_FORMAT = 'DD-MM-YYYY HH:MM'
TIME_FORMAT = 'HH:MM'
MONEY_FORMAT = '"$"#,##0'
YES_NO = {True: 'Sí', False: 'No', None: ''}


def local_datetime(value):
    """Texto ISO de Supabase → fecha y hora de Chile sin zona (Excel no admite zonas horarias)."""
    if value in (None, ''):
        return None
    if isinstance(value, datetime):
        moment = value
    else:
        moment = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if moment.tzinfo is not None:
        moment = moment.astimezone(TZ).replace(tzinfo=None)
    return moment.replace(microsecond=0)


def local_date(value):
    if value in (None, ''):
        return None
    if isinstance(value, datetime):
        return local_datetime(value).date()
    if isinstance(value, date):
        return value
    text = str(value)
    return local_datetime(text).date() if 'T' in text else date.fromisoformat(text[:10])


def local_time(value):
    """'08:00:00' o un ISO con hora → objeto time (Excel lo muestra como 08:00)."""
    if value in (None, ''):
        return None
    if isinstance(value, time):
        return value
    text = str(value)
    if 'T' in text or len(text) > 8:
        return local_datetime(text).time()
    return time.fromisoformat(text[:8] if len(text) >= 8 else text)


def _cell_format(value, header):
    if isinstance(value, datetime):
        return DATETIME_FORMAT
    if isinstance(value, date):
        return DATE_FORMAT
    if isinstance(value, time):
        return TIME_FORMAT
    if isinstance(value, (int, float)) and _is_money(header):
        return MONEY_FORMAT
    return None


def _is_money(header):
    text = str(header).lower()
    return any(word in text for word in ('monto', 'precio', 'valor', 'total cobrado', 'pagado ($', 'cobrar ($'))


def excel_book(sheets):
    """sheets: {nombre de hoja: DataFrame o lista de dicts}. Devuelve los bytes del .xlsx."""
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        for name, data in sheets.items():
            frame = data if isinstance(data, pd.DataFrame) else pd.DataFrame(list(data))
            if frame.empty:
                frame = pd.DataFrame({'Sin datos': ['No hay registros con estos filtros.']})
            title = str(name)[:31]
            frame.to_excel(writer, index=False, sheet_name=title)
            ws = writer.sheets[title]
            headers = list(frame.columns)
            for column, header in enumerate(headers, start=1):
                cell = ws.cell(row=1, column=column)
                cell.fill, cell.font = HEADER_FILL, HEADER_FONT
                cell.alignment = Alignment(vertical='center', wrap_text=True)
                width = len(str(header))
                values = frame.iloc[:, column - 1].tolist()
                for row in range(2, ws.max_row + 1):
                    target = ws.cell(row=row, column=column)
                    original = values[row - 2] if row - 2 < len(values) else None
                    if isinstance(original, time):
                        target.value = original  # pandas escribe las horas como texto; Excel necesita la hora real.
                    fmt = _cell_format(target.value, header)
                    if fmt:
                        target.number_format = fmt
                        width = max(width, len(fmt))
                    elif target.value is not None:
                        width = max(width, min(len(str(target.value)), 60))
                ws.column_dimensions[get_column_letter(column)].width = min(max(width + 2, 10), 48)
            ws.row_dimensions[1].height = 30
            ws.freeze_panes = 'A2'
            ws.auto_filter.ref = ws.dimensions
    return buf.getvalue()


def _parse_any(value):
    """Acepta ISO o 'dd/mm/aaaa hh:mm'; deja intactos los textos que no son fechas (p. ej. «Sin registro»)."""
    if value in (None, '') or isinstance(value, (date, time)):
        return value
    text = str(value)
    for fmt in ('%d/%m/%Y %H:%M', '%d/%m/%Y', '%d-%m-%Y %H:%M', '%d-%m-%Y'):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    try:
        return local_datetime(text)
    except ValueError:
        return value


def coerce_rows(rows, date_cols=(), time_cols=(), datetime_cols=()):
    """Convierte columnas de texto a fechas/horas reales de Excel para poder ordenar y filtrar."""
    out = []
    for row in rows:
        row = dict(row)
        for col in date_cols:
            parsed = _parse_any(row.get(col))
            row[col] = parsed.date() if isinstance(parsed, datetime) else parsed
        for col in time_cols:
            if row.get(col) not in (None, ''):
                try:
                    row[col] = local_time(row[col])
                except ValueError:
                    pass
        for col in datetime_cols:
            row[col] = _parse_any(row.get(col))
        out.append(row)
    return out
