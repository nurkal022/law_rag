import os, pytest


def test_from_env_returns_none_when_unconfigured(monkeypatch):
    monkeypatch.delenv('BLOCKCHAIN_RPC_URL', raising=False)
    monkeypatch.delenv('BLOCKCHAIN_PRIVATE_KEY', raising=False)
    monkeypatch.delenv('CONTRACT_ANCHOR_ADDRESS', raising=False)
    from contracts.blockchain import BlockchainAnchor
    assert BlockchainAnchor.from_env() is None


def test_abi_file_is_valid_json():
    import json
    from pathlib import Path
    abi_path = Path(__file__).resolve().parent.parent / 'contracts' / 'chain' / 'abi.json'
    assert abi_path.exists(), 'abi.json must be committed'
    data = json.loads(abi_path.read_text())
    names = {item.get('name') for item in data if item.get('type') == 'function'}
    assert 'anchor' in names
    assert 'verify' in names
