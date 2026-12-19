#!/usr/bin/env python3
"""Imprime una etiqueta de prueba en la Zebra ZD421 (ZPL por TCP raw).

Uso:
    python scripts/print_zebra_test.py

No requiere dependencias (solo stdlib socket). La etiqueta es 50x25 mm,
equivalente a 400x200 dots a 203 dpi (8 dots/mm).
"""

import os
import socket

HOST = os.getenv("ZEBRA_HOST", "localhost")
PORT = int(os.getenv("ZEBRA_PORT", "9100"))

# 50 mm x 8 = 400 dots de ancho; 25 mm x 8 = 200 dots de alto
ZPL = (
    "^XA"
    "^PW400"
    "^LL200"
    "^MNN"
    "^FO20,20^A0N,40,40^FDETIQUETA DE PRUEBA^FS"
    "^FO20,80^BCN,70,Y,N,N^FDTEST-12345^FS"
    "^FO20,165^A0N,25,25^FDTEST-12345^FS"
    "^XZ"
)


def main():
    try:
        sock = socket.create_connection((HOST, PORT), timeout=10)
    except OSError as e:
        print(f"ERROR: no se pudo conectar a {HOST}:{PORT} -> {e}")
        return 1

    try:
        sock.sendall(ZPL.encode("ascii"))
    finally:
        sock.close()

    print(f"OK: etiqueta enviada a {HOST}:{PORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())