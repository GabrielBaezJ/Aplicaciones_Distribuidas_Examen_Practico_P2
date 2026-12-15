import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from .errores import CredencialesInvalidas

# SOLID - S: solo autenticación (hash de claves y tokens JWT).
esquema = OAuth2PasswordBearer(tokenUrl="login", auto_error=False)


def hashear(clave: str, sal: bytes | None = None) -> str:
    # Si no se entrega una sal, se genera al azar; PBKDF2 ralentiza intentos masivos de adivinar.
    sal = sal or os.urandom(16)
    return sal.hex() + ":" + hashlib.pbkdf2_hmac("sha256", clave.encode(), sal, 200_000).hex()


def verificar(clave: str, guardado: str) -> bool:
    # La comparación de tiempo constante evita filtrar cuánto coincide el hash.
    return hmac.compare_digest(hashear(clave, bytes.fromhex(guardado.split(":")[0])), guardado)


def crear_token(usuario_id: int) -> str:
    expira = datetime.now(timezone.utc) + timedelta(minutes=30)
    return jwt.encode(
        {"sub": str(usuario_id), "exp": expira}, os.environ["JWT_SECRET"], "HS256"
    )


def usuario_actual(token: str | None = Depends(esquema)) -> int:
    try:
        datos = jwt.decode(
            token or "",
            os.environ["JWT_SECRET"],
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]},
        )
        return int(datos["sub"])
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError) as error:
        raise CredencialesInvalidas("Token ausente, inválido o expirado") from error
