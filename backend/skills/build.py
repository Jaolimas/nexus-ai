"""Grava os schemas de cada skill e a trava de versões: `python -m backend.skills.build`.

A trava guarda a impressão digital de cada versão. Mudar uma skill sem aumentar a versão é
recusado, para que o número registrado em uma tarefa sempre aponte para o mesmo código.
"""

import json
import sys

from backend.skills.registry import FOLDER, Skill, load_skills

LOCK = FOLDER / "versions.lock.json"


def schemas(skill: Skill) -> dict[str, str]:
    return {
        name: json.dumps(schema, ensure_ascii=False, indent=2) + "\n"
        for name, schema in (("input", skill.input_schema), ("output", skill.output_schema))
    }


def read_lock() -> dict[str, dict[str, str]]:
    lock: dict[str, dict[str, str]] = json.loads(LOCK.read_text("utf-8")) if LOCK.exists() else {}
    return lock


def main() -> int:
    lock = read_lock()
    for code, skill in load_skills().items():
        version = str(skill.metadata.version)
        recorded = lock.setdefault(code, {}).setdefault(version, skill.fingerprint)
        if recorded != skill.fingerprint:
            print(f"{code} mudou: aumente `version` em metadata.yaml.", file=sys.stderr)
            return 1
        folder = FOLDER / code / "schemas"
        folder.mkdir(exist_ok=True)
        for name, content in schemas(skill).items():
            (folder / f"{name}.json").write_text(content, encoding="utf-8", newline="\n")
    LOCK.write_text(
        json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"{len(lock)} skills conferidas.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
