"""Four capabilities. No model-supplied shell program or writable path."""

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4

from census import KNOWLEDGE, ROOT, Fact


@dataclass
class Tool:
    name: str
    execute: Callable
    fields: dict
    description: str


def definitions(registry):
    return [
        dict(
            type="function",
            function=dict(
                name=t.name,
                description=t.description,
                parameters=dict(
                    type="object",
                    properties={k: dict(type=v) for k, v in t.fields.items()},
                    additionalProperties=False,
                    required=list(t.fields),
                ),
            ),
        )
        for t in registry.values()
    ]


class Tools:
    def __init__(self, folder=ROOT / "workspace" / "findings"):
        self.knowledge = KNOWLEDGE
        self.folder = folder
        self.id = uuid4().hex
        self.trace = []
        self.selected = None
        self._indexes = {}
        self.registry = {
            t.name: t
            for t in [
                Tool(
                    "Read",
                    self.read,
                    {"path": "string"},
                    "Read INDEX.json, ontology.json or tenants/<state>/{INDEX,ontology}.json.",
                ),
                Tool(
                    "Bash",
                    self.bash,
                    {
                        "path": "string",
                        "code": "string",
                        "year": "integer",
                        "sex": "string",
                        "residence": "string",
                    },
                    "Filter one indexed fact file. Use * for all codes.",
                ),
                Tool(
                    "Write",
                    self.write,
                    {"text": "string"},
                    "Reserved for creating the finding.",
                ),
                Tool(
                    "Edit",
                    self.edit,
                    {"text": "string"},
                    "Reserved for finalizing the finding.",
                ),
            ]
        }

    def approve(self, tool, args):
        # The model only discovers context. The host owns the audit trail.
        path = args.get("path")
        if not isinstance(path, str) or tool.name not in ("Read", "Bash"):
            return False
        return (
            not self.selected
            or not path.startswith("tenants/")
            or path.startswith(f"tenants/{self.selected}/")
        )

    def source_file(self, path):
        # Only the two path grammars below reach here. A selected state
        # restricts both local retrieval and model lookups.
        if (
            path.startswith("tenants/")
            and self.selected
            and path.split("/")[1] != self.selected
        ):
            raise ValueError("Outside the selected geography")
        current = self.knowledge
        for part in path.split("/"):
            if part in ("", ".", ".."):
                raise ValueError("Invalid source path")
            current = current / part
            if current.is_symlink():
                raise ValueError("Source links are disabled")
        if not current.is_file():
            raise ValueError("Missing source file")
        return current

    def read(self, path):
        if not isinstance(path, str) or not re.fullmatch(
            r"(?:tenants/[a-z]+/)?(?:INDEX|ontology)\.json", path
        ):
            raise ValueError("Only discovery files can be read")
        if path in self._indexes:
            return self._indexes[path]
        text = self.source_file(path).read_text(encoding="utf8")
        self.trace.append(f"Read   {path}")
        self._indexes[path] = json.loads(text)
        return self._indexes[path]

    def bash(self, path, code, year, sex, residence):
        if not isinstance(path, str) or not re.fullmatch(
            r"tenants/[a-z]+/facts/[a-z_]+\.jsonl", path
        ):
            raise ValueError("Unknown fact file")
        file = self.source_file(path)
        if (
            not re.fullmatch(r"\d{2,3}|\*", code)
            or year not in (2001, 2011)
            or sex not in ("male", "female", "persons")
            or residence not in ("total", "rural", "urban")
        ):
            raise ValueError("Invalid dimensions")
        # Fixed-string patterns passed as positional arguments, never shell code.
        match = f'"year":{year},"sex":"{sex}","residence":"{residence}"'
        pattern = '"code":' if code == "*" else f'"code":"{code}"'
        result = subprocess.run(
            [
                "/bin/bash",
                "--noprofile",
                "--norc",
                "-c",
                'set -o pipefail; grep -F -- "$1" "$3" | grep -F -- "$2"',
                "lookup",
                pattern,
                match,
                str(file),
            ],
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if result.returncode not in (0, 1) or result.stderr:
            raise RuntimeError("Fact filtering failed")
        rows = [Fact.model_validate_json(s) for s in result.stdout.splitlines()]
        self.trace.append(
            f"Bash   {path} · {code} {year} {sex} {residence} · {len(rows)} rows"
        )
        return [r.model_dump(mode="json") for r in rows]

    def write(self, text):
        self.folder.mkdir(parents=True, exist_ok=True)
        with (self.folder / f"{self.id}.json").open("x", encoding="utf8") as file:
            file.write(text)
        self.trace.append(f"Write  findings/{self.id}.json")

    def edit(self, text):
        file = self.folder / f"{self.id}.json"
        obj = json.loads(file.read_text(encoding="utf8"))
        if obj.pop("status") != "pending":
            raise ValueError("Already finalized")
        tmp = file.with_suffix(".tmp")
        with tmp.open("x", encoding="utf8") as out:
            json.dump(
                {**obj, "status": "complete", "finding": json.loads(text)},
                out,
                ensure_ascii=False,
                indent=2,
            )
        tmp.replace(file)
        self.trace.append(f"Edit   findings/{self.id}.json")
