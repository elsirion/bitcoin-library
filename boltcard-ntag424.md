# Boltcard & NTAG424: LNURLw via NFC Tap

A Boltcard is a physical NFC card (using an NXP NTAG424 DNA chip) that triggers an [LNURL-withdraw](./lnurl-withdraw.md) flow when tapped against a phone. The card cryptographically proves its identity on every tap, and the server verifies it before allowing a withdrawal.

> See also: [LNURL-withdraw](./lnurl-withdraw.md) (the underlying withdrawal protocol) and [LNURL-pay](./lnurl-pay.md) (the reverse — receiving payments).

---

## Table of Contents

1. [Overview](#overview)
2. [NTAG424 DNA Basics](#ntag424-dna-basics)
3. [Card Programming](#card-programming)
4. [Tap Flow & URL Generation](#tap-flow--url-generation)
5. [SUN Authentication: Decryption & CMAC Verification](#sun-authentication-decryption--cmac-verification)
6. [Replay Protection](#replay-protection)
7. [Full Tap-to-Withdraw Sequence](#full-tap-to-withdraw-sequence)
8. [Building a Boltcard Server](#building-a-boltcard-server)

---

## Overview

```
  NFC Tap         Phone/Wallet          Boltcard Server         LN Node
    |                  |                       |                    |
    |-- URL with p,c ->|                       |                    |
    |                  |--- GET /lnurlw?p&c -->|                    |
    |                  |<-- withdrawRequest ---|                    |
    |                  |                       |                    |
    |                  |--- GET callback?pr -->|                    |
    |                  |                       |--- pay invoice --->|
    |                  |<-- {"status":"OK"} ---|                    |
```

The card generates a unique, cryptographically signed URL on every tap. The server decrypts it, verifies the signature, checks for replay, and if valid, executes a standard [LNURL-withdraw](./lnurl-withdraw.md) flow.

---

## NTAG424 DNA Basics

The NXP NTAG424 DNA is an NFC chip that supports **Secure Dynamic Messaging (SDM)** — also called **SUN (Secure Unique NFC)**. Key properties:

- **UID:** 7-byte unique identifier, factory-set and immutable
- **Read counter:** 3-byte monotonically increasing counter, incremented on every NFC read
- **AES-128 keys:** Up to 5 application keys (key slots 0–4) programmable by the card issuer
- **SUN message:** On each tap, the chip encrypts its UID + counter and computes a CMAC, embedding both into the URL it presents

The chip does the crypto itself — the phone just reads the resulting URL. No app is needed on the phone; any NFC reader (or wallet app) can open the URL.

---

## Card Programming

Programming a Boltcard means writing a URL template and setting the AES keys on the NTAG424 chip. This is done once using a dedicated NFC programmer app (e.g., the Boltcard NFC Programmer).

### Keys

Five 16-byte (32 hex character) AES-128 keys are generated randomly per card:

| Key | Name | Purpose |
|-----|------|---------|
| `k0` | Auth key | Card authentication (reserved) |
| `k1` | Decrypt key | AES-128-CBC key for encrypting/decrypting `picc_data` |
| `k2` | CMAC key | Master key for CMAC signature derivation |
| `k3` | Reserved | Stored but not used in the withdrawal flow |
| `k4` | Reserved | Stored but not used in the withdrawal flow |

Keys are generated server-side and returned to the programmer app, which writes them to the card's key slots.

### URL Template

The card is programmed with a URL template containing two SUN placeholders:

```
https://example.com/api/lnurlw/{location_id}?p=<PICC_DATA>&c=<CMAC>
```

The NTAG424 chip fills in `<PICC_DATA>` and `<CMAC>` dynamically on every tap using `k1` and `k2`.

### Programming API

A typical programming endpoint:

```
POST /api/boltcard/{write_token}
Content-Type: application/json

{ "UID": "048D58D2142290" }
```

The server:
1. Validates the one-time `write_token`
2. Generates 5 random AES-128 keys
3. Stores the keys and UID in the database
4. Returns the keys and the LNURL-withdraw base URL to the programmer app:

```json
{
  "LNURLW": "https://example.com/api/lnurlw/{location_id}",
  "K0": "a1b2c3d4e5f6...",
  "K1": "f6e5d4c3b2a1...",
  "K2": "1a2b3c4d5e6f...",
  "K3": "6f5e4d3c2b1a...",
  "K4": "abcdef012345..."
}
```

The programmer app writes these keys to the card and configures the SUN URL template.

---

## Tap Flow & URL Generation

When a user taps the card, the NTAG424 chip:

1. Increments its internal read counter
2. Constructs a 16-byte plaintext: `[0xC7 || UID (7 bytes) || Counter (3 bytes LE) || padding]`
3. Encrypts it with AES-128-CBC using `k1` and a zero IV → this becomes `picc_data` (`p` parameter)
4. Derives a session MAC key from `k2`, UID, and counter using the SV2 protocol
5. Computes a CMAC over the session data, truncates to 8 bytes → this becomes `cmac` (`c` parameter)
6. Presents the complete URL to the NFC reader

The resulting URL looks like:

```
https://example.com/api/lnurlw/abc123?p=EF963FF7828658A599F3041510671E88&c=94EED9EE65337086
```

Every tap produces a **different URL** because the counter changes, which changes both the encrypted `picc_data` and the CMAC.

---

## SUN Authentication: Decryption & CMAC Verification

### Step 1: Decrypt picc_data

```
Input:  p (hex string), k1 (16 bytes from database)
Method: AES-128-CBC, zero IV, no padding

Decrypted = AES-128-CBC-Decrypt(key=k1, iv=0x00*16, data=hex_decode(p))

Verify: Decrypted[0] == 0xC7  (PICC type marker)
Extract: UID     = Decrypted[1..8]   (7 bytes)
Extract: Counter = Decrypted[8..11]  (3 bytes, little-endian → u32)
```

### Step 2: Verify CMAC

The CMAC uses NXP's **SV2 (Secure Vector 2)** key diversification per NXP AN12196:

```
1. Build SV2 (16 bytes):
   [0x3C, 0xC3, 0x00, 0x01, 0x00, 0x80] || UID (7 bytes) || Counter (3 bytes LE)

2. Derive session MAC key:
   session_key = CMAC-AES128(key=k2, message=SV2)

3. Compute full CMAC:
   full_cmac = CMAC-AES128(key=session_key, message=<empty>)

4. Truncate to 8 bytes (take bytes at odd indices):
   truncated = full_cmac[1,3,5,7,9,11,13,15]

5. Compare:
   truncated == hex_decode(c)
```

The `0x3C 0xC3` prefix in SV2 indicates MAC key derivation; encryption key derivation uses SV1 with `0xC3 0x3C`.

### Step 3: Verify UID

Compare the UID extracted from `picc_data` against the UID stored in the database at programming time. Reject if they don't match — this prevents using one card's keys with another card's URL.

---

## Replay Protection

The NTAG424's read counter is monotonically increasing and cannot be reset. The server stores the last-seen counter value and rejects any tap where the counter is not strictly greater:

```
if received_counter <= stored_counter:
    reject("Replay detected")
```

On a successful withdrawal, the server atomically updates the stored counter in the same database transaction that records the withdrawal. This prevents:

- **Replay attacks:** Re-submitting the same URL (same counter value)
- **Double-spend:** Two concurrent requests with the same tap (only one transaction commits first)

---

## Full Tap-to-Withdraw Sequence

### 1. Card tap

The NTAG424 generates a URL with encrypted `p` and `c` parameters. The phone opens it.

### 2. Initial LNURL-withdraw request

```
GET /api/lnurlw/{id}?p={picc_data}&c={cmac}
```

The server:
- Looks up the card by location/ID
- Decrypts `picc_data` with `k1` → extracts UID and counter
- Verifies CMAC with `k2`
- Checks UID matches the registered card
- Checks counter > stored counter (replay protection)
- Computes the available balance

Returns a standard [LNURL-withdraw response](./lnurl-withdraw.md#step-1--first-get-retrieve-withdraw-parameters):

```json
{
  "tag": "withdrawRequest",
  "callback": "https://example.com/api/lnurlw/{id}/callback?p=...&c=...",
  "k1": "{id}:{picc_data}",
  "defaultDescription": "Withdraw from location: ...",
  "minWithdrawable": 33000,
  "maxWithdrawable": 33000
}
```

Note: the SUN parameters (`p`, `c`) are forwarded to the callback URL so the server can re-verify on the second request.

### 3. Wallet creates invoice

The wallet displays the withdrawal offer. The user accepts. The wallet creates a BOLT-11 invoice.

### 4. Callback with invoice

```
GET /api/lnurlw/{id}/callback?p=...&c=...&k1=...&pr={bolt11_invoice}
```

The server:
- Re-verifies the SUN message (same decryption + CMAC + replay checks)
- **Atomically** in a single database transaction:
  - Updates the stored counter to the new value
  - Records the claim/withdrawal
- Pays the BOLT-11 invoice via the Lightning node
- Returns `{"status": "OK"}`

### 5. Payment received

The wallet receives the Lightning payment. The card's counter has advanced, so the same tap URL is now invalid.

---

## Building a Boltcard Server

### Requirements

1. Everything needed for an [LNURL-withdraw server](./lnurl-withdraw.md#building-a-withdraw-server)
2. AES-128-CBC decryption capability
3. CMAC-AES128 computation capability
4. An NFC card programmer app (or build your own)
5. NTAG424 DNA cards

### Database Schema

At minimum, you need a table to store card registrations:

```sql
CREATE TABLE nfc_cards (
    id TEXT PRIMARY KEY,
    location_id TEXT NOT NULL UNIQUE,

    -- AES-128 keys (32 hex chars each = 16 bytes)
    k0_auth_key TEXT NOT NULL,
    k1_decrypt_key TEXT NOT NULL,
    k2_cmac_key TEXT NOT NULL,
    k3 TEXT NOT NULL,
    k4 TEXT NOT NULL,

    -- Card identity and state
    uid TEXT,                              -- 14 hex chars (7 bytes), set after programming
    counter INTEGER NOT NULL DEFAULT 0,    -- Last-seen read counter

    created_at TIMESTAMP NOT NULL,
    programmed_at TIMESTAMP,
    last_used_at TIMESTAMP
);
```

### API Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/boltcard/{write_token}` | POST | Returns keys for the programmer app |
| `/api/lnurlw/{id}?p=...&c=...` | GET | SUN verification + LNURL-withdraw offer |
| `/api/lnurlw/{id}/callback?p=...&c=...&k1=...&pr=...` | GET | SUN re-verification + invoice payment |

### Implementation Checklist

- [ ] Generate 5 random 16-byte AES keys per card at registration
- [ ] Store keys and UID securely in the database
- [ ] Decrypt `picc_data` with AES-128-CBC (zero IV, no padding)
- [ ] Verify `0xC7` marker byte in decrypted data
- [ ] Extract UID (7 bytes) and counter (3 bytes LE) from decrypted data
- [ ] Build SV2 vector: `[0x3C, 0xC3, 0x00, 0x01, 0x00, 0x80, ...UID, ...counter]`
- [ ] Derive session MAC key: `CMAC-AES128(k2, SV2)`
- [ ] Compute and truncate CMAC (odd-indexed bytes of 16-byte CMAC → 8 bytes)
- [ ] Verify UID matches the registered card
- [ ] Verify counter > stored counter (reject replays)
- [ ] Update counter atomically with the withdrawal claim
- [ ] Forward `p` and `c` to the callback URL for re-verification
- [ ] Return standard [LNURL-withdraw](./lnurl-withdraw.md) JSON responses

### Common Pitfalls

| Pitfall | Fix |
|---------|-----|
| Using a non-zero IV for AES decryption | NTAG424 SUN always uses a **zero IV** |
| Taking even-indexed bytes for CMAC truncation | Take **odd-indexed** bytes: `[1,3,5,7,9,11,13,15]` |
| Updating counter after paying the invoice | Update counter **before** paying — atomically with the claim |
| Not re-verifying SUN on the callback | Always verify `p` and `c` again on the second request |
| Storing keys in plaintext without access control | Keys are equivalent to card ownership; protect them accordingly |

---

## Runnable Test Vectors

This repository includes a Python test that validates AN12196 vectors for:

- SV2 + session MAC key derivation (`3CC3...` prefix)
- SDMMAC truncation (odd-index bytes)
- SV1 + session ENC key derivation (`C33C...` prefix)

Run it with:

```bash
nix develop path:. -c python3 -m unittest tests/test_ntag424_vectors.py -v
```

Test file: [`tests/test_ntag424_vectors.py`](./tests/test_ntag424_vectors.py)

---

## Reference Links

- [LNURL-withdraw protocol](./lnurl-withdraw.md) — the underlying withdrawal protocol
- [LNURL-pay protocol](./lnurl-pay.md) — the reverse (payment) protocol
- [Lightning Address](./lightning-address.md) — human-friendly payment addresses
- [NXP NTAG424 DNA documentation](https://www.nxp.com/products/rfid-nfc/nfc-hf/ntag/ntag-424-dna-424-dna-tagtamper:NTAG424DNA)
- [NXP AN12196](https://www.nxp.com/docs/en/application-note/AN12196.pdf) — NTAG 424 DNA and NTAG 424 DNA TagTamper features and hints
- [Boltcard project](https://github.com/boltcard)
