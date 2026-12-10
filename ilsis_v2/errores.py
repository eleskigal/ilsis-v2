from __future__ import annotations


class ErrorILSIS(Exception):
    pass


class ErrorConfiguracion(ErrorILSIS):
    pass


class ErrorInsumo(ErrorILSIS):
    pass


class ErrorRed(ErrorILSIS):
    pass


class ErrorControl(ErrorILSIS):
    def __init__(self, control: str, detalle: str) -> None:
        super().__init__(f"Control «{control}» no superado: {detalle}")
        self.control = control
        self.detalle = detalle
