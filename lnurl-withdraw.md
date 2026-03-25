# LNURL-withdraw (LUD-03): Protocol Reference

LNURL-withdraw lets a user withdraw funds from a service. Instead of asking the user to paste a Lightning invoice, the service displays a QR code or link that the wallet scans to pull funds.

> See also: [LNURL-pay](./lnurl-pay.md) (the reverse — pushing funds to a service) and [Lightning Address](./lightning-address.md) (human-friendly LNURL-pay).

---

## Protocol Flow

```
Wallet                              Service
  |                                    |
  |--- GET decoded LNURL ------------>|
  |<-- withdrawRequest JSON ----------|
  |                                    |
  |  (user picks amount,              |
  |   wallet creates BOLT-11 invoice) |
  |                                    |
  |--- GET callback?k1=...&pr=... --->|
  |<-- {"status": "OK"} --------------|
  |                                    |
  |  (service pays invoice async,     |
  |   wallet waits for payment)       |
```

Key difference from [LNURL-pay](./lnurl-pay.md): in LNURL-pay the **wallet pays** an invoice from the service. In LNURL-withdraw the **service pays** an invoice from the wallet. The direction of money flow is reversed.

---

## Step 1 — First GET: Retrieve Withdraw Parameters

The wallet scans a LNURL QR code, decodes it (see [LUD-01](https://github.com/lnurl/luds/blob/luds/01.md)), and makes a GET request to the decoded URL. The service responds:

```json
{
  "tag": "withdrawRequest",
  "callback": "https://service.com/lnurl/withdraw/callback",
  "k1": "random-or-session-string",
  "defaultDescription": "Withdrawal from Service",
  "minWithdrawable": 1000,
  "maxWithdrawable": 500000000
}
```

| Field | Type | Description |
|-------|------|-------------|
| `tag` | string | Always `"withdrawRequest"` |
| `callback` | string | URL the wallet calls in step 2 |
| `k1` | string | Unique identifier for this withdraw session |
| `defaultDescription` | string | Default description for the invoice the wallet will create |
| `minWithdrawable` | number | Min amount in **millisatoshis** (or 0) |
| `maxWithdrawable` | number | Max amount in **millisatoshis** |

All amounts are in **millisatoshis**, consistent with [LNURL-pay](./lnurl-pay.md).

---

## Step 2 — Second GET: Submit Invoice

The wallet displays a dialog where the user picks an amount within bounds:

```
max can receive = min(maxWithdrawable, local estimate of routable amount)
min can receive = max(minWithdrawable, local minimum)
```

The wallet creates a BOLT-11 invoice for the chosen amount and calls:

```
GET <callback><?|&>k1=<k1>&pr=<bolt11_invoice>
```

The service responds:

```json
{"status": "OK"}
```

or

```json
{"status": "ERROR", "reason": "error details..."}
```

After responding `OK`, the service attempts to pay the invoice **asynchronously**. The wallet waits for the incoming payment.

---

## Building a Withdraw Server

### Endpoints

You need two endpoints:

#### Endpoint A: `GET /lnurl/withdraw/<session_id>`

Generates and returns the withdraw offer. The `session_id` can be embedded in the QR code shown to the user.

```json
{
  "tag": "withdrawRequest",
  "callback": "https://yourdomain.com/lnurl/withdraw/callback",
  "k1": "<unique_session_token>",
  "defaultDescription": "Withdraw from YourService",
  "minWithdrawable": 1000,
  "maxWithdrawable": 50000000
}
```

#### Endpoint B: `GET /lnurl/withdraw/callback?k1=<k1>&pr=<bolt11>`

Processes the withdrawal request:

1. Validate `k1` — exists, not expired, not already used.
2. Decode the BOLT-11 invoice; verify amount is within `[minWithdrawable, maxWithdrawable]`.
3. Mark `k1` as used (before paying, to prevent double-spend).
4. Return `{"status": "OK"}`.
5. Asynchronously pay the invoice via your Lightning node.

If anything fails, return `{"status": "ERROR", "reason": "..."}`.

---

## Security Considerations

The `k1` value is essentially a **bearer token** — anyone with a valid `k1` can withdraw funds. This makes security critical:

- **Single-use:** Always invalidate `k1` after first use.
- **Short-lived:** Expire `k1` values after a short time window (e.g., 5-10 minutes).
- **Authentication:** Optionally require prior authentication (LNURL-auth, email verification, login session) before displaying the withdraw QR.
- **Rate limiting:** Rate-limit the withdraw endpoint to prevent brute-force `k1` guessing.
- **Amount validation:** Always validate the invoice amount server-side against the bounds you advertised.

---

## Common Pitfalls

| Pitfall | Fix |
|---------|-----|
| `k1` reuse allowing double-withdrawal | Mark `k1` as used **before** paying the invoice |
| Amounts in satoshis instead of millisatoshis | All LNURL amounts are in **millisatoshis** |
| Missing CORS headers | Browser-based wallets need `Access-Control-Allow-Origin: *` |
| Paying the invoice synchronously and blocking the response | Return `{"status": "OK"}` first, pay **asynchronously** |
| No expiry on `k1` tokens | Always set a TTL; clean up expired tokens |

---

## Reference Links

- [LUD-03: LNURL-withdraw spec](https://github.com/lnurl/luds/blob/luds/03.md)
- [LUD-01: Base LNURL encoding](https://github.com/lnurl/luds/blob/luds/01.md)
- [LNURL-pay](./lnurl-pay.md) — the reverse protocol (paying a service)
- [Lightning Address](./lightning-address.md) — human-friendly LNURL-pay addresses
- [LNURL spec (all LUDs)](https://github.com/lnurl/luds)
