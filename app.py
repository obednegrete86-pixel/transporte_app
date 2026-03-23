import sqlite3
from csv import writer
from datetime import datetime
from io import StringIO
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request

BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "registros.db"

app = Flask(__name__)
MIN_NIVEL = 0.0
MAX_NIVEL = 100.0


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha TEXT NOT NULL,
                id_unidad TEXT,
                cliente TEXT,
                operador TEXT,
                aceite REAL,
                refrigerante REAL,
                hidraulico REAL,
                balatas INTEGER,
                focos INTEGER
            )
            """
        )


def to_float(value: str):
    if value is None:
        return None
    cleaned = str(value).strip()
    if cleaned == "":
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def is_valid_range(value) -> bool:
    return value is None or (MIN_NIVEL <= value <= MAX_NIVEL)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/guardar", methods=["POST"])
def guardar():
    payload = request.get_json(silent=True) or request.form

    now = datetime.now()
    fecha_iso = now.date().isoformat()

    data = {
        "fecha": fecha_iso,
        "id_unidad": str(payload.get("id_unidad", "")).strip() or None,
        "cliente": str(payload.get("cliente", "")).strip() or None,
        "operador": str(payload.get("operador", "")).strip() or None,
        "aceite": to_float(payload.get("aceite")),
        "refrigerante": to_float(payload.get("refrigerante")),
        "hidraulico": to_float(payload.get("hidraulico")),
        "balatas": 1 if payload.get("balatas") in [True, "true", "on", "1", 1] else 0,
        "focos": 1 if payload.get("focos") in [True, "true", "on", "1", 1] else 0,
    }

    if not all(
        [
            is_valid_range(data["aceite"]),
            is_valid_range(data["refrigerante"]),
            is_valid_range(data["hidraulico"]),
        ]
    ):
        return (
            jsonify(
                {
                    "ok": False,
                    "message": f"Los niveles deben estar entre {MIN_NIVEL:g} y {MAX_NIVEL:g}",
                }
            ),
            400,
        )

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO registros (
                fecha, id_unidad, cliente, operador, aceite, refrigerante,
                hidraulico, balatas, focos
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["fecha"],
                data["id_unidad"],
                data["cliente"],
                data["operador"],
                data["aceite"],
                data["refrigerante"],
                data["hidraulico"],
                data["balatas"],
                data["focos"],
            ),
        )

    return jsonify({"ok": True, "message": "Registro guardado correctamente"})


@app.route("/datos", methods=["GET"])
def datos():
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                fecha,
                COUNT(*) AS unidades_atendidas,
                SUM(COALESCE(aceite, 0)) AS sum_aceite,
                SUM(COALESCE(refrigerante, 0)) AS sum_refrigerante,
                SUM(COALESCE(hidraulico, 0)) AS sum_hidraulico,
                SUM(COALESCE(balatas, 0)) AS sum_balatas,
                SUM(COALESCE(focos, 0)) AS sum_focos
            FROM registros
            GROUP BY fecha
            ORDER BY fecha
            """
        ).fetchall()
        historial_rows = conn.execute(
            """
            SELECT
                fecha, id_unidad, cliente, operador,
                COALESCE(aceite, 0) AS aceite,
                COALESCE(refrigerante, 0) AS refrigerante,
                COALESCE(hidraulico, 0) AS hidraulico,
                COALESCE(balatas, 0) AS balatas,
                COALESCE(focos, 0) AS focos
            FROM registros
            ORDER BY id DESC
            LIMIT 100
            """
        ).fetchall()

    labels = []
    unidades = []
    aceite = []
    refrigerante = []
    hidraulico = []
    balatas = []
    focos = []

    for row in rows:
        dt = datetime.strptime(row["fecha"], "%Y-%m-%d")
        labels.append(dt.strftime("%d-%b"))
        unidades.append(int(row["unidades_atendidas"] or 0))
        aceite.append(float(row["sum_aceite"] or 0))
        refrigerante.append(float(row["sum_refrigerante"] or 0))
        hidraulico.append(float(row["sum_hidraulico"] or 0))
        balatas.append(int(row["sum_balatas"] or 0))
        focos.append(int(row["sum_focos"] or 0))

    historial = []
    for row in historial_rows:
        dt = datetime.strptime(row["fecha"], "%Y-%m-%d")
        historial.append(
            {
                "fecha": dt.strftime("%d-%b"),
                "id_unidad": row["id_unidad"] or "",
                "cliente": row["cliente"] or "",
                "operador": row["operador"] or "",
                "aceite": float(row["aceite"] or 0),
                "refrigerante": float(row["refrigerante"] or 0),
                "hidraulico": float(row["hidraulico"] or 0),
                "balatas": int(row["balatas"] or 0),
                "focos": int(row["focos"] or 0),
            }
        )

    return jsonify(
        {
            "labels": labels,
            "linea_unidades": unidades,
            "stack_aceite": aceite,
            "stack_refrigerante": refrigerante,
            "stack_hidraulico": hidraulico,
            "stack_balatas": balatas,
            "stack_focos": focos,
            "historial": historial,
        }
    )


def fetch_registros_export():
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT
                fecha, id_unidad, cliente, operador, aceite, refrigerante,
                hidraulico, balatas, focos
            FROM registros
            ORDER BY fecha, id
            """
        ).fetchall()


@app.route("/exportar/csv", methods=["GET"])
def exportar_csv():
    rows = fetch_registros_export()
    output = StringIO()
    csv_writer = writer(output)
    csv_writer.writerow(
        [
            "fecha",
            "id_unidad",
            "cliente",
            "operador",
            "aceite",
            "refrigerante",
            "hidraulico",
            "balatas",
            "focos",
        ]
    )
    for row in rows:
        csv_writer.writerow(
            [
                row["fecha"],
                row["id_unidad"],
                row["cliente"],
                row["operador"],
                row["aceite"],
                row["refrigerante"],
                row["hidraulico"],
                row["balatas"],
                row["focos"],
            ]
        )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="registros_{timestamp}.csv"'
        },
    )


@app.route("/exportar/excel", methods=["GET"])
def exportar_excel():
    rows = fetch_registros_export()
    output = StringIO()
    output.write(
        "\t".join(
            [
                "fecha",
                "id_unidad",
                "cliente",
                "operador",
                "aceite",
                "refrigerante",
                "hidraulico",
                "balatas",
                "focos",
            ]
        )
        + "\n"
    )
    for row in rows:
        output.write(
            "\t".join(
                [
                    str(row["fecha"] or ""),
                    str(row["id_unidad"] or ""),
                    str(row["cliente"] or ""),
                    str(row["operador"] or ""),
                    str(row["aceite"] or ""),
                    str(row["refrigerante"] or ""),
                    str(row["hidraulico"] or ""),
                    str(row["balatas"] or 0),
                    str(row["focos"] or 0),
                ]
            )
            + "\n"
        )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Response(
        output.getvalue(),
        mimetype="application/vnd.ms-excel; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="registros_{timestamp}.xls"'
        },
    )


init_db()


if __name__ == "__main__":
 
 import os

port = int(os.environ.get("PORT", 5000))
app.run(host="0.0.0.0", port=port)
