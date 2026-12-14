# SOLID - S: este módulo solo define los errores del negocio.
class ErrorNegocio(Exception):
    estado = 400


class CredencialesInvalidas(ErrorNegocio):
    estado = 401


class CuentaNoEncontrada(ErrorNegocio):
    estado = 404


class SaldoInsuficiente(ErrorNegocio):
    estado = 409


class FallaSimulada(ErrorNegocio):
    estado = 500
