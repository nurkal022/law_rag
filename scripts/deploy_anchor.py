"""Deploy ContractAnchor.sol to the configured RPC.
Requires py-solc-x (pip install py-solc-x) on first run to compile.
Subsequent runs reuse contracts/chain/bytecode.hex if present.
"""
import os
import sys
import json
from pathlib import Path
from web3 import Web3

ROOT = Path(__file__).resolve().parent.parent
ABI_PATH = ROOT / 'contracts' / 'chain' / 'abi.json'
SOL_PATH = ROOT / 'contracts' / 'chain' / 'ContractAnchor.sol'
BYTECODE_PATH = ROOT / 'contracts' / 'chain' / 'bytecode.hex'


def _compile():
    try:
        from solcx import compile_standard, install_solc
    except ImportError:
        print('py-solc-x not installed. Install via `pip install py-solc-x` and rerun.')
        sys.exit(1)
    install_solc('0.8.20')
    source = SOL_PATH.read_text()
    compiled = compile_standard({
        'language': 'Solidity',
        'sources': {'ContractAnchor.sol': {'content': source}},
        'settings': {'outputSelection': {'*': {'*': ['abi', 'evm.bytecode']}}},
    }, solc_version='0.8.20')
    meta = compiled['contracts']['ContractAnchor.sol']['ContractAnchor']
    bytecode = meta['evm']['bytecode']['object']
    BYTECODE_PATH.write_text(bytecode)
    return bytecode


def main():
    rpc = os.getenv('BLOCKCHAIN_RPC_URL', 'http://127.0.0.1:8545')
    pk = os.getenv('BLOCKCHAIN_PRIVATE_KEY')
    if not pk:
        print('BLOCKCHAIN_PRIVATE_KEY required')
        sys.exit(1)
    w3 = Web3(Web3.HTTPProvider(rpc))
    if not w3.is_connected():
        print(f'Cannot connect to {rpc}. Is anvil running?')
        sys.exit(1)
    account = w3.eth.account.from_key(pk)
    abi = json.loads(ABI_PATH.read_text())
    if BYTECODE_PATH.exists():
        bytecode = BYTECODE_PATH.read_text().strip()
    else:
        print('Compiling ContractAnchor.sol...')
        bytecode = _compile()
    contract = w3.eth.contract(abi=abi, bytecode=bytecode)
    tx = contract.constructor().build_transaction({
        'from': account.address,
        'nonce': w3.eth.get_transaction_count(account.address),
        'chainId': w3.eth.chain_id,
    })
    signed = account.sign_transaction(tx)
    raw = signed.raw_transaction if hasattr(signed, 'raw_transaction') else signed.rawTransaction
    tx_hash = w3.eth.send_raw_transaction(raw)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    print(f'Deployed to: {receipt.contractAddress}')
    print(f'')
    print(f'Add to .env:')
    print(f'CONTRACT_ANCHOR_ADDRESS={receipt.contractAddress}')


if __name__ == '__main__':
    main()
