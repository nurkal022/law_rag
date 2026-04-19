"""State machine for contract lifecycle: draft -> ready_to_sign -> partially_signed -> signed -> on_chain."""
from typing import Optional
from sqlalchemy.orm.attributes import flag_modified

STATUS_DRAFT = 'draft'
STATUS_READY = 'ready_to_sign'
STATUS_PARTIAL = 'partially_signed'
STATUS_SIGNED = 'signed'
STATUS_ON_CHAIN = 'on_chain'
STATUS_ACTIVE = 'active'
STATUS_COMPLETED = 'completed'
STATUS_CANCELLED = 'cancelled'

ALLOWED_TRANSITIONS = {
    STATUS_DRAFT: {STATUS_READY, STATUS_CANCELLED},
    STATUS_READY: {STATUS_DRAFT, STATUS_PARTIAL, STATUS_SIGNED, STATUS_CANCELLED},
    STATUS_PARTIAL: {STATUS_SIGNED, STATUS_CANCELLED},
    STATUS_SIGNED: {STATUS_ON_CHAIN, STATUS_ACTIVE, STATUS_CANCELLED},
    STATUS_ON_CHAIN: {STATUS_ACTIVE, STATUS_COMPLETED, STATUS_CANCELLED},
    STATUS_ACTIVE: {STATUS_COMPLETED, STATUS_CANCELLED},
    STATUS_COMPLETED: set(),
    STATUS_CANCELLED: set(),
}


class InvalidTransition(Exception):
    pass


class LockedForSigning(Exception):
    pass


class ContractLifecycle:
    def _assert(self, contract, new_status):
        current = contract.status or STATUS_DRAFT
        if current == 'ready':  # legacy alias
            current = STATUS_READY
        if new_status not in ALLOWED_TRANSITIONS.get(current, set()):
            raise InvalidTransition(f'Cannot go from {current} to {new_status}')

    def lock_for_signing(self, contract, required_signers: list):
        if not required_signers:
            raise InvalidTransition('required_signers cannot be empty')
        self._assert(contract, STATUS_READY)
        contract.signed_hash = contract.hash_sha256
        norm = []
        for s in required_signers:
            norm.append({**s, 'status': s.get('status', 'pending')})
        contract.required_signers = norm
        contract.pkcs7_envelopes = []
        contract.status = STATUS_READY

    def cancel_signing(self, contract):
        if contract.pkcs7_envelopes:
            raise InvalidTransition('Cannot cancel — signatures already recorded')
        self._assert(contract, STATUS_DRAFT)
        contract.status = STATUS_DRAFT
        contract.signed_hash = None
        contract.required_signers = None
        contract.pkcs7_envelopes = None

    def update_text(self, contract, new_text: str):
        if contract.status and contract.status not in (STATUS_DRAFT,):
            raise LockedForSigning('Text is locked — contract is in signing flow')
        contract.text = new_text
        contract.update_hash()

    def record_signature(self, contract, party_role: str, envelope: dict):
        if contract.status not in (STATUS_READY, STATUS_PARTIAL):
            raise InvalidTransition(f'Cannot record signature from status {contract.status}')
        envs = list(contract.pkcs7_envelopes or [])
        envs.append(envelope)
        contract.pkcs7_envelopes = envs
        signers = list(contract.required_signers or [])
        for s in signers:
            if s.get('role') == party_role:
                s['status'] = 'signed'
                s['signed_at'] = envelope.get('signed_at')
        contract.required_signers = signers
        flag_modified(contract, 'required_signers')
        flag_modified(contract, 'pkcs7_envelopes')
        all_signed = all(s.get('status') == 'signed' for s in signers)
        if all_signed:
            self._assert(contract, STATUS_SIGNED)
            contract.status = STATUS_SIGNED
        else:
            if contract.status == STATUS_READY:
                self._assert(contract, STATUS_PARTIAL)
                contract.status = STATUS_PARTIAL

    def record_anchor(self, contract, tx: dict):
        self._assert(contract, STATUS_ON_CHAIN)
        contract.blockchain_tx = tx
        contract.status = STATUS_ON_CHAIN
