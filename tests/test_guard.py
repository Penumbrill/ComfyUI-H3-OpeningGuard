"""CPU-only regression tests. Run with python -m unittest discover -s tests."""
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

import torch


class GuardTests(unittest.TestCase):
    def setUp(self):
        director, core = ModuleType("director_stub"), ModuleType("core_stub")
        core.match_export_opening_grade = lambda body, prev: body + 1
        core.is_continuity_active = lambda plan, segment: True

        def execute(plan, frames):
            if frames is None:
                raise ValueError("no frames")
            return core.match_export_opening_grade(frames, None), [], [], "report", [24, 24]

        execute.__module__ = core.__name__
        director.execute_director_plan_core = execute
        cls = type("Director", (), {"__module__": director.__name__})
        self.director, self.core = director, core
        handlers = []
        server = SimpleNamespace(instance=SimpleNamespace(add_on_prompt_handler=handlers.append))
        modules = patch.dict(sys.modules, {
            director.__name__: director, core.__name__: core,
            "nodes": SimpleNamespace(NODE_CLASS_MAPPINGS={"MiniMaxH3Director": cls}),
            "server": SimpleNamespace(PromptServer=server),
        })
        modules.start()
        self.addCleanup(modules.stop)
        spec = importlib.util.spec_from_file_location("guard", Path(__file__).parents[1] / "__init__.py")
        self.guard = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = self.guard
        spec.loader.exec_module(self.guard)
        self.submit = handlers[0]
        self.switch = {"images": ["1", 0]}
        self.graph = {
            "1": {"class_type": "MiniMaxH3Director", "inputs": {"timeline_data": "{}"}},
            "2": {"class_type": "H3OpeningGuard", "inputs": self.switch},
            "3": {"class_type": "MiniMaxH3Director", "inputs": {"timeline_data": "{}"}},
        }
        self.frames = torch.zeros(48, 8, 8, 3)

    def plan(self, key="1"):
        self.submit({"prompt": self.graph})
        raw = json.loads(self.graph[key]["inputs"]["timeline_data"])
        return SimpleNamespace(raw=raw, export_mode="all", segments=[1, 2])

    def execute(self):
        plan = self.plan()
        return self.director.execute_director_plan_core(plan, self.frames)

    def test_scope_and_bypass(self):
        self.frames[24:, :4] = 1
        result = self.execute()
        self.assertIs(result[0], self.frames)
        self.assertIn("第 2 段第 1 帧", result[3])
        self.assertEqual(self.plan("3").raw, {})
        self.switch["enabled"] = False
        self.assertEqual(self.plan().raw, {})
        self.assertTrue(torch.equal(self.director.execute_director_plan_core(
            self.plan(), self.frames)[0], self.frames + 1))
        self.switch["enabled"] = True
        self.assertTrue(self.plan().raw)
        del self.graph["2"]
        self.assertEqual(self.plan().raw, {})

    def test_reset_after_error(self):
        plan = self.plan()
        with self.assertRaises(ValueError):
            self.director.execute_director_plan_core(plan, None)
        self.assertEqual(self.core.match_export_opening_grade(3, 0), 4)

    def test_no_false_alarm_on_global_gain(self):
        self.frames[24:] += 0.2
        report = self.execute()[3]
        self.assertIn("未检测到", report)
        self.switch["check_seams"] = False
        self.assertNotIn("接缝检查", self.execute()[3])

    def test_other_output_is_not_accepted(self):
        self.switch["images"] = ["1", 4]
        self.assertEqual(self.plan().raw, {})
        self.assertIs(self.guard.H3OpeningGuard().forward(self.frames)[0], self.frames)


if __name__ == "__main__":
    unittest.main()
