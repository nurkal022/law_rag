"""web3 client for the ContractAnchor smart contract.

BlockchainAnchor.from_env() returns None if environment is not configured —
allowing graceful degradation of anchor/verify endpoints when blockchain
is disabled.
"""
import os
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, List


class BlockchainAnchor:
    def __init__(self, rpc_url: str, private_key: str, contract_address: str,
                 abi: list, chain_name: str = 'anvil'):
        from web3 import Web3  # lazy import
        self.Web3 = Web3
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        self.account = self.w3.eth.account.from_key(private_key)
        self.contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(contract_address), abi=abi,
        )
        self.chain_name = chain_name

    @classmethod
    def from_env(cls) -> Optional['BlockchainAnchor']:
        rpc = os.getenv('BLOCKCHAIN_RPC_URL')
        pk = os.getenv('BLOCKCHAIN_PRIVATE_KEY')
        addr = os.getenv('CONTRACT_ANCHOR_ADDRESS')
        chain = os.getenv('BLOCKCHAIN_CHAIN_NAME', 'anvil')
        if not (rpc and pk and addr):
            return None
        abi_path = Path(__file__).parent / 'chain' / 'abi.json'
        if not abi_path.exists():
            return None
        try:
            abi = json.loads(abi_path.read_text())
            return cls(rpc, pk, addr, abi, chain)
        except Exception as e:
            print(f'BlockchainAnchor init failed: {e}')
            return None

    def anchor(self, doc_hash_hex: str, signer_iins: List[str],
               sig_count: int, pkcs7_envelope_bytes: bytes) -> dict:
        W3 = self.Web3
        signers_hash = W3.keccak(text='|'.join(sorted(signer_iins)))
        pkcs7_hash = W3.keccak(pkcs7_envelope_bytes) if pkcs7_envelope_bytes else (b'\x00' * 32)
        tx = self.contract.functions.anchor(
            bytes.fromhex(doc_hash_hex),
            signers_hash,
            sig_count,
            pkcs7_hash,
        ).build_transaction({
            'from': self.account.address,
            'nonce': self.w3.eth.get_transaction_count(self.account.address),
            'chainId': self.w3.eth.chain_id,
        })
        signed = self.account.sign_transaction(tx)
        raw = signed.raw_transaction if hasattr(signed, 'raw_transaction') else signed.rawTransaction
        tx_hash = self.w3.eth.send_raw_transaction(raw)
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
        return {
            'chain': self.chain_name,
            'tx_hash': receipt.transactionHash.hex(),
            'block_number': receipt.blockNumber,
            'contract_address': self.contract.address,
            'signers_hash_hex': signers_hash.hex(),
            'pkcs7_hash_hex': pkcs7_hash.hex() if pkcs7_envelope_bytes else None,
            'signature_count': sig_count,
            'anchored_at': datetime.utcnow().isoformat(),
        }

    def verify(self, doc_hash_hex: str) -> dict:
        exists, when, sigs = self.contract.functions.verify(bytes.fromhex(doc_hash_hex)).call()
        return {'exists': bool(exists), 'timestamp': int(when), 'signature_count': int(sigs)}
