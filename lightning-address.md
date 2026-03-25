# Lightning Address (LUD-16): Building an LN Address Server

A Lightning Address is a human-readable identifier in the format `user@domain` that maps to the [LNURL-pay](./lnurl-pay.md) flow. It removes the need for QR codes or bech32-encoded strings.

> See also: [LNURL-pay](./lnurl-pay.md) (the underlying payment protocol) and [LNURL-withdraw](./lnurl-withdraw.md) (for letting users pull funds out).

---

## How It Works

```
user@domain
    ↓ wallet transforms to URL
GET https://domain/.well-known/lnurlp/user
    ↓ returns standard LNURL-pay JSON (see lnurl-pay.md, step 1)
    ↓ rest of the flow is identical to LNURL-pay
```

**That's it.** A Lightning Address is just a way to derive the initial [LNURL-pay](./lnurl-pay.md) endpoint URL from a friendly identifier. The entire payment protocol after that first GET is standard LNURL-pay.

---

## Resolution Rules

| Address | Request URL |
|---------|------------|
| `satoshi@bitcoin.org` | `https://bitcoin.org/.well-known/lnurlp/satoshi` |
| `user@abc123.onion` | `http://abc123.onion/.well-known/lnurlp/user` |
| `user+tag@domain.com` | `https://domain.com/.well-known/lnurlp/user+tag` |

**Username constraints:** `a-z0-9-_.` only (plus `+` for tags). Lowercase only, much stricter than email.

### Tags (optional)

Services can support `user+tag@domain` addresses. The service strips the `+tag` portion and resolves to the same user, optionally adding a `["text/tag", "tag"]` entry to the metadata.

---

## Building an LN Address Server

### Requirements

1. **A domain** with HTTPS (Let's Encrypt is fine)
2. **An HTTP server** serving the `/.well-known/lnurlp/` path
3. **A Lightning node** (LND, CLN, etc.) to generate BOLT-11 invoices

### Minimal API Surface

You need exactly **two endpoints** per user:

#### Endpoint 1: `GET /.well-known/lnurlp/<username>`

Returns the [LNURL-pay](./lnurl-pay.md) parameters. This is the endpoint that makes the Lightning Address work.

```json
{
  "tag": "payRequest",
  "callback": "https://yourdomain.com/lnurl/pay/<username>",
  "minSendable": 1000,
  "maxSendable": 100000000000,
  "metadata": "[[\"text/identifier\",\"username@yourdomain.com\"],[\"text/plain\",\"Payment to username\"]]",
  "commentAllowed": 255
}
```

The `metadata` **must** include either a `text/identifier` or `text/email` entry containing the Lightning Address itself.

#### Endpoint 2: `GET /lnurl/pay/<username>?amount=<msat>[&comment=<str>]`

This is the [LNURL-pay callback](./lnurl-pay.md#step-2--second-get-request-invoice). It generates and returns an invoice.

1. Look up the user.
2. Validate `amount` is within `[minSendable, maxSendable]`.
3. Build the same `metadata` string as endpoint 1 (must be byte-identical).
4. Compute `description_hash = sha256(metadata_bytes)`.
5. Call your Lightning node to create an invoice with:
   - `value_msat` = the requested amount
   - `description_hash` = the computed hash
6. Return:

```json
{
  "pr": "<bolt11_invoice>",
  "routes": []
}
```

For full details on metadata format, description_hash computation, and wallet verification, see the [LNURL-pay reference](./lnurl-pay.md).

---

## Sending vs Receiving

A wallet can support **sending** to Lightning Addresses without supporting receiving — it just needs to do the string transformation and follow the LNURL-pay flow. Any provider that supports **receiving** (i.e., runs the server described above) will typically also support sending for its users.

### Sending (wallet-side only)

1. Parse `user@domain` into username and domain.
2. GET `https://domain/.well-known/lnurlp/username`.
3. Follow the standard [LNURL-pay](./lnurl-pay.md) flow from there.

### Receiving (requires server)

Run the two endpoints described above. HTTPS is mandatory — this is sensitive data where MITM attacks affect real money.

---

## Implementation Checklist

- [ ] Serve `/.well-known/lnurlp/<username>` over HTTPS
- [ ] Return correct `metadata` as a JSON-encoded **string** (not a raw object)
- [ ] Include `text/identifier` or `text/email` in metadata
- [ ] `metadata` must be identical between endpoint 1 and 2 (same string, same hash)
- [ ] Use `description_hash` (not `description`) in the invoice — see [LNURL-pay](./lnurl-pay.md)
- [ ] Set `Access-Control-Allow-Origin: *` on all endpoints
- [ ] Validate amount bounds
- [ ] Handle errors with `{"status": "ERROR", "reason": "..."}`
- [ ] Optionally support `comment` parameter ([LUD-12](./lnurl-pay.md#comments-lud-12))

---

## Reference Links

- [Lightning Address repo](https://github.com/andrerfneves/lightning-address)
- [LUD-16: Paying to static internet identifiers](https://github.com/lnurl/luds/blob/luds/16.md)
- [LNURL-pay protocol](./lnurl-pay.md) — the underlying payment protocol
- [LNURL-withdraw protocol](./lnurl-withdraw.md) — the reverse (withdrawal) protocol
