from tribunal.config import load_config


def test_config_parses():
    cfg = load_config()
    assert cfg["llm"]["provider"]
    assert cfg["llm"]["model"]
    assert cfg["retries"]["max_validation_retries"] == 2
