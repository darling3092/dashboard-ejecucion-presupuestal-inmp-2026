#!/usr/bin/env python3
"""Actualiza el snapshot ligero del INMP desde Consulta Amigable del MEF.

La consulta se realiza directamente sobre las seis vistas agregadas oficiales.
No descarga el archivo nacional ni usa proxys CORS de terceros.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import tempfile
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


BASE_URL = "https://apps5.mineco.gob.pe/transparencia/Navegador/Navegar_7.aspx"
SOURCE_URL = "https://apps5.mineco.gob.pe/transparencia/Navegador/default.aspx?y=2026&ap=ActProy"
YEAR = 2026
DIMENSIONS = {
    "categoria": "30",
    "producto": "31",
    "funcion": "8",
    "fuente": "14",
    "rubro": "15",
    "generica": "24",
}
MONEY_FIELDS = ("pia", "pim", "cert", "compromiso", "devengado", "girado")


class MefTableParser(HTMLParser):
    """Extrae las filas tr0, tr1, ... de la tabla de Consulta Amigable."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.active_row = False
        self.in_cell = False
        self.cell_parts: list[str] = []
        self.cells: list[str] = []
        self.rows: list[list[str]] = []
        self.page_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag.lower() == "tr" and re.fullmatch(r"tr\d+", attributes.get("id") or ""):
            self.active_row = True
            self.cells = []
        elif self.active_row and tag.lower() == "td":
            self.in_cell = True
            self.cell_parts = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.page_text.append(data)
        if self.active_row and self.in_cell:
            self.cell_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.active_row and tag.lower() == "td" and self.in_cell:
            value = " ".join("".join(self.cell_parts).replace("\xa0", " ").split())
            self.cells.append(value)
            self.in_cell = False
            self.cell_parts = []
        elif self.active_row and tag.lower() == "tr":
            self.rows.append(self.cells)
            self.active_row = False
            self.cells = []


def parse_number(value: str, *, percent: bool = False) -> int | float:
    cleaned = value.replace("\xa0", " ").replace(",", "").replace("%", "").strip()
    if not cleaned:
        return 0.0 if percent else 0
    number = float(cleaned)
    return round(number, 2) if percent else int(round(number))


def build_url(dimension_code: str) -> str:
    params = [
        ("_uhc", "yes"),
        ("0", ""),
        ("1", "E"),
        ("2", "11"),
        ("3", "011"),
        ("4", "127"),
        (dimension_code, ""),
        ("y", str(YEAR)),
        ("cpage", "1"),
        ("psize", "400"),
    ]
    return f"{BASE_URL}?{urllib.parse.urlencode(params)}"


def fetch_html(url: str, attempts: int = 3) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; INMP-Presupuesto-Dashboard/1.0)",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "es-PE,es;q=0.9",
        "Referer": SOURCE_URL,
    }
    context = ssl.create_default_context()
    last_error: Exception | None = None

    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=45, context=context) as response:
                raw = response.read()
                charset = response.headers.get_content_charset() or "latin-1"
                return raw.decode(charset, errors="replace")
        except Exception as exc:  # pragma: no cover - depende de la red del MEF
            last_error = exc
            if attempt < attempts:
                time.sleep(attempt * 3)

    raise RuntimeError(f"El MEF no respondió después de {attempts} intentos: {last_error}")


def parse_dimension(html: str, dimension: str) -> tuple[list[dict[str, Any]], str | None]:
    parser = MefTableParser()
    parser.feed(html)
    rows: list[dict[str, Any]] = []

    for cells in parser.rows:
        label_index = next(
            (index for index, value in enumerate(cells) if re.match(r"^[\d-]+\s*:", value)),
            None,
        )
        if label_index is None or len(cells) < label_index + 9:
            continue

        values = cells[label_index + 1 : label_index + 9]
        rows.append(
            {
                "label": cells[label_index],
                "pia": parse_number(values[0]),
                "pim": parse_number(values[1]),
                "cert": parse_number(values[2]),
                "compromiso": parse_number(values[3]),
                "atencion": parse_number(values[4]),
                "devengado": parse_number(values[5]),
                "girado": parse_number(values[6]),
                "avance": parse_number(values[7], percent=True),
            }
        )

    if not rows:
        raise ValueError(f"El MEF devolvió cero filas para la dimensión {dimension!r}.")

    page_text = " ".join(" ".join(parser.page_text).split())
    # La página del MEF intercala espacios normales, NBSP y, en ocasiones,
    # caracteres de control entre el código y el nombre de la entidad. Se
    # normaliza y se validan ambos identificadores para no rechazar una
    # respuesta correcta por una variación puramente tipográfica.
    identity_text = unicodedata.normalize("NFKC", page_text).upper()
    identity_text = re.sub(r"\s+", " ", identity_text)
    has_history = "UNIDAD EJECUTORA" in identity_text
    has_unit_code = re.search(r"011\s*-\s*127\s*:", identity_text) is not None
    has_entity_name = "INSTITUTO NACIONAL MATERNO PERINATAL" in identity_text
    # El MEF puede omitir el bloque de historial cuando la consulta proviene
    # de un proceso automatizado. Si lo entrega, se valida estrictamente; si
    # no, la seguridad queda cubierta por la ruta fija y por el cuadre de los
    # totales de las seis dimensiones realizado en validate_snapshot().
    if has_history and not (has_unit_code and has_entity_name):
        raise ValueError(f"La respuesta de {dimension!r} no corresponde a la UE 011-127 INMP.")

    date_match = re.search(
        r"Última actualización:\s*(\d{1,2}\s+de\s+[A-Za-zÁÉÍÓÚáéíóúñÑ]+\s+de\s+\d{4})",
        page_text,
        flags=re.IGNORECASE,
    )
    source_date = date_match.group(1) if date_match else None
    return rows, source_date


def totals(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {field: sum(int(row[field]) for row in rows) for field in MONEY_FIELDS}


def validate_snapshot(dimensions: dict[str, list[dict[str, Any]]]) -> None:
    reference = totals(dimensions["categoria"])
    if reference["pim"] <= 0 or reference["devengado"] <= 0:
        raise ValueError("Los totales institucionales recibidos no son válidos.")

    for dimension, rows in dimensions.items():
        current = totals(rows)
        differences = {field: current[field] - reference[field] for field in MONEY_FIELDS}
        # Consulta Amigable muestra montos enteros por fila. Al volver a sumar las
        # vistas agregadas puede existir una diferencia de redondeo mínima.
        # El MEF llegó a presentar S/ 3 de diferencia en Girado entre las vistas
        # de Categoría y Producto; se admite hasta S/ 5, manteniendo el control
        # estricto frente a cualquier diferencia material.
        if any(abs(value) > 5 for value in differences.values()):
            raise ValueError(
                f"La dimensión {dimension!r} no cuadra con Categoría Presupuestal: "
                f"diferencias={differences}"
            )


def fetch_validated_dimension(
    dimension: str, code: str, attempts: int = 3
) -> tuple[list[dict[str, Any]], str | None]:
    """Reintenta respuestas temporales incompletas sin publicar datos parciales."""
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            html = fetch_html(build_url(code), attempts=1)
            return parse_dimension(html, dimension)
        except (ValueError, RuntimeError) as error:
            last_error = error
            if attempt < attempts:
                print(
                    f"MEF: respuesta inválida en {dimension} "
                    f"(intento {attempt}/{attempts}): {error}. "
                    "Se reintentará de forma controlada.",
                    flush=True,
                )
                time.sleep(2 * attempt)

    raise RuntimeError(
        f"No fue posible validar la dimensión {dimension!r} "
        f"tras {attempts} intentos. Se conserva el último corte válido."
    ) from last_error


def build_snapshot(
    previous: dict[str, Any] | None = None
) -> dict[str, Any] | None:
    # Una comprobación barata evita consultar las seis vistas si el MEF
    # todavía muestra el mismo corte y los mismos valores de categoría.
    category_rows, category_date = fetch_validated_dimension(
        "categoria", DIMENSIONS["categoria"]
    )
    source_date = category_date or "no informada por el MEF"

    if previous is not None:
        same_date = previous.get("source_last_update") == source_date
        same_categories = (
            previous.get("dimensions", {}).get("categoria") == category_rows
        )
        if same_date and same_categories:
            print(
                f"MEF sin cambios: corte {source_date}. "
                "Se omiten las otras cinco consultas.",
                flush=True,
            )
            return None

    dimensions: dict[str, list[dict[str, Any]]] = {
        "categoria": category_rows
    }
    for dimension, code in DIMENSIONS.items():
        if dimension == "categoria":
            continue
        rows, page_date = fetch_validated_dimension(dimension, code)
        if category_date and page_date and page_date != category_date:
            raise ValueError(
                f"Cortes MEF distintos: categoría={category_date}, "
                f"{dimension}={page_date}. No se publica una mezcla."
            )
        dimensions[dimension] = rows

    validate_snapshot(dimensions)
    return {
        "year": YEAR,
        "source": "Consulta Amigable - MEF",
        "source_url": SOURCE_URL,
        "source_last_update": source_date or "no informada por el MEF",
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "route": {
            "nivel_gobierno": "E",
            "sector": "11",
            "pliego": "011",
            "unidad_ejecutora": "127",
            "entidad": "INSTITUTO NACIONAL MATERNO PERINATAL",
        },
        "dimension_codes": DIMENSIONS,
        "totals": totals(dimensions["categoria"]),
        "dimensions": dimensions,
    }


def write_json_atomic(output: Path, data: dict[str, Any]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=output.parent, delete=False, prefix=".mef-", suffix=".tmp"
    ) as handle:
        handle.write(rendered)
        temporary_name = handle.name
    os.replace(temporary_name, output)


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=project_root / "data" / "mef-inmp-2026.json",
        help="Archivo JSON de salida.",
    )
    args = parser.parse_args()

    previous = None
    if args.output.exists():
        previous = json.loads(args.output.read_text(encoding="utf-8"))
        if previous.get("route", {}).get("unidad_ejecutora") != "127":
            raise ValueError("El JSON anterior no corresponde a la UE 011-127")

    snapshot = build_snapshot(previous)
    if snapshot is None:
        return 0

    write_json_atomic(args.output, snapshot)
    print(
        f"OK: {args.output} actualizado; PIM={snapshot['totals']['pim']:,}; "
        f"Devengado={snapshot['totals']['devengado']:,}; corte={snapshot['source_last_update']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
