#!/usr/bin/env python3
"""Сборка .plugin для exteraGram: translator.py + plugin_main.py -> dist/ksepom_translator.plugin.

Запуск:
    python3 exteragram/build_plugin.py
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
TRANSLATOR = PROJECT / "translator.py"
PLUGIN_MAIN = HERE / "plugin_main.py"
OUT = HERE / "dist" / "ksepom_translator.plugin"


def _translator_source() -> str:
    source = TRANSLATOR.read_text(encoding="utf-8")
    # Блок ручного запуска translator.py в плагине не нужен.
    marker = 'if __name__ == "__main__":'
    cut = source.find(marker)
    if cut != -1:
        source = source[:cut].rstrip() + "\n"
    return source


def build() -> Path:
    combined = _translator_source().rstrip() + "\n\n\n" + PLUGIN_MAIN.read_text(encoding="utf-8")

    # Проверяем синтаксис и метаданные до записи.
    tree = ast.parse(combined, filename=str(OUT))
    meta = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id.startswith("__") and target.id.endswith("__"):
                try:
                    meta[target.id] = ast.literal_eval(node.value)
                except Exception:
                    pass
    for required in ("__id__", "__name__", "__description__", "__author__", "__version__"):
        if required not in meta:
            raise SystemExit(f"В плагине нет обязательного метаданного {required}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(combined, encoding="utf-8")
    return OUT


def main() -> int:
    out = build()
    print(f"Собрано: {out}")
    print(f"Размер: {out.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    sys.exit(main())
