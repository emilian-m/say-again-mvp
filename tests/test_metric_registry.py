import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from pydantic import ValidationError

from metric_registry import DIRECTORY, Metric, Registry, load_registry


class RegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_registry()

    def test_complete_export(self):
        result = json.loads(self.registry.model_dump_json())
        self.assertEqual(result["version"], "0.1.0")
        self.assertEqual(len(result["categories"]), 12)
        metrics = [m for c in result["categories"] for m in c["metrics"]]
        self.assertEqual(len(metrics), 96)
        self.assertEqual(sum(m["status"] == "planned" for m in metrics), 88)
        for category in result["categories"]:
            source = DIRECTORY / (category["category"].lower() + ".yaml")
            self.assertEqual(category, yaml.safe_load(source.read_text(encoding="utf-8")))

    def test_required_fields_and_enums(self):
        metric = self.registry.categories[0].metrics[0].model_dump()
        for field in metric:
            with self.subTest(field=field), self.assertRaises(ValidationError):
                Metric.model_validate({k: v for k, v in metric.items() if k != field})
        for field, value in (("unit", "seconds"), ("direction", "up"), ("status", "available")):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                Metric.model_validate({**metric, field: value})

    def test_invalid_registry(self):
        for error, change in [
            ("duplicate metric ID", {"id": "CONV-002"}),
            ("wrong prefix", {"id": "TASK-999"}),
            ("missing dependency", {"depends_on": ["TASK-999"]}),
            ("cycle", {"depends_on": ["CONV-002"]}),
        ]:
            data = self.registry.model_dump()
            metrics = data["categories"][0]["metrics"]
            metrics[0].update(change)
            metrics[1]["depends_on"] = ["CONV-001"]
            with self.subTest(error=error), self.assertRaisesRegex(ValidationError, error):
                Registry.model_validate(data)

    def test_file_loading(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp) / "metrics"
            shutil.copytree(DIRECTORY, directory)
            path = directory / "task.yaml"
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            data["metrics"].reverse()
            path.write_text(yaml.safe_dump(data), encoding="utf-8")
            self.assertEqual(load_registry(directory).model_dump_json(), self.registry.model_dump_json())
            path.write_text("!!python/tuple []", encoding="utf-8")
            with self.assertRaises(yaml.constructor.ConstructorError):
                load_registry(directory)
            path.unlink()
            with self.assertRaisesRegex(ValueError, "task.yaml"):
                load_registry(directory)
