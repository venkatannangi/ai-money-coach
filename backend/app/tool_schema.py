"""Makes tool formats easy for open models to follow."""

from app import settings  # noqa: F401  (must come before the ADK imports)

from google.adk.tools import FunctionTool


def inline_refs(schema: dict) -> dict:
    """Replace every $ref with the definition it points to.

    The gpt-oss models guess field names when a list item is only a $ref.
    """
    definitions = schema.get("$defs", {})

    def expand(node):
        if isinstance(node, list):
            return [expand(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            target = definitions[node["$ref"].removeprefix("#/$defs/")]
            return expand({**target, **{k: v for k, v in node.items() if k != "$ref"}})
        return {key: expand(value) for key, value in node.items() if key != "$defs"}

    return expand(schema)


class ClearFunctionTool(FunctionTool):
    """A Python tool whose format is written out in full for the model."""

    def _get_declaration(self):
        declaration = super()._get_declaration()
        if declaration and declaration.parameters_json_schema:
            declaration.parameters_json_schema = inline_refs(declaration.parameters_json_schema)
        return declaration
