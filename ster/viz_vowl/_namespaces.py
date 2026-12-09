"""Which namespace a graph node belongs to, so the page can colour nodes of one namespace alike."""

from __future__ import annotations

from ..generated_prefixes import namespace_of

DATATYPE: str = "datatype"


def node_namespace(uri: str, node_type: str) -> dict[str, str]:
    """``{"ns": namespace}`` for an entity node; nothing for a datatype node.

    A datatype (``xsd:string`` and the like) is a built-in the graph draws as a range, not something the
    ontology defines, so it belongs to no namespace worth a colour.
    """
    if node_type == DATATYPE:
        return {}
    return {"ns": namespace_of(uri)}
