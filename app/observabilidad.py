import json
import logging
import time

from fastapi import FastAPI, Request, Response
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

# SOLID - S: toda la configuración de logs, métricas y trazas vive aquí.
PETICIONES = Counter("http_peticiones_total", "Solicitudes", ["ruta", "estado"])
DURACION = Histogram("http_duracion_segundos", "Tiempo de respuesta", ["ruta"])
TRANSFERENCIAS = Counter("transferencias_total", "Transferencias", ["resultado"])
log = logging.getLogger("billetera")


class FormatoJSON(logging.Formatter):
    def format(self, registro):
        contexto = trace.get_current_span().get_span_context()
        datos = {
            "hora": self.formatTime(registro),
            "nivel": registro.levelname,
            "mensaje": registro.getMessage(),
            "trace_id": format(contexto.trace_id, "032x") if contexto.is_valid else None,
        }
        if registro.exc_info:
            datos["error"] = self.formatException(registro.exc_info)
        return json.dumps(datos, ensure_ascii=False)


def configurar(app: FastAPI):
    salida = logging.StreamHandler()
    salida.setFormatter(FormatoJSON())
    log.addHandler(salida)
    log.setLevel(logging.INFO)

    proveedor = TracerProvider(resource=Resource.create({"service.name": "billetera-api"}))
    proveedor.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(proveedor)

    @app.middleware("http")
    async def medir(request: Request, call_next):
        inicio, estado = time.perf_counter(), 500
        try:
            respuesta = await call_next(request)
            estado = respuesta.status_code
            return respuesta
        finally:
            # Se registran duración y estado también si la petición termina con una excepción.
            ruta = getattr(request.scope.get("route"), "path", "desconocida")
            duracion = time.perf_counter() - inicio
            PETICIONES.labels(ruta, estado).inc()
            DURACION.labels(ruta).observe(duracion)
            if ruta != "/metrics":
                log.info(
                    "%s %s estado=%s ms=%.1f", request.method, ruta, estado, duracion * 1000
                )

    @app.get("/metrics", include_in_schema=False)
    def metricas():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    FastAPIInstrumentor.instrument_app(app, excluded_urls="metrics")
