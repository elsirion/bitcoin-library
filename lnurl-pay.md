# LNURL-pay (LUD-06): Protocol Reference

LNURL-pay lets a wallet scan a static QR code or click a static link and receive payment details dynamically. It is a two-round GET-based protocol.

> See also: [Lightning Address](./lightning-address.md) (a human-friendly way to initiate LNURL-pay) and [LNURL-withdraw](./lnurl-withdraw.md) (the reverse flow).

---

## LNURL Basics (LUD-01)

LNURL is a bech32-encoded HTTPS URL that wallets interact with automatically. A raw URL like `https://service.com/api?q=3fc3645b...` is bech32-encoded into `LNURL1DP68GURN8GHJ7UM9...`.

**Key rules:**

- Must be HTTPS (clearnet) or HTTP (Tor onion). No self-signed certificates on clearnet.
- HTTP status codes are meaningless; clients parse the JSON body directly.
- CORS: endpoints must set `Access-Control-Allow-Origin: *`.
- Errors are always returned as `{"status": "ERROR", "reason": "..."}`.

---

## Protocol Flow

```
Wallet                              Service
  |                                    |
  |--- GET decoded LNURL ------------>|
  |<-- payRequest JSON ---------------|
  |                                    |
  |  (user picks amount)              |
  |                                    |
  |--- GET callback?amount=<msat> --->|
  |<-- { pr: "<bolt11>", routes: [] } |
  |                                    |
  |  (wallet verifies & pays invoice) |
```

---

## Step 1 — First GET: Retrieve Pay Parameters

The wallet GETs the decoded LNURL. The service responds:

```json
{
  "tag": "payRequest",
  "callback": "https://service.com/lnurl/pay/callback",
  "minSendable": 1000,
  "maxSendable": 100000000,
  "metadata": "[[\"text/plain\",\"Pay to service\"]]",
  "commentAllowed": 140
}
```

| Field | Type | Description |
|-------|------|-------------|
| `tag` | string | Always `"payRequest"` |
| `callback` | string | URL the wallet calls in step 2 |
| `minSendable` | number | Minimum amount in **millisatoshis** (>= 1) |
| `maxSendable` | number | Maximum amount in **millisatoshis** |
| `metadata` | string | JSON array serialized as a string (see below) |
| `commentAllowed` | number | *(Optional, LUD-12)* Max characters for a comment |

### Metadata Format

`metadata` is a JSON array encoded as a **string**. Required and optional entries:

| Entry type | Required | Description |
|------------|----------|-------------|
| `["text/plain", "..."]` | Yes | Short description shown at payment time |
| `["text/long-desc", "..."]` | No | Longer description, may contain newlines |
| `["image/png;base64", "..."]` | No | 512x512 PNG thumbnail, max 136536 chars |
| `["image/jpeg;base64", "..."]` | No | 512x512 JPEG thumbnail, max 136536 chars |
| `["text/identifier", "user@domain"]` | No* | Internet identifier ([Lightning Address](./lightning-address.md)) |
| `["text/email", "user@domain"]` | No* | Actual email address |

\* Required by [LUD-16 / Lightning Address](./lightning-address.md) — use `text/email` if it's a real email, otherwise `text/identifier`.

The metadata array is sent as a string in the JSON response:

```json
"metadata": "[[\"text/plain\", \"lorem ipsum blah blah\"]]"
```

---

## Step 2 — Second GET: Request Invoice

The wallet calls:

```
GET <callback><?|&>amount=<millisatoshis>[&comment=<string>]
```

The service returns:

```json
{
  "pr": "<bech32 BOLT-11 invoice>",
  "routes": []
}
```

### Server-side requirements for the invoice

1. Compute `description_hash = sha256(utf8_bytes(metadata_string))` where `metadata_string` is the exact raw JSON string from step 1.
2. Set the invoice `h` tag (`description_hash`) to this value.
3. Set the invoice amount to the requested `amount`.

The `metadata` string **must be byte-identical** between step 1 and step 2. Store it or rebuild it deterministically.

### Wallet-side verification

1. Verify `h` tag in the invoice matches `sha256(metadata)`.
2. Verify the invoice amount matches the requested amount.
3. Pay the invoice — no further user confirmation needed.

---

## Comments (LUD-12)

If the step-1 response includes `"commentAllowed": N` (N > 0), the wallet may attach a `comment` query parameter (up to N characters) in the step-2 callback:

```
GET <callback><?|&>amount=<msat>&comment=<string>
```

Total URL length is limited to ~2000 characters, which bounds the practical comment size.

---

## Common Pitfalls

| Pitfall | Fix |
|---------|-----|
| `metadata` differs between call 1 and call 2 | Store or deterministically rebuild the exact same string |
| Using `description` instead of `description_hash` | LNURL-pay requires `description_hash` (`h` tag) |
| Amounts in satoshis instead of millisatoshis | All LNURL amounts are in **millisatoshis** |
| Missing CORS headers | Browser-based wallets won't work without `Access-Control-Allow-Origin: *` |
| Self-signed TLS cert | Not allowed on clearnet; use Let's Encrypt |

---

## Reference Links

- [LUD-01: Base LNURL encoding](https://github.com/lnurl/luds/blob/luds/01.md)
- [LUD-06: LNURL-pay spec](https://github.com/lnurl/luds/blob/luds/06.md)
- [LUD-12: Comments in payRequest](https://github.com/lnurl/luds/blob/luds/12.md)
- [LUD-16: Lightning Address](https://github.com/lnurl/luds/blob/luds/16.md) — see [lightning-address.md](./lightning-address.md)
- [LNURL-withdraw](./lnurl-withdraw.md) — the reverse protocol
