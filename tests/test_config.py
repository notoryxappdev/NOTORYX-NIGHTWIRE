import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import nightwire


class ConfigurationTests(unittest.TestCase):
    def test_rejects_invalid_shape_and_misspelled_fields(self):
        config = Path(__file__).resolve().parents[1] / "routes.example.json"
        example = json.loads(config.read_text(encoding="utf-8"))
        route = example["routes"][0]
        missing_channel = {key: value for key, value in route.items() if key != "channel"}
        cases = [
            ([], "only a routes field"),
            ({"routes": []}, "at least one route"),
            ({"routes": [None]}, "Route 1 must be an object"),
            ({"routes": [missing_channel]}, "Route 1 is missing: channel"),
            ({"routes": [route | {"topics": 42}]}, "unrecognized field"),
            ({"routes": [route | {"serial": " "}]}, "specify a USB serial device"),
            ({"routes": [route, route | {"serial": "/dev/other"}]}, "separate radio"),
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "routes.json"
            for value, expected in cases:
                with self.subTest(expected=expected):
                    path.write_text(json.dumps(value), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, expected):
                        nightwire.load_routes(path)
