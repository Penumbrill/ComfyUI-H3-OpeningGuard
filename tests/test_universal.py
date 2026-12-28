"""Run with python -m unittest discover -s tests in the plugin directory."""
import unittest
import importlib.util
from pathlib import Path

import torch

spec = importlib.util.spec_from_file_location("universal", Path(__file__).parents[1] / "universal.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ClipTests(unittest.TestCase):
    def setUp(self):
        self.run_guard = module.H3OpeningGuardUniversal().correct
        self.base = torch.full((8, 96, 144, 4), .35)
        self.base[..., 0] = .5
        self.base[..., 3] = 1

    def test_identity(self):
        x = self.base
        x[:, 20:70, 30:90, :3] = .95
        for opts in ({}, {"enabled": False}, {"strength": 0.}, {"opening_frames": 8}):
            self.assertIs(self.run_guard(x, **opts)[0], x)

    def test_transient(self):
        x = self.base.clone()
        for i in range(3):
            x[i, 24:72, 48:96, :3] += .08 - .02 * i
        before = x.clone()
        y, report = self.run_guard(x, opening_frames=3)
        self.assertEqual(report, "Adjusted 3/3 opening frames.")
        self.assertTrue(torch.equal(before, x))
        self.assertTrue(torch.equal(y[3:], x[3:]))
        self.assertTrue(torch.equal(y[..., 3], x[..., 3]))
        self.assertLess((y-self.base).abs().sum(), (x-self.base).abs().sum())
        self.assertTrue(torch.allclose(y[..., 0]-y[..., 1], x[..., 0]-x[..., 1]))
        self.assertLessEqual(float((x-y).max()), .04001)

    def test_english_reports(self):
        bad = self.base.clone()
        bad[0] = float("nan")
        for clip, opts, status in ((self.base, {}, "Unchanged"), (bad, {}, "Skipped"),
                                   (self.base[:3], {}, "Skipped"), (self.base, {"enabled": False}, "Off")):
            images, report = self.run_guard(clip, **opts)
            self.assertIs(images, clip)
            self.assertTrue(report.startswith(status) and report.isascii())

    def test_exposure_and_cut(self):
        self.base[0] += .055
        self.assertIs(self.run_guard(self.base)[0], self.base)
        self.base[0, :, :, :3] = 1
        self.assertIs(self.run_guard(self.base)[0], self.base)

    def test_inconsistent_and_late_changes(self):
        x = self.base
        x[1, 24:72, 48:96, :3] += .06
        self.assertIs(self.run_guard(x, opening_frames=3)[0], x)
        x[0, 24:72, 48:96, :3] += .08
        self.assertIs(self.run_guard(x)[0], x)

    def test_short_and_half_precision(self):
        x = self.base[:3].half()
        self.assertIs(self.run_guard(x)[0], x)
        x = self.base[..., :3].half()
        x[0, 24:72, 48:96] += .075
        y, _ = self.run_guard(x)
        self.assertEqual(y.dtype, x.dtype)
        self.assertTrue(torch.equal(y[1:], x[1:]))
        self.assertGreater(float((x-y).sum()), 0)

    def test_moving_object(self):
        x = self.base.clone()
        x[0, 24:72, 24:72, :3] += .08
        x[1:, 24:72, 60:108, :3] += .08
        self.assertIs(self.run_guard(x)[0], x)

    def test_camera_pan_and_flash(self):
        rng = torch.Generator().manual_seed(114)
        image = torch.rand((192, 320, 3), generator=rng) * .55 + .15
        frames = torch.stack([image.roll((-2*i, 6*i), dims=(0, 1)) for i in range(4)])
        self.assertIs(self.run_guard(frames)[0], frames)
        flash = frames.clone()
        flash[0, 60:132, 96:192] += .07
        result, _ = self.run_guard(flash)
        self.assertLess((result-frames).abs().sum(), (flash-frames).abs().sum())
        self.assertTrue(torch.equal(result[1:], frames[1:]))
