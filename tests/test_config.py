import os

from app import config


def test_env_file_fills_missing_variables_only(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# comment\nAB_TEST_NEW='from file'\nAB_TEST_SET=from file\nnot a pair\n\n", encoding="utf-8")
    monkeypatch.delenv("AB_TEST_NEW", raising=False)
    monkeypatch.setenv("AB_TEST_SET", "from shell")
    config.load_env_file(env)
    assert os.environ["AB_TEST_NEW"] == "from file"
    assert os.environ["AB_TEST_SET"] == "from shell"
    monkeypatch.delenv("AB_TEST_NEW")


def test_missing_env_file_is_fine(tmp_path):
    config.load_env_file(tmp_path / "nope.env")


def test_defaults_are_sane():
    assert config.MAX_UPLOAD_BYTES == 5 * 1024 * 1024
    assert config.GEMINI_MODEL
