import os
import logging

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from databricks.sdk import WorkspaceClient
from flask import Flask, render_template, request, redirect, url_for, flash

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ticketing-app")

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-only-change-me")

VALID_STATUSES = ("open", "in_progress", "resolved")
VALID_PRIORITIES = ("low", "medium", "high")

# ---------------------------------------------------------------------------
# Conexão com Lakebase — OAuth token rotativo (60 min), nunca senha estática.
# Em produção (Databricks App), PGUSER = DATABRICKS_CLIENT_ID (service principal).
# Em dev local, PGUSER = seu e-mail Databricks (databricks auth login).
# ---------------------------------------------------------------------------
w = WorkspaceClient()


class OAuthConnection(psycopg.Connection):
    """Gera um token OAuth novo a cada conexão aberta pelo pool."""

    @classmethod
    def connect(cls, conninfo="", **kwargs):
        endpoint_name = os.environ["ENDPOINT_NAME"]
        credential = w.postgres.generate_database_credential(endpoint=endpoint_name)
        kwargs["password"] = credential.token
        return super().connect(conninfo, **kwargs)


PGHOST = os.environ["PGHOST"]
PGDATABASE = os.environ.get("PGDATABASE", "databricks_postgres")
PGUSER = os.environ["PGUSER"]
PGPORT = os.environ.get("PGPORT", "5432")
PGSSLMODE = os.environ.get("PGSSLMODE", "require")

pool = ConnectionPool(
    conninfo=(
        f"dbname={PGDATABASE} user={PGUSER} host={PGHOST} "
        f"port={PGPORT} sslmode={PGSSLMODE}"
    ),
    connection_class=OAuthConnection,
    min_size=1,
    max_size=10,
    open=True,
    kwargs={"row_factory": dict_row},
)


# ---------------------------------------------------------------------------
# Data access — SQL explícito, parametrizado (nunca f-string em query)
# ---------------------------------------------------------------------------
def list_tickets(status_filter: str | None = None):
    query = """
        SELECT t.ticket_id, t.title, t.status, t.priority, t.category,
               t.created_by, t.created_at,
               COUNT(m.message_id) AS message_count
        FROM tickets t
        LEFT JOIN ticket_messages m ON m.ticket_id = t.ticket_id
        {where}
        GROUP BY t.ticket_id
        ORDER BY t.created_at DESC
    """
    where = "WHERE t.status = %(status)s" if status_filter else ""
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query.format(where=where), {"status": status_filter})
            return cur.fetchall()


def get_stats():
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT status, COUNT(*) AS total FROM tickets GROUP BY status"
            )
            rows = cur.fetchall()
    stats = {s: 0 for s in VALID_STATUSES}
    stats.update({r["status"]: r["total"] for r in rows})
    stats["all"] = sum(stats.values())
    return stats


def get_ticket(ticket_id: int):
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM tickets WHERE ticket_id = %(id)s", {"id": ticket_id}
            )
            ticket = cur.fetchone()
            if ticket is None:
                return None, []
            cur.execute(
                """SELECT * FROM ticket_messages
                   WHERE ticket_id = %(id)s
                   ORDER BY created_at ASC""",
                {"id": ticket_id},
            )
            messages = cur.fetchall()
    return ticket, messages


def create_ticket(title: str, created_by: str, priority: str, category: str) -> int:
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO tickets (title, created_by, priority, category)
                   VALUES (%(title)s, %(created_by)s, %(priority)s, %(category)s)
                   RETURNING ticket_id""",
                {
                    "title": title,
                    "created_by": created_by,
                    "priority": priority,
                    "category": category or None,
                },
            )
            return cur.fetchone()["ticket_id"]


def add_message(ticket_id: int, message_text: str, author: str):
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO ticket_messages (ticket_id, message_text, author)
                   VALUES (%(ticket_id)s, %(text)s, %(author)s)""",
                {"ticket_id": ticket_id, "text": message_text, "author": author},
            )


def update_status(ticket_id: int, status: str):
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE tickets SET status = %(status)s WHERE ticket_id = %(id)s",
                {"status": status, "id": ticket_id},
            )


def delete_ticket(ticket_id: int):
    with pool.connection() as conn:
        with conn.cursor() as cur:
            # ON DELETE CASCADE cuida das mensagens filhas
            cur.execute("DELETE FROM tickets WHERE ticket_id = %(id)s", {"id": ticket_id})


# ---------------------------------------------------------------------------
# Rotas
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    status_filter = request.args.get("status") or None
    if status_filter and status_filter not in VALID_STATUSES:
        status_filter = None
    tickets = list_tickets(status_filter)
    stats = get_stats()
    return render_template(
        "index.html",
        tickets=tickets,
        stats=stats,
        active_filter=status_filter,
        statuses=VALID_STATUSES,
        priorities=VALID_PRIORITIES,
    )


@app.route("/tickets", methods=["POST"])
def create_ticket_route():
    title = (request.form.get("title") or "").strip()
    created_by = (request.form.get("created_by") or "").strip()
    priority = request.form.get("priority", "medium")
    category = (request.form.get("category") or "").strip()

    errors = []
    if not title:
        errors.append("Título é obrigatório.")
    elif len(title) > 200:
        errors.append("Título deve ter no máximo 200 caracteres.")
    if not created_by:
        errors.append("Criado por é obrigatório.")
    if priority not in VALID_PRIORITIES:
        errors.append("Prioridade inválida.")

    if errors:
        for e in errors:
            flash(e, "error")
        return redirect(url_for("index"))

    ticket_id = create_ticket(title, created_by, priority, category)
    flash(f"Ticket #{ticket_id} criado.", "success")
    return redirect(url_for("ticket_detail", ticket_id=ticket_id))


@app.route("/tickets/<int:ticket_id>")
def ticket_detail(ticket_id):
    ticket, messages = get_ticket(ticket_id)
    if ticket is None:
        flash(f"Ticket #{ticket_id} não encontrado.", "error")
        return redirect(url_for("index"))
    return render_template(
        "ticket.html", ticket=ticket, messages=messages, statuses=VALID_STATUSES
    )


@app.route("/tickets/<int:ticket_id>/messages", methods=["POST"])
def add_message_route(ticket_id):
    message_text = (request.form.get("message_text") or "").strip()
    author = (request.form.get("author") or "").strip()

    if not message_text:
        flash("Mensagem não pode ser vazia.", "error")
        return redirect(url_for("ticket_detail", ticket_id=ticket_id))
    if not author:
        flash("Autor é obrigatório.", "error")
        return redirect(url_for("ticket_detail", ticket_id=ticket_id))

    add_message(ticket_id, message_text, author)
    flash("Mensagem adicionada.", "success")
    return redirect(url_for("ticket_detail", ticket_id=ticket_id))


@app.route("/tickets/<int:ticket_id>/status", methods=["POST"])
def update_status_route(ticket_id):
    status = request.form.get("status")
    if status not in VALID_STATUSES:
        flash("Status inválido.", "error")
        return redirect(url_for("ticket_detail", ticket_id=ticket_id))

    update_status(ticket_id, status)
    flash(f"Status atualizado para '{status}'.", "success")
    return redirect(url_for("ticket_detail", ticket_id=ticket_id))


@app.route("/tickets/<int:ticket_id>/delete", methods=["POST"])
def delete_ticket_route(ticket_id):
    delete_ticket(ticket_id)
    flash(f"Ticket #{ticket_id} excluído.", "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)
