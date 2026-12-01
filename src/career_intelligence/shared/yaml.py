"""Bounded safe YAML loading with redacted validation diagnostics."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError
from yaml.events import AliasEvent
from yaml.nodes import MappingNode

from career_intelligence.shared.validation import ConfigurationError

MAX_CONFIG_BYTES = 1_048_576


class _SafeConfigLoader(yaml.SafeLoader):
    """Disallow aliases/duplicate keys; leave ISO date precision as text."""

    yaml_implicit_resolvers = {
        key: [(tag, regex) for tag, regex in resolvers if tag != "tag:yaml.org,2002:timestamp"]
        for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }

    def compose_node(self, parent: object, index: object) -> object:
        if self.check_event(AliasEvent):
            raise yaml.YAMLError("YAML aliases are not supported")
        return super().compose_node(parent, index)

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict:
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise yaml.YAMLError("mapping keys must be unique strings")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def load_model[T: BaseModel](path: Path, model: type[T]) -> T:
    try:
        with path.open("rb") as stream:
            payload = stream.read(MAX_CONFIG_BYTES + 1)
    except OSError:
        raise ConfigurationError(
            f"Cannot read {path}; check that the file exists and is readable"
        ) from None
    return model_from_bytes(payload, model, label=str(path))


def model_from_bytes[T: BaseModel](payload: bytes, model: type[T], *, label="configuration") -> T:
    """Validate one immutable bounded read, using the same loader as file configuration."""
    if len(payload) > MAX_CONFIG_BYTES:
        raise ConfigurationError(f"Configuration file exceeds the 1 MiB limit: {label}")
    try:
        data = yaml.load(payload.decode("utf-8-sig"), Loader=_SafeConfigLoader)
    except (yaml.YAMLError, UnicodeError, RecursionError):
        raise ConfigurationError(
            f"Invalid YAML in {label}; use UTF-8, unique string keys, no aliases or custom tags"
        ) from None
    try:
        return model.model_validate(data)
    except (ValidationError, RecursionError) as exc:
        if isinstance(exc, ValidationError):
            details = "; ".join(
                f"{'.'.join(map(str, error['loc'])) or 'root'}: {error['msg']}"
                for error in exc.errors(
                    include_input=False, include_context=False, include_url=False
                )
            )
        else:
            details = "configuration nesting exceeds supported limits"
        raise ConfigurationError(f"Invalid configuration in {label}: {details}") from None
