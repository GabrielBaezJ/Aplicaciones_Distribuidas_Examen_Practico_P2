import logging
import os
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Literal

import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

from . import observabilidad, seguridad
from .errores import CredencialesInvalidas, ErrorNegocio
from .puertos import LectorCuentas
from .repositorio import LectorPostgres, conectar, unidad_postgres
from .servicio import ServicioTransferencias

log = logging.getLogger("billetera")


@asynccontextmanager
async def arranque(app):
    with conectar() as conexion:
        # ON CONFLICT evita reemplazar cuentas creadas previamente al reiniciar.
        for nombre, saldo in (("sistema", 0), ("ana", 100), ("luis", 100)):
            clave = seguridad.hashear("Clave123" if saldo else os.urandom(16).hex())
            conexion.execute(
                "INSERT INTO usuarios (nombre,clave_hash,saldo) VALUES (%s,%s,%s) "
                "ON CONFLICT (nombre) DO NOTHING",
                (nombre, clave, saldo),
            )
    yield


app = FastAPI(title="Billetera Campus", lifespan=arranque)
observabilidad.configurar(app)
lector: LectorCuentas = LectorPostgres()
servicio = ServicioTransferencias(unidad_postgres)


def error(estado: int, mensaje: str):
    return JSONResponse({"error": mensaje}, status_code=estado)


@app.exception_handler(ErrorNegocio)
def negocio(_: Request, e: ErrorNegocio):
    log.warning("error de negocio: %s", e)
    return error(e.estado, str(e))


@app.exception_handler(psycopg.OperationalError)
def sin_bd(_: Request, e: Exception):
    log.error("base de datos no disponible: %s", e)
    return error(503, "Base de datos no disponible")


@app.exception_handler(Exception)
def inesperado(_: Request, e: Exception):
    log.error("error no controlado", exc_info=e)
    return error(500, "Error interno")


class Transferencia(BaseModel):
    destino: int = Field(gt=0, examples=[3])
    monto: Decimal = Field(gt=0, le=10000, decimal_places=2, examples=[10])
    tipo: Literal["normal", "express"] = "normal"
    simular_fallo: bool = False


@app.post("/login")
def login(formulario: OAuth2PasswordRequestForm = Depends()):
    usuario = lector.usuario_por_nombre(formulario.username)
    if not usuario or not seguridad.verificar(formulario.password, usuario["clave_hash"]):
        raise CredencialesInvalidas("Usuario o clave incorrectos")
    log.info("inicio de sesión usuario=%s", usuario["id"])
    return {"access_token": seguridad.crear_token(usuario["id"]), "token_type": "bearer"}


@app.get("/usuarios/{nombre}")
def ver_cuenta(nombre: str, actual: int = Depends(seguridad.usuario_actual)):
    usuario = lector.usuario_por_nombre(nombre)
    # El token identifica al dueño; conocer otro nombre no concede acceso a su saldo.
    if not usuario or usuario["id"] != actual:
        return error(403, "Solo puede consultar su propia cuenta")
    return {"id": usuario["id"], "nombre": usuario["nombre"], "saldo": usuario["saldo"]}


@app.post("/transferencias", status_code=201)
def transferir(transferencia: Transferencia, actual: int = Depends(seguridad.usuario_actual)):
    return servicio.transferir(
        actual,
        transferencia.destino,
        transferencia.monto,
        transferencia.tipo,
        transferencia.simular_fallo,
    )


@app.get("/transferencias")
def historial(actual: int = Depends(seguridad.usuario_actual)):
    return lector.historial(actual)


@app.get("/auditoria")
def auditoria(actual: int = Depends(seguridad.usuario_actual)):
    return {"total_dinero": lector.total_dinero()}
