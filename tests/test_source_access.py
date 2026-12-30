"""Exercise the actual Census paths that can reach the filesystem."""

import pytest

from agent.model import Call
from agent.tools import Tools

STATES = ("mp", "karnataka", "odisha")


@pytest.mark.parametrize("tenant", STATES)
@pytest.mark.parametrize("target", STATES)
@pytest.mark.parametrize(
    "dataset", ["ontology.json", "INDEX.json", "facts/population.jsonl"]
)
def test_scope(tenant, target, dataset, tmp_path):
    t = Tools(tmp_path)
    t.selected = tenant
    path = f"tenants/{target}/{dataset}"

    def lookup():
        if dataset.endswith("jsonl"):
            return t.lookup(path, "*", 2011, "persons", "total")
        return t.read(path)

    if tenant == target:
        assert lookup()
    else:
        with pytest.raises(ValueError):
            lookup()


@pytest.mark.parametrize(
    "path",
    [
        "/etc/hosts",
        "../INDEX.json",
        "tenants/../ontology.json",
        "tenants/mp/./INDEX.json",
        "tenants/mp//INDEX.json",
        "tenants/mp/INDEX.json\n",
        "tenants/mp/INDEX.json/",
        "tenants/mp/facts/workers.jsonl",
        ".env",
        "",
        None,
        42,
    ],
)
def test_read_only_catalogs(path):
    with pytest.raises(ValueError):
        Tools().read(path)


@pytest.mark.parametrize("component", ["tenants", "mp", "INDEX.json"])
def test_no_indirection(tmp_path, component):
    t = Tools()
    t.knowledge = tmp_path
    destination = tmp_path / "outside"
    destination.write_text("{}")
    path = tmp_path / "tenants/mp/INDEX.json"
    link = next(x for x in [path, *path.parents] if x.name == component)
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(destination)
    with pytest.raises(ValueError, match="links"):
        t.read("tenants/mp/INDEX.json")


@pytest.mark.parametrize("tool", ["Write", "Edit"])
def test_model_cannot_alter_finding(tmp_path, tool):
    with pytest.raises(ValueError):
        Call(tool=tool)
    assert not list(tmp_path.iterdir())
