from __future__ import annotations

from collections import OrderedDict

from .models import HarnessConfig


SUPPORTED_FEATURES = {"rules", "hooks", "skills"}


def generate_matrix(features: list[str]) -> "OrderedDict[str, HarnessConfig]":
    clean_features = [feature.strip() for feature in features if feature.strip()]
    unknown = sorted(set(clean_features) - SUPPORTED_FEATURES)
    if unknown:
        raise ValueError(f"unsupported feature(s): {', '.join(unknown)}")

    configs: "OrderedDict[str, HarnessConfig]" = OrderedDict()
    configs["baseline"] = _config("baseline", set())

    for feature in clean_features:
        configs[f"{feature}_only"] = _config(f"{feature}_only", {feature})

    configs["full"] = _config("full", set(clean_features))

    for feature in clean_features:
        enabled = set(clean_features)
        enabled.remove(feature)
        configs[f"full_minus_{feature}"] = _config(f"full_minus_{feature}", enabled)

    return configs


def _config(config_id: str, enabled: set[str]) -> HarnessConfig:
    return HarnessConfig(
        id=config_id,
        rules="rules" in enabled,
        hooks="hooks" in enabled,
        skills="skills" in enabled,
    )
