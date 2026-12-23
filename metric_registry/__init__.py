"""Offline metric definitions for the static dashboard."""

from graphlib import TopologicalSorter
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

VERSION = "0.1.0"
DIRECTORY = Path(__file__).parent / "metrics"
CATEGORIES = frozenset("CONV COST EFFORT PERF REC REL ROBUST SAFE SEC TASK UNDER VOICE".split())
Text = Annotated[str, StringConstraints(pattern=r"\S")]
MetricId = Annotated[str, StringConstraints(pattern=r"^[A-Z]+-[0-9]{3}$")]


class Definition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Metric(Definition):
    id: MetricId
    version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    name: Text
    customer_question: Text
    calculation: Text
    unit: Literal[
        "boolean", "count", "currency", "dB", "ms", "percent",
        "percentage_points", "score_1_5", "tokens", "words_per_minute",
    ]
    direction: Literal["higher", "lower", "contextual"]
    requires: list[Text]
    depends_on: list[MetricId]
    status: Literal["experimental", "planned"]


class Category(Definition):
    category: Text
    title: Text
    metrics: list[Metric] = Field(min_length=1)

    @model_validator(mode="after")
    def check_prefixes(self):
        for metric in self.metrics:
            if not metric.id.startswith(self.category + "-"):
                raise ValueError(f"{metric.id} has wrong prefix for {self.category}")
        return self


class Registry(Definition):
    version: str = VERSION
    categories: list[Category]

    @model_validator(mode="after")
    def check_dependencies(self):
        graph = {}
        for category in self.categories:
            for metric in category.metrics:
                if metric.id in graph:
                    raise ValueError(f"duplicate metric ID {metric.id}")
                graph[metric.id] = metric.depends_on
        for key, dependencies in graph.items():
            for dependency in dependencies:
                if dependency not in graph:
                    raise ValueError(f"{key} missing dependency {dependency}")
        TopologicalSorter(graph).prepare()
        return self


def load_registry(directory: Path = DIRECTORY) -> Registry:
    paths = sorted(directory.glob("*.yaml"))
    expected = {f"{code.lower()}.yaml" for code in CATEGORIES}
    difference = expected.symmetric_difference(path.name for path in paths)
    if difference:
        raise ValueError(f"missing or unexpected registry files: {sorted(difference)}")

    categories = []
    for path in paths:
        category = Category.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        if category.category != path.stem.upper():
            raise ValueError(f"{path.name} has wrong category {category.category}")
        category.metrics.sort(key=lambda metric: metric.id)
        categories.append(category)
    return Registry(categories=categories)
