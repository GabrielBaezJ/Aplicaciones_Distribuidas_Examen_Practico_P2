# Billetera Campus

API de billetera digital para pagos entre estudiantes. El sistema permite consultar el saldo propio, transferir dinero con modalidades normal o express y revisar el historial. PostgreSQL guarda los saldos y movimientos; Docker Compose levanta la API y los servicios de observabilidad.

## Tecnologías

- Python 3.12, FastAPI y Uvicorn.
- PostgreSQL 16 con psycopg para persistencia transaccional.
- JWT y OAuth2 Password Flow para autenticación.
- Prometheus para métricas y OpenTelemetry con Jaeger para trazas.
- Docker Compose para ejecutar la API, la base de datos y la observabilidad.

## Requisitos funcionales

1. Iniciar sesión y obtener un token JWT.
2. Consultar únicamente la cuenta propia.
3. Transferir fondos a otra cuenta: normal sin comisión o express con comisión del 2 %.
4. Consultar el historial propio de transferencias.
5. Consultar el total de dinero del sistema mediante la operación de auditoría.

En este proyecto todos esos endpoints, salvo el inicio de sesión y las métricas, requieren un token válido. La ruta `/auditoria` no usa un rol administrativo separado: cualquier usuario autenticado puede consultarla.

## Estructura del proyecto

```text
billetera-campus/
├── app/
│   ├── main.py             # rutas HTTP, autenticación y manejo de excepciones
│   ├── servicio.py         # reglas y transacción de transferencias
│   ├── puertos.py          # contratos de lectura, escritura y unidad de trabajo
│   ├── repositorio.py      # consultas y persistencia PostgreSQL
│   ├── comisiones.py       # estrategias de comisión normal y express
│   ├── seguridad.py        # hashes, emisión y validación de JWT
│   ├── errores.py          # excepciones de negocio
│   └── observabilidad.py   # logs, métricas, spans y configuración OTLP
├── db/init.sql             # tablas, relaciones y restricciones de integridad
├── scripts/concurrencia.py # escenario de 20 transferencias simultáneas
├── docker-compose.yml
├── Dockerfile
├── prometheus.yml
└── requirements.txt
```

## Requisitos para ejecutar

- Windows con Docker Desktop iniciado, o Linux/macOS con Docker Engine y Docker Compose v2.
- Puertos locales `8000`, `9090` y `16686` disponibles.
- Conexión a Internet la primera vez para descargar imágenes e instalar dependencias.

## Levantar el sistema con Docker

Abre PowerShell y ejecuta:

```powershell
Set-Location 'D:\Descargas\billetera-campus_corregido\billetera-campus'
docker compose up --build -d
docker compose ps
```

Compose espera a que PostgreSQL responda al chequeo de salud antes de iniciar la API. Cuando los contenedores estén activos, abre:

| Servicio | Dirección | Para qué sirve |
|---|---|---|
| Swagger UI | http://localhost:8000/docs | Probar la API y autorizar solicitudes con JWT |
| Métricas de la API | http://localhost:8000/metrics | Ver métricas en formato Prometheus |
| Prometheus | http://localhost:9090 | Consultar las series recolectadas |
| Jaeger | http://localhost:16686 | Buscar trazas del servicio `billetera-api` |

Para ver los registros en vivo:

```powershell
docker compose logs -f api
```

Para detener los servicios conservando la base de datos:

```powershell
docker compose down
```

La base PostgreSQL se conserva en el volumen `datos`. Para reiniciar también la base de datos y borrar sus registros de demostración:

```powershell
docker compose down -v
```

Ese último comando elimina permanentemente el volumen local `datos` de este proyecto.

## Cuentas de demostración

En una base de datos nueva, el arranque crea primero la cuenta `sistema` y luego las cuentas de práctica:

| Usuario | ID inicial | Clave | Saldo inicial |
|---|---:|---|---:|
| `ana` | 2 | `Clave123` | 100.00 |
| `luis` | 3 | `Clave123` | 100.00 |

Los ID 2 y 3 corresponden al volumen nuevo inicializado por el proyecto. Si ya existían datos en el volumen, consulta los usuarios guardados antes de usar esos ID.

Las claves, contraseña de PostgreSQL y `JWT_SECRET` que aparecen en `docker-compose.yml` son solo para la demostración local. No expongas esta configuración a Internet ni reutilices esas claves en un entorno real.

## Recorrido rápido en Swagger

1. Abre http://localhost:8000/docs.
2. Usa `POST /login` con el formulario `application/x-www-form-urlencoded`, por ejemplo `username=luis` y `password=Clave123`. La respuesta contiene `access_token`.
3. Pulsa **Authorize** e ingresa las mismas credenciales para que Swagger envíe el token Bearer.
4. Prueba `GET /usuarios/luis` para ver el saldo propio. `GET /usuarios/ana` con el token de Luis debe rechazarse con `403`.
5. Prueba `POST /transferencias` con este cuerpo para una transferencia normal de 10:

   ```json
   {
     "destino": 2,
     "monto": 10,
     "tipo": "normal"
   }
   ```

   Para la modalidad express usa `"tipo": "express"`; la comisión calculada es el 2 %.
6. Consulta `GET /transferencias` para ver el historial propio y `GET /auditoria` para consultar el total de dinero.

## Cómo demostrar los requisitos del examen

### Principios SOLID

Las ubicaciones están identificadas en comentarios del código:

- **S, responsabilidad única:** `ServicioTransferencias` reúne las reglas de transferencia; `seguridad.py`, `observabilidad.py` y `errores.py` se ocupan de responsabilidades distintas.
- **O, abierto/cerrado:** `comisiones.py` permite añadir una estrategia y registrarla en `COMISIONES` sin modificar el servicio de transferencias.
- **L, sustitución de Liskov:** `SinComision` y `ComisionExpress` implementan el contrato `Comision` y pueden sustituirse en el registro.
- **I, segregación de interfaces:** `puertos.py` mantiene contratos pequeños separados para lectura, escritura y unidad de trabajo.
- **D, inversión de dependencias:** `ServicioTransferencias` recibe `UnidadDeTrabajo`; la lógica de negocio no crea ni depende directamente de una conexión PostgreSQL.

### Transacciones ACID

- **Atomicidad:** los cambios de saldos y el registro de la transferencia ocurren dentro de `unidad_postgres()`. Si se produce una excepción, la unidad de trabajo revierte la transacción.
- **Consistencia:** se validan el saldo suficiente, el importe positivo, la comisión no negativa y las reglas de destino. `db/init.sql` agrega restricciones `CHECK`, claves primarias y foráneas.
- **Aislamiento:** `EscritorPostgres.bloquear()` usa `SELECT ... FOR UPDATE` y bloquea las filas en orden de ID. `scripts/concurrencia.py` lanza 20 transferencias simultáneas para mostrar el resultado.
- **Durabilidad:** PostgreSQL confirma los cambios en el volumen Docker `datos`, que permanece tras `docker compose down`.

Para mostrar el rollback, consulta primero el saldo con `GET /usuarios/luis`, y luego envía una transferencia con el campo `simular_fallo` en `true`:

```json
{
  "destino": 2,
  "monto": 10,
  "tipo": "normal",
  "simular_fallo": true
}
```

La API devuelve un error de demostración después del débito, pero antes del crédito; revisa otra vez los saldos para mostrar que PostgreSQL revirtió la transacción completa. Este campo existe para la demostración académica.

Para ejecutar el escenario concurrente desde el contenedor:

```powershell
docker compose exec api python scripts/concurrencia.py
```

El script envía 20 transferencias de 10 desde Luis a Ana, muestra cuántas se confirmaron o rechazaron por saldo insuficiente, y compara saldo y total antes y después. Conviene ejecutarlo sobre el volumen de demostración recién creado, porque modifica los saldos.

### Manejo de excepciones

`app/errores.py` define errores de negocio y `app/main.py` los convierte en respuestas HTTP. Durante la exposición puedes mostrar, entre otros, `401` por credenciales o token inválidos, `403` al consultar otra cuenta, `404` por una cuenta inexistente, `409` por saldo insuficiente, `503` cuando PostgreSQL no está disponible y `500` por la falla simulada o un error inesperado. Las respuestas no exponen el detalle interno de fallos inesperados.

### Observabilidad

- **Logs:** se escriben como JSON en la salida del contenedor. Sigue los eventos de la API con `docker compose logs -f api`.
- **Métricas:** `/metrics` publica contadores de solicitudes y transferencias y un histograma de duración; Prometheus recolecta la API cada cinco segundos.
- **Trazas:** OpenTelemetry instrumenta las solicitudes de FastAPI y crea spans para el servicio de transferencias y las operaciones de base de datos. OTLP envía las trazas a Jaeger; abre su interfaz en http://localhost:16686 y busca `billetera-api`.

### Autenticación

`POST /login` valida la contraseña almacenada como hash PBKDF2 y emite un JWT HS256 con vencimiento de 30 minutos. Las rutas de cuenta, transferencias e historial exigen el token Bearer. En la exposición muestra un inicio de sesión correcto, consulta una ruta protegida con el token y repite una solicitud sin token para ver el rechazo `401`.

## Guion sugerido para la defensa (máximo 15 minutos)

1. **Problema y funciones (1 min):** pagos entre estudiantes y requisitos funcionales.
2. **Arquitectura y SOLID (2 min):** estructura por capas, contratos y estrategias de comisión.
3. **Docker en vivo (2 min):** mostrar `Dockerfile` y `docker-compose.yml`, levantar con Compose y revisar `docker compose ps`.
4. **Autenticación (2 min):** iniciar sesión, mostrar el token, consultar saldo propio y rechazo sin token o al consultar otra cuenta.
5. **ACID (3 min):** transferencia normal/express, fallo simulado y comparación de saldos antes/después.
6. **Aislamiento y consistencia (2 min):** explicar bloqueos de fila y ejecutar `scripts/concurrencia.py`; verificar el total auditado.
7. **Excepciones y observabilidad (2 min):** mostrar una respuesta de error, logs, métricas y traza Jaeger.
8. **Decisiones y cierre (1 min):** resumir límites y explicar por qué se eligió PostgreSQL con transacciones.

## Entrega

El examen solicita un README con descripción, requisitos funcionales e instrucciones reproducibles, además del código y configuraciones necesarias en un repositorio público de GitHub. Este directorio no contiene un repositorio Git inicializado; al terminar la revisión, crea o usa el repositorio público que corresponda y entrega su enlace en la plataforma de la universidad.

## Límites de la demostración

- Las cuentas, claves de base de datos y `JWT_SECRET` actuales son valores de demostración local.
- El token vence a los 30 minutos.
- Los usuarios de práctica se insertan al iniciar solo cuando no existen; por eso, al conservar `datos`, las claves o saldos iniciales no se vuelven a crear ni restablecer.
- El proyecto no implementa roles diferentes para `/auditoria`; cualquier usuario autenticado puede consultar el total.
- No se incluyen capturas pregrabadas en el directorio. Las rutas Swagger, Prometheus y Jaeger permiten mostrar el funcionamiento en vivo.