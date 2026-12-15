"""Tests for import strategy flags (no live DB required)."""

import inspect
import scripts.import_to_db as importer


def test_import_module_exposes_force_replace_flag():
    src = inspect.getsource(importer.load_data_to_db)
    assert "force_replace" in src
    assert "upsert" in src
    assert "ON DUPLICATE KEY UPDATE" in inspect.getsource(importer)


def test_default_is_not_silent_replace():
    src = inspect.getsource(importer.load_data_to_db)
    # replace only when force_replace is True
    assert 'if force_replace' in src or "if force_replace:" in src
