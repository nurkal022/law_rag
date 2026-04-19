# Contracts v2 — signing + blockchain anchoring (MVP) — design spec

**Date:** 2026-04-19
**Scope:** Replace the current `/contracts` tabbed page with a dashboard + per-contract workspace. Add ЭЦП signing via NCALayer (desktop). Add blockchain anchoring layer (stubs initially, wired end-to-end with a local dev chain). Add public `/verify` page. MVP quality — warning banners everywhere.

## Goals

1. Restructure contract UX around the document lifecycle: dashboard → workspace per contract
2. Add signing flow: NCALayer desktop (fully working) + eGov Mobile QR (stub with "coming soon" modal)
3. Add server-side PKCS#7 verification against НУЦ РК root + OCSP check
4. Add blockchain anchoring (Solidity `ContractAnchor` contract, Python `BlockchainAnchor` service) against a local dev chain for MVP
5. Add public `/verify` page for third parties
6. Freeze document text when signing starts; allow cancel→draft to unblock

## Non-goals

- Production-grade security hardening (this is MVP — banners explicitly warn users)
- GOST 34.10 signature support (RSA-only for MVP; rare in 2023+ НУЦ РК ЭЦП)
- Multi-tenant wallet management or gas billing per user
- IPFS / decentralized document storage
- Mobile NCALayer / eGov Mobile full flow (button is a stub)

## Architecture overview

```
  Browser                     Flask backend                    Blockchain
  ┌────────┐   WS 127.0.0.1   ┌──────────────────────┐          ┌────────┐
  │Workspace│──────────────▶  │  signatures API       │          │Anvil   │
  │ UI      │  NCALayer       │  - verify PKCS#7      │  web3    │(local) │
  │         │ ◀────────────   │  - OCSP check         │ ───────▶│Anchor  │
  │         │   PKCS#7        │  - save signature     │          │contract│
  │         │                 │                       │          │        │
  │         │─── POST ──────▶│  anchor endpoint       │ ───────▶│ anchor │
  └────────┘                 │                       │          │        │
                              │  DB (Contract JSON)   │          │        │
                              └──────────────────────┘          └────────┘
```

Three new backend modules:
- `contracts/signature_verifier.py` — PKCS#7 parse + cert chain + OCSP
- `contracts/blockchain.py` — web3 client wrapping `ContractAnchor` Solidity contract
- `contracts/lifecycle.py` — state-machine transitions (draft → ready_to_sign → partially_signed → signed → on_chain → active/completed/cancelled)

One new static asset:
- `contracts/chain/ContractAnchor.sol` — the Solidity contract
- `contracts/chain/abi.json` — compiled ABI
- `scripts/deploy_anchor.py` — deploy to local Anvil or Polygon

## Pages

### `/contracts` — dashboard (replaces existing)

Sections top to bottom:
1. **MVP banner** — dismissible, amber, "⚠️ Бета-режим. Функции подписи и блокчейна в разработке. Для юридически значимых операций используйте проверенные каналы."
2. **Three CTA cards** — "Создать договор" / "Проанализировать" / "Проверить подпись"
3. **Status tiles** — clickable counters: Черновики / Ждут подписи / Подписаны / В блокчейне (click filters the list)
4. **My contracts list** — grid of cards (same cards as current "Мои договоры" tab), with filter chips (type, status) above

### `/contracts/new` — 3-step wizard

Breadcrumb: `Тип → Данные → Превью`. After step 3 submit, redirect to `/contracts/<id>`.

Step 1 reuses the current catalog. Step 2 reuses the current form. Step 3 is new: A4 preview + three buttons (Сохранить как черновик / Перегенерировать / Открыть в workspace).

### `/contracts/analyze` — separate page

Upload/paste UI moved out of the tabbed page. On success, creates `Contract` with `source=uploaded` and redirects to its workspace.

### `/contracts/<id>` — workspace (core new UI)

Top:
- **Lifecycle progress bar** — 4 checkpoints: Черновик · Готов к подписи · Подписан · В блокчейне. Current state highlighted in primary.
- **Header row** — title, type icon, MVP banner (compact).

Split body (desktop ≥ 1100px; stacks on mobile):

**Left pane (55%, sticky):** A4 card (Georgia serif, markdown-rendered). In edit mode, shows raw markdown.

**Right pane (45%):** lifecycle panels, each collapsible:

1. **Информация** — title (editable), type, language, effective/expires dates
2. **Текст договора** — status badge, buttons `Редактировать`, `Перегенерировать`, `Извлечь структуру` (calls `/structure`)
3. **Структура** (visible when populated) — parties, obligations, financial terms
4. **Подписание** (gated; appears only when status ≥ `ready_to_sign`):
   - MVP warning pill
   - Required signers list (auto-derived from `parties`): each row has name, IIN, status badge (ждём / подписан)
   - Two action buttons:
     - `Подписать через NCALayer` — fully working
     - `eGov Mobile QR — скоро` — opens modal "Функция в разработке"
   - After each signature: shows signer name, IIN (masked), timestamp, cert serial
   - `Отменить подписание` button (cancel→draft, requires no signatures yet)
5. **Блокчейн** (gated; appears when status ≥ `signed`):
   - `Зафиксировать в blockchain` button (if not yet anchored)
   - After anchoring: block number, tx hash, link to explorer, signer hash, doc hash
6. **Действия** — Скачать Word · Скачать PDF · Копировать hash · Архивировать · Удалить

### `/verify` — public (no login)

Drop PDF or paste SHA256. Returns:
- ✅ / ❌ existence on-chain
- Timestamp of first anchor
- Signature count
- Tx hash link
- Doc hash echo
- Banner: "Проверка выполнена через смарт-контракт `0x...` на сети `<name>`"

Optional: "Скачать справку" — generates PDF "certificate of integrity" with embedded metadata.

## Data model — changes to `Contract`

Add columns (all nullable):

```python
required_signers = db.Column(db.JSON)
# [{iin_bin: "850101300123", role: "seller", name: "Иванов И.И.", email: "...", status: "pending"|"signed"}]

signed_hash = db.Column(db.String(64))
# sha256 frozen at the moment of entering ready_to_sign

pkcs7_envelopes = db.Column(db.JSON)
# [{party_role, pkcs7_b64, signer_iin, signer_name, cert_serial, signed_at, ocsp_status}]

blockchain_tx = db.Column(db.JSON)
# {chain, tx_hash, block_number, contract_address, signers_hash_hex, anchored_at}
```

Expand `status` enum values:
- `draft` (existing)
- `ready_to_sign` (new — replaces `ready`; we migrate on read via a helper that treats `ready` as `ready_to_sign`)
- `partially_signed` (new)
- `signed` (existing, but now means all signatures collected)
- `on_chain` (new)
- `active`, `completed`, `cancelled` (existing)

### Invariants

- Once `status = ready_to_sign`, `text` is locked: `signed_hash` is set to current `hash_sha256`, and PATCH on `text` returns 409 unless status reverts to `draft` (via cancel).
- When all `required_signers` have `status = signed`, auto-advance to `status = signed`.
- `on_chain` is reached only via the explicit anchor endpoint (or auto-trigger on final signature if `AUTO_ANCHOR=true` env var).

## API

All require `@login_required` except `/api/verify` and `/verify`.

### Contract lifecycle
- `POST /api/contracts/<id>/lock-for-signing` — transitions `draft → ready_to_sign`, freezes `signed_hash`, derives `required_signers` from `parties` (ИИН required; returns 400 if any party missing IIN). Body: optional `{required_signers: [...]}` to override.
- `POST /api/contracts/<id>/cancel-signing` — transitions `ready_to_sign → draft` if no signatures; 409 if any signature exists.

### Signatures
- `POST /api/contracts/<id>/signatures`
  Body: `{party_role, pkcs7_b64}`
  Actions: verifies PKCS#7, checks chain to НУЦ РК root, OCSP check on cert, matches enclosed signed hash with `contract.signed_hash`, stores into `pkcs7_envelopes[]` + updates `required_signers[party_role].status = "signed"`.
  Transitions: `ready_to_sign → partially_signed` on first, `partially_signed → signed` on last.
  Returns: updated contract.

### Blockchain
- `POST /api/contracts/<id>/anchor` — requires `status = signed`. Calls `BlockchainAnchor.anchor(...)`. Saves `blockchain_tx`. Transitions to `on_chain`.

### Public verification
- `POST /api/verify` — body `{hash}` or `multipart file`. Computes hash if file. Calls `BlockchainAnchor.verify(hash)`. Returns anchor details + any public metadata (type, timestamp, signature count; NOT signer IINs).
- `GET /verify` — renders the verification page.

## Signature verification (server-side)

Module `contracts/signature_verifier.py`:

Pipeline:
1. Base64-decode PKCS#7 envelope
2. Parse via `cryptography.hazmat.primitives.serialization.pkcs7.load_pem_pkcs7_certificates` — extract signer cert, signed data
3. Verify signature algorithm is RSA (reject GOST with clear message)
4. Verify the enclosed message digest matches `contract.signed_hash`
5. Build cert chain from signer → intermediate → root, compare root against `static/certs/nuc_rk_root.cer`
6. OCSP check: POST to `http://ocsp.pki.gov.kz/` with cert + issuer; 5s timeout; on timeout, return `ocsp_status = "timeout_accepted"` with warning
7. Extract ИИН from cert: prefer `subjectAltName` → `otherName` (1.3.6.1.4.1.6801.1.2.1 = ИИН), fallback `SERIALNUMBER` in subject DN (`IIN850101300123`)
8. Return `SignatureInfo(valid, iin, name, cert_serial, signed_at, ocsp_status, issues)`

### Root cert

Check in `static/certs/nuc_rk_root.cer` at startup. If missing, log warning; signatures will fail. Provide a `scripts/fetch_nuc_root.sh` helper that downloads from `https://pki.gov.kz/docs/`.

## Blockchain layer

### Solidity (`contracts/chain/ContractAnchor.sol`)

```solidity
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract ContractAnchor {
    struct Anchor {
        bytes32 docHash;
        uint256 timestamp;
        bytes32 signersHash;
        uint8 signatureCount;
        bytes32 pkcs7Hash;
        address recorder;
    }

    mapping(bytes32 => Anchor) public anchors;
    event Anchored(bytes32 indexed docHash, address indexed by, uint256 when, uint8 signatures);

    function anchor(bytes32 docHash, bytes32 signersHash, uint8 signatureCount, bytes32 pkcs7Hash) external {
        require(anchors[docHash].timestamp == 0, "already anchored");
        anchors[docHash] = Anchor(docHash, block.timestamp, signersHash, signatureCount, pkcs7Hash, msg.sender);
        emit Anchored(docHash, msg.sender, block.timestamp, signatureCount);
    }

    function verify(bytes32 docHash) external view returns (bool exists, uint256 when, uint8 sigs) {
        Anchor memory a = anchors[docHash];
        return (a.timestamp != 0, a.timestamp, a.signatureCount);
    }
}
```

### Python client (`contracts/blockchain.py`)

```python
class BlockchainAnchor:
    def __init__(self, rpc_url: str, private_key: str, contract_address: str, abi: list, chain_name: str = 'anvil'):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        self.account = self.w3.eth.account.from_key(private_key)
        self.contract = self.w3.eth.contract(address=contract_address, abi=abi)
        self.chain_name = chain_name

    def anchor(self, doc_hash_hex: str, signer_iins: list[str], sig_count: int, pkcs7_envelope_bytes: bytes) -> dict:
        signers_hash = Web3.keccak(text='|'.join(sorted(signer_iins)))
        pkcs7_hash = Web3.keccak(pkcs7_envelope_bytes)
        # ... build, sign, send transaction, wait receipt
        return {'chain': self.chain_name, 'tx_hash': ..., 'block_number': ..., 'contract_address': ..., 'signers_hash_hex': ..., 'anchored_at': ...}

    def verify(self, doc_hash_hex: str) -> dict:
        exists, when, sigs = self.contract.functions.verify(bytes.fromhex(doc_hash_hex)).call()
        return {'exists': exists, 'timestamp': when, 'signature_count': sigs}
```

### Deploy for MVP

- `scripts/deploy_anchor.py` — deploys via web3, writes `CONTRACT_ANCHOR_ADDRESS` to `.env.local`
- Local dev: `anvil` on `127.0.0.1:8545`
- Later: Polygon Amoy testnet (`https://rpc-amoy.polygon.technology`)

Env vars:
- `BLOCKCHAIN_RPC_URL` (default `http://127.0.0.1:8545`)
- `BLOCKCHAIN_PRIVATE_KEY` (dev: `0xac09...` — anvil default account #0)
- `CONTRACT_ANCHOR_ADDRESS`
- `BLOCKCHAIN_CHAIN_NAME` (`anvil` / `polygon-amoy` / `polygon`)
- `BLOCKCHAIN_EXPLORER_URL` (for UI link; `""` disables link)
- `AUTO_ANCHOR` (bool; if true, auto-call anchor when status transitions to `signed`)

### Graceful degradation

If `BlockchainAnchor` fails to connect at startup, the app still runs; anchor endpoint returns 503 with "Блокчейн-сервис недоступен". UI shows disabled button with tooltip "Блокчейн временно недоступен".

## NCALayer client integration (`static/js/ncalayer.js`)

```javascript
class NCALayerClient {
  async sign(dataBase64) {
    return new Promise((resolve, reject) => {
      const ws = new WebSocket('wss://127.0.0.1:13579/');
      const timeout = setTimeout(() => { ws.close(); reject(new Error('NCALayer не отвечает. Установите и запустите NCALayer: https://pki.gov.kz/ncalayer')); }, 60000);
      ws.onopen = () => ws.send(JSON.stringify({
        module: 'kz.gov.pki.knca.commonUtils',
        method: 'createCAdESFromBase64',
        args: { storageName: 'PKCS12', keyType: 'SIGNATURE', data: dataBase64, attached: false },
      }));
      ws.onmessage = e => {
        clearTimeout(timeout);
        const r = JSON.parse(e.data);
        ws.close();
        if (r.code === 'OK' && r.responseObject) resolve(r.responseObject);
        else reject(new Error(r.message || 'Отмена или ошибка подписи'));
      };
      ws.onerror = () => { clearTimeout(timeout); reject(new Error('Не удалось подключиться к NCALayer')); };
    });
  }
}
```

Workspace signing panel calls:
```javascript
const hash = contract.signed_hash;
const pkcs7 = await new NCALayerClient().sign(btoa(hexToBytes(hash)));
await fetch(`/api/contracts/${id}/signatures`, { method: 'POST', body: JSON.stringify({ pkcs7_b64: pkcs7, party_role: 'seller' }) });
```

## Cancellation

`cancel-signing` endpoint:
- If `status = ready_to_sign` AND `len(pkcs7_envelopes or []) == 0` → transition to `draft`, clear `signed_hash`, `required_signers`
- Otherwise 409 with `"Нельзя отменить — уже есть подписи. Создайте новый договор."`

UI: "Отменить подписание" button in signing panel only visible when the above condition is met.

## Lifecycle module

`contracts/lifecycle.py` holds:
- Allowed transitions dict
- `transition(contract, new_status, storage)` helper that enforces invariants and commits

Used by signature endpoint and cancel/anchor endpoints — one source of truth for state changes.

## Tests

- `tests/test_lifecycle.py` — each valid transition + each forbidden transition
- `tests/test_signature_verifier.py` — with fixture PKCS#7 (use a test-only root and pre-baked envelope; or skip chain check in test mode via `VERIFY_SIG_OFFLINE=1`)
- `tests/test_blockchain.py` — uses anvil spun up in fixture; end-to-end anchor + verify
- `tests/test_contracts_v2_routes.py` — lock, sign (mocked verifier), anchor (mocked chain), verify public
- `tests/test_workspace_routes.py` — `/contracts/<id>` requires login, returns 404 for foreign

## UX warning banners

Everywhere signing/blockchain shown:
> ⚠️ MVP-режим. Подписание и блокчейн-фиксация в стадии тестирования процесса. Результаты не предназначены для реального юридического использования.

## Rollout order (informational; plan comes next)

1. Data model extension + lifecycle module + tests
2. Dashboard layout (replaces `/contracts`)
3. Workspace page skeleton (routing + split layout + panels, all wired to existing data)
4. Move analyze/new out to dedicated pages + 3-step wizard
5. Signature verifier + signatures endpoint + NCALayer JS client
6. Workspace signing panel UI + eGov Mobile QR stub
7. Blockchain module + deploy script + anchor endpoint
8. Workspace blockchain panel
9. `/verify` public page + endpoint
10. MVP banners + polish
11. Tests + smoke

## Dependencies

Add:
- `web3>=6.11`
- `eth-account>=0.10`
- Keep `cryptography>=41` (already present)

Dev-only:
- `foundry` or similar (for anvil + forge). Document install in README. Not a pip dependency.

## Open questions deferred

- Production chain choice (Polygon mainnet vs Amoy vs Base) — decide after MVP runs end-to-end
- Multi-wallet custody for gas payment — single platform wallet for MVP
- GOST 34.10 signature support — defer until a real user requests it
- eGov Mobile QR full flow — button is stub; decide integration approach when NCALayer usage is proven
