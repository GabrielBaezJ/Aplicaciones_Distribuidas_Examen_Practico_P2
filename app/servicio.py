import logging
from decimal import Decimal

from opentelemetry import trace

from .comisiones import COMISIONES
from .errores import CuentaNoEncontrada, ErrorNegocio, FallaSimulada, SaldoInsuficiente
from .observabilidad import TRANSFERENCIAS
from .puertos import UnidadDeTrabajo

log = logging.getLogger("billetera")
tracer = trace.get_tracer(__name__)
ID_SISTEMA = 1  # cuenta que recibe las comisiones


# SOLID - S: solo contiene las reglas de una transferencia.
class ServicioTransferencias:
    # SOLID - D: depende de la abstracción UnidadDeTrabajo, no de PostgreSQL.
    def __init__(self, unidad: UnidadDeTrabajo):
        self.unidad = unidad

    def transferir(
        self, origen: int, destino: int, monto: Decimal, tipo: str, simular_fallo: bool = False
    ) -> dict:
        comision = COMISIONES[tipo].calcular(monto)
        try:
            with tracer.start_as_current_span("servicio.transferir"):
                if destino in (origen, ID_SISTEMA):
                    raise ErrorNegocio("Destino no permitido")
                with self.unidad() as repo:
                    saldos = repo.bloquear([ID_SISTEMA, origen, destino])
                    if origen not in saldos or destino not in saldos:
                        raise CuentaNoEncontrada("La cuenta no existe")
                    # ACID - Consistencia: regla de negocio (además del CHECK en la BD)
                    if saldos[origen] < monto + comision:
                        raise SaldoInsuficiente("Saldo insuficiente")
                    # El débito incluye la comisión; esta se acredita a la cuenta del sistema.
                    repo.ajustar_saldo(origen, -(monto + comision))
                    if simular_fallo:  # escenario de Atomicidad: falla a mitad de camino
                        raise FallaSimulada("Falla simulada después del débito")
                    repo.ajustar_saldo(destino, monto)
                    repo.ajustar_saldo(ID_SISTEMA, comision)
                    id_transferencia = repo.registrar(origen, destino, monto, comision)
        except Exception as e:
            TRANSFERENCIAS.labels("rechazada").inc()
            log.warning(
                "transferencia revertida origen=%s destino=%s motivo=%s", origen, destino, e
            )
            raise
        TRANSFERENCIAS.labels("confirmada").inc()
        log.info(
            "transferencia confirmada id=%s origen=%s destino=%s",
            id_transferencia,
            origen,
            destino,
        )
        return {"id": id_transferencia, "monto": monto, "comision": comision}
