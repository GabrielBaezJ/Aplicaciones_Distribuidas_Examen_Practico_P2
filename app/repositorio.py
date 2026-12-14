import os
from contextlib import contextmanager

import psycopg
from opentelemetry import trace
from psycopg.rows import dict_row

tracer = trace.get_tracer(__name__)


def conectar():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=3)


# SOLID - S: el lector concentra las consultas de cuentas e historial.
class LectorPostgres:
    def _consultar(self, sql, params=()):
        with conectar() as conexion:
            return conexion.execute(sql, params).fetchall()

    def usuario_por_nombre(self, nombre):
        filas = self._consultar("SELECT * FROM usuarios WHERE nombre=%s", (nombre,))
        return filas[0] if filas else None

    def historial(self, usuario_id):
        return self._consultar(
            "SELECT * FROM transferencias WHERE origen=%s OR destino=%s ORDER BY id DESC LIMIT 20",
            (usuario_id, usuario_id),
        )

    def total_dinero(self):
        return self._consultar("SELECT SUM(saldo) AS total FROM usuarios")[0]["total"]


class EscritorPostgres:
    def __init__(self, conn):
        self.conn = conn

    def bloquear(self, ids):
        # ACID - Aislamiento: FOR UPDATE bloquea las filas hasta el COMMIT/ROLLBACK.
        # El ORDER BY hace que todos bloqueen en el mismo orden (evita interbloqueos).
        with tracer.start_as_current_span("db.bloquear_cuentas"):
            filas = self.conn.execute(
                "SELECT id, saldo FROM usuarios WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
                (ids,),
            ).fetchall()
        return {fila["id"]: fila["saldo"] for fila in filas}

    def ajustar_saldo(self, usuario_id, delta):
        with tracer.start_as_current_span("db.ajustar_saldo"):
            self.conn.execute(
                "UPDATE usuarios SET saldo = saldo + %s WHERE id=%s", (delta, usuario_id)
            )

    def registrar(self, origen, destino, monto, comision):
        with tracer.start_as_current_span("db.registrar_transferencia"):
            return self.conn.execute(
                "INSERT INTO transferencias (origen,destino,monto,comision) "
                "VALUES (%s,%s,%s,%s) RETURNING id",
                (origen, destino, monto, comision),
            ).fetchone()["id"]


@contextmanager
def unidad_postgres():
    # ACID - Atomicidad: si el bloque termina bien se hace COMMIT;
    # ante cualquier excepción psycopg hace ROLLBACK de todo.
    with conectar() as conn:
        yield EscritorPostgres(conn)
