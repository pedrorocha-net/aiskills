"""Tests for prd_reviewer personal AI configuration resolution (R-1)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aet.backends.factory import (
    AI_CONFIG_KEYS,
    LEGAL_CONFIG_KEYS,
    ConfigContradictionError,
    resolve_ai_config,
    resolve_config_with_source,
)
from aet.project_id import derive_config_slug


class TestPrdReviewerConfig(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.project = Path(self.tmp.name) / "project"
        self.project.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def _patch_home(self):
        return patch.dict(os.environ, {"HOME": str(self.home)}, clear=False)

    def test_keys_include_prd_reviewer(self):
        self.assertIn("prd_reviewer", AI_CONFIG_KEYS)
        self.assertIn("prd_reviewer", LEGAL_CONFIG_KEYS)

    def test_project_scope_rejects_prd_reviewer(self):
        in_tree = self.project / ".agents" / "aet-config.json"
        in_tree.parent.mkdir(parents=True, exist_ok=True)
        in_tree.write_text(json.dumps({"prd_reviewer": "claude"}), encoding="utf-8")

        with self.assertRaises(ConfigContradictionError):
            resolve_config_with_source(str(in_tree), repo_root=self.project)

    def test_resolve_default_when_unset(self):
        with self._patch_home():
            cfg = resolve_ai_config(repo_root=self.project)
            self.assertIsNone(cfg.get("prd_reviewer"))
            self.assertFalse(cfg.get("prd_reviewer_disabled"))
            self.assertIsNone(cfg.get("prd_reviewer_source"))

    def test_resolve_global_prd_reviewer(self):
        global_cfg = self.home / ".aet" / "config.json"
        global_cfg.parent.mkdir(parents=True, exist_ok=True)
        global_cfg.write_text(json.dumps({"prd_reviewer": "claude"}), encoding="utf-8")

        with self._patch_home():
            cfg = resolve_ai_config(repo_root=self.project)
            self.assertEqual(cfg.get("prd_reviewer"), "claude")
            self.assertFalse(cfg.get("prd_reviewer_disabled"))
            self.assertEqual(cfg.get("prd_reviewer_source"), "config (global)")

    def test_resolve_user_disabled_override(self):
        global_cfg = self.home / ".aet" / "config.json"
        global_cfg.parent.mkdir(parents=True, exist_ok=True)
        global_cfg.write_text(json.dumps({"prd_reviewer": "claude"}), encoding="utf-8")

        slug = derive_config_slug(self.project)
        user_cfg = self.home / ".aet" / slug / "config.json"
        user_cfg.parent.mkdir(parents=True, exist_ok=True)
        user_cfg.write_text(json.dumps({"prd_reviewer": "none"}), encoding="utf-8")

        with self._patch_home():
            cfg = resolve_ai_config(repo_root=self.project)
            self.assertIsNone(cfg.get("prd_reviewer"))
            self.assertTrue(cfg.get("prd_reviewer_disabled"))
            self.assertEqual(cfg.get("prd_reviewer_source"), "config (user)")

    def test_resolve_env_override(self):
        env_cfg = Path(self.tmp.name) / "env_config.json"
        env_cfg.write_text(json.dumps({"prd_reviewer": "claude"}), encoding="utf-8")

        with patch.dict(os.environ, {"HOME": str(self.home), "AET_WORK_CONFIG": str(env_cfg)}):
            cfg = resolve_ai_config(repo_root=self.project)
            self.assertEqual(cfg.get("prd_reviewer"), "claude")
            self.assertFalse(cfg.get("prd_reviewer_disabled"))
            self.assertEqual(cfg.get("prd_reviewer_source"), "config (env)")

    def test_invalid_reviewer_rejected(self):
        global_cfg = self.home / ".aet" / "config.json"
        global_cfg.parent.mkdir(parents=True, exist_ok=True)
        global_cfg.write_text(json.dumps({"prd_reviewer": "agy"}), encoding="utf-8")

        with self._patch_home():
            with self.assertRaises(ValueError) as ctx:
                resolve_ai_config(repo_root=self.project)
            self.assertIn("prd_reviewer", str(ctx.exception))
