"""Constrained reads from the local index and atomic offline findings."""

import json
import re
from uuid import uuid4

from census import KNOWLEDGE, ROOT, Fact


class Tools:
    def __init__(self, folder=ROOT / "workspace" / "findings"):
        self.knowledge = KNOWLEDGE
        self.folder = folder
        self.id = uuid4().hex
        self.trace = []
        self.selected = None
        self._indexes = {}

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

    def lookup(self, path, code, year, sex, residence):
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
        # Match parsed fields independently of whitespace or JSON key order.
        rows = []
        for line in file.read_text(encoding="utf8").splitlines():
            row = json.loads(line)
            if (code == "*" or row["code"] == code) and (
                row["year"],
                row["sex"],
                row["residence"],
            ) == (year, sex, residence):
                rows.append(Fact.model_validate(row))
        self.trace.append(
            f"Filter {path} · {code} {year} {sex} {residence} · {len(rows)} rows"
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
        finding = json.loads(text)
        if "trace" in finding:
            finding["trace"] = [*self.trace, f"Edit   findings/{self.id}.json"]
        with tmp.open("x", encoding="utf8") as out:
            json.dump(
                {**obj, "status": "complete", "finding": finding},
                out,
                ensure_ascii=False,
                indent=2,
            )
        tmp.replace(file)
        self.trace.append(f"Edit   findings/{self.id}.json")
