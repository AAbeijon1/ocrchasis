#!/usr/bin/env python3
"""Hoja de prueba de la regla de caracteres de la etiqueta (Zebra, TCP 9100).

Imprime una etiqueta por caso:
  1) *123*      asterisco ASCII            -> *123*
  2) ★123★      estrella no ASCII          -> 123
  3) ✳123✳      estrella no ASCII          -> 123
  4) ＊123＊    asterisco fullwidth no ASCII -> 123
  5) *12 3*     espacio interno            -> *123*
  6) 123*       un solo asterisco          -> 123*

Uso:
    python3 scripts/print_label_format_test.py            # valida e imprime
    python3 scripts/print_label_format_test.py --dry-run  # solo valida
"""

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.label_text import normalize_motor          # noqa: E402
from app.services.zebra_print import print_zebra_label        # noqa: E402
from app.config import ZEBRA_HOST, ZEBRA_PORT                 # noqa: E402

CASES = [
    ("asterisco ASCII", "*123*", "*123*"),
    ("estrella no ASCII", "★123★", "123"),
    ("estrella no ASCII (8 puntas)", "✳123✳", "123"),
    ("asterisco fullwidth no ASCII", "＊123＊", "123"),
    ("espacio interno", "*12 3*", "*123*"),
    ("un solo asterisco", "123*", "123*"),
]


def main() -> int:
    dry_run = "--dry-run" in sys.argv
    print(f"Zebra: {ZEBRA_HOST}:{ZEBRA_PORT}  {'(dry-run)' if dry_run else ''}")
    failures = 0

    for i, (desc, raw, expected) in enumerate(CASES, 1):
        got, omitted = normalize_motor(raw)
        ok = got == expected
        print(f"[{i}] {desc}: {raw!r} -> {got!r} "
              f"{'OK' if ok else f'FALLA (esperado {expected!r})'} "
              f"omitidos={omitted!r}")
        if not ok:
            failures += 1
            continue
        if not dry_run:
            printed = print_zebra_label(got, got, caption=f"CASO {i}")
            print(f"    enviado a Zebra: {'OK' if printed else 'FALLO'}")
            if not printed:
                failures += 1
            time.sleep(0.6)

    if failures:
        print(f"\n{failures} caso(s) con error.")
        return 1
    print("\nHoja de prueba OK." if dry_run else "\nHoja de prueba impresa.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
