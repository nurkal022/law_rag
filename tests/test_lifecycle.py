import pytest
from database.models import db, User, Contract
from contracts.lifecycle import (
    ContractLifecycle, InvalidTransition, LockedForSigning,
    ALLOWED_TRANSITIONS, STATUS_DRAFT, STATUS_READY, STATUS_PARTIAL,
    STATUS_SIGNED, STATUS_ON_CHAIN, STATUS_ACTIVE, STATUS_CANCELLED,
)


def _user(email='lc@u.kz'):
    u = User(email=email, name='U'); u.set_password('pw12345')
    db.session.add(u); db.session.commit(); return u


def _contract(user, text='Text', status=STATUS_DRAFT):
    c = Contract(user_id=user.id, contract_type='sale', text=text,
                 status=status, source='generated')
    c.update_hash()
    db.session.add(c); db.session.commit()
    return c


def test_allowed_transitions_map_covers_all_states():
    for src in (STATUS_DRAFT, STATUS_READY, STATUS_PARTIAL, STATUS_SIGNED, STATUS_ON_CHAIN):
        assert src in ALLOWED_TRANSITIONS


def test_lock_for_signing_from_draft(app):
    u = _user()
    c = _contract(u, text='Doc')
    lc = ContractLifecycle()
    lc.lock_for_signing(c, required_signers=[{'iin_bin': '850101300123', 'role': 'seller', 'status': 'pending'}])
    db.session.commit()
    assert c.status == STATUS_READY
    assert c.signed_hash == c.hash_sha256
    assert c.required_signers[0]['iin_bin'] == '850101300123'


def test_lock_rejects_without_signers(app):
    u = _user()
    c = _contract(u)
    lc = ContractLifecycle()
    with pytest.raises(InvalidTransition):
        lc.lock_for_signing(c, required_signers=[])


def test_lock_rejects_from_non_draft(app):
    u = _user()
    c = _contract(u, status=STATUS_READY)
    c.signed_hash = c.hash_sha256; db.session.commit()
    lc = ContractLifecycle()
    with pytest.raises(InvalidTransition):
        lc.lock_for_signing(c, required_signers=[{'iin_bin': 'x', 'role': 'seller', 'status': 'pending'}])


def test_cancel_signing_when_no_signatures(app):
    u = _user()
    c = _contract(u)
    lc = ContractLifecycle()
    lc.lock_for_signing(c, required_signers=[{'iin_bin': 'x', 'role': 'seller', 'status': 'pending'}])
    db.session.commit()
    lc.cancel_signing(c)
    db.session.commit()
    assert c.status == STATUS_DRAFT
    assert c.signed_hash is None
    assert c.required_signers is None


def test_cancel_signing_rejected_when_signatures_exist(app):
    u = _user(); c = _contract(u)
    lc = ContractLifecycle()
    lc.lock_for_signing(c, required_signers=[{'iin_bin': 'x', 'role': 'seller', 'status': 'pending'}])
    c.pkcs7_envelopes = [{'party_role': 'seller'}]; db.session.commit()
    with pytest.raises(InvalidTransition):
        lc.cancel_signing(c)


def test_text_locked_after_ready(app):
    u = _user(); c = _contract(u)
    lc = ContractLifecycle()
    lc.lock_for_signing(c, required_signers=[{'iin_bin': 'x', 'role': 'seller', 'status': 'pending'}])
    db.session.commit()
    with pytest.raises(LockedForSigning):
        lc.update_text(c, 'DIFFERENT')


def test_record_signature_transitions(app):
    u = _user(); c = _contract(u)
    lc = ContractLifecycle()
    lc.lock_for_signing(c, required_signers=[
        {'iin_bin': 'a', 'role': 'seller', 'status': 'pending'},
        {'iin_bin': 'b', 'role': 'buyer', 'status': 'pending'},
    ])
    db.session.commit()
    lc.record_signature(c, party_role='seller', envelope={'party_role': 'seller', 'signer_iin': 'a', 'pkcs7_b64': '...', 'signed_at': 'now'})
    db.session.commit()
    assert c.status == STATUS_PARTIAL
    lc.record_signature(c, party_role='buyer', envelope={'party_role': 'buyer', 'signer_iin': 'b', 'pkcs7_b64': '...', 'signed_at': 'now'})
    db.session.commit()
    assert c.status == STATUS_SIGNED


def test_anchor_only_from_signed(app):
    u = _user(); c = _contract(u, status=STATUS_DRAFT)
    lc = ContractLifecycle()
    with pytest.raises(InvalidTransition):
        lc.record_anchor(c, tx={'tx_hash': '0x1'})
    c.status = STATUS_SIGNED; db.session.commit()
    lc.record_anchor(c, tx={'tx_hash': '0x1', 'chain': 'anvil', 'block_number': 1})
    db.session.commit()
    assert c.status == STATUS_ON_CHAIN
    assert c.blockchain_tx['tx_hash'] == '0x1'
