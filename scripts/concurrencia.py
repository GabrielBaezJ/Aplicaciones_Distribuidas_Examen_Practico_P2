"""20 transferencias simultáneas de 10 desde luis hacia ana (prueba de aislamiento)."""

import json
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "http://localhost:8000"


def pedir(ruta, data=None, token=None, tipo="application/json"):
    solicitud = urllib.request.Request(BASE + ruta, data=data, headers={"Content-Type": tipo})
    if token:
        solicitud.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(solicitud) as respuesta:
            return respuesta.status, json.load(respuesta)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


form = urllib.parse.urlencode({"username": "luis", "password": "Clave123"}).encode()
token = pedir("/login", form, tipo="application/x-www-form-urlencoded")[1]["access_token"]
saldo = lambda: pedir("/usuarios/luis", token=token)[1]["saldo"]
total = lambda: pedir("/auditoria", token=token)[1]["total_dinero"]

print("Antes  -> saldo luis:", saldo(), "| total:", total())
cuerpo = json.dumps({"destino": 2, "monto": 10}).encode()
# Las solicitudes simultáneas compiten por el mismo saldo; solo las que caben deben confirmarse.
with ThreadPoolExecutor(20) as hilos:
    estados = list(hilos.map(lambda _: pedir("/transferencias", cuerpo, token)[0], range(20)))
print("Confirmadas:", estados.count(201), "| Rechazadas:", estados.count(409))
print("Después -> saldo luis:", saldo(), "| total:", total())
