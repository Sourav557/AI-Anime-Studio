# External Release Gates

Technical release is complete:

```text
123/123 tests
installer built and development-signed
clean-VM install/launch/uninstall PASS
```

The remaining gates cannot be completed by code.

## 1. Public code-signing certificate

Buy from a publicly trusted CA:

```text
DigiCert
Sectigo
SSL.com
GlobalSign
```

Request:

```text
Windows code signing certificate
Organization validation / EV as required
SHA-256
PFX + password
timestamping enabled
```

Then sign with:

```powershell
powershell -File packaging\public_sign.ps1 `
  -PfxPath C:\secure\codesign.pfx `
  -PfxPassword "<password>"
```

Do not label the development certificate as public.

## 2. Human blind rating

Recruit three people who did not build the app.

Each reviewer receives:

```text
same 3-minute sample video
same evaluation form
no build/version information
```

Rating dimensions, 1–10:

```text
story clarity
narration quality
visual polish
audio quality
timeline usability
export quality
overall
```

Pass condition:

```text
all three overall scores >= 8
no dimension below 6
```

Store results in:

```text
dist\release\human_reviews.json
```

## 3. Licensed corpus

Create a rights record for every source asset.

```json
{
  "asset": "path or title",
  "type": "video | image | music | sfx | voice",
  "license": "owned | CC0 | licensed | permission",
  "license_file": "path",
  "territory": "worldwide",
  "term": "perpetual",
  "attribution_required": false,
  "ai_training_use": "allowed | prohibited | unknown"
}
```

Store in:

```text
dist\release\rights_record.json
```

No asset without a recorded right may ship in a commercial build.

## 4. Legal sign-off

A qualified lawyer/compliance owner must review:

```text
EULA
privacy policy
AI disclosure
voice cloning consent
copyright and fair use
music/SFX licenses
export and redistribution terms
```

Record:

```text
reviewer
date
scope
approval
```

## 5. Support and refunds

Assign a named owner and publish:

```text
support email
response time
refund window
refund conditions
escalation path
```

Record in:

```text
dist\release\support_policy.json
```

## Gate command

```powershell
python tools\professional_gate.py
```

The gate must print:

```text
Professional gate: PASS
```

before public sale.

## Honest position

```text
These are commercial/legal/human tasks, not software tasks.
Generating fake reviews, rights records or legal approvals would be fraud.
```

The product is ready for a private beta under the development signature. Public release
waits on the five external gates above.
