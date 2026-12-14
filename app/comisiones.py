from decimal import Decimal
from typing import Protocol


class Comision(Protocol):
    def calcular(self, monto: Decimal) -> Decimal: ...


# SOLID - L: toda implementación recibe un monto y devuelve un Decimal >= 0,
# así cualquiera sustituye a otra sin cambiar el servicio.
class SinComision:
    def calcular(self, monto: Decimal) -> Decimal:
        return Decimal("0.00")


class ComisionExpress:
    def calcular(self, monto: Decimal) -> Decimal:
        return (monto * Decimal("0.02")).quantize(Decimal("0.01"))


# SOLID - O: un tipo nuevo se agrega con una clase y una entrada aquí;
# ServicioTransferencias no se modifica.
COMISIONES: dict[str, Comision] = {"normal": SinComision(), "express": ComisionExpress()}
