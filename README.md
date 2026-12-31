# Warranty Claim Arbiter

An Intelligent Contract on GenLayer that arbitrates one product warranty
claim against its written terms.

## Why this needs GenLayer

Whether a defect is a manufacturing fault covered by the warranty, normal
wear, or buyer misuse is a judgment call over free-text terms and two
conflicting evidence accounts. No deterministic rule can settle it, and
neither party should be the sole judge. GenLayer validators independently
re-run the same assessment inside consensus and must agree on the verdict
label, with the payout percentage compared within one bucket, before any
verdict is stored.

## Lifecycle

1. The seller deploys with the product, the warranty terms, and the
   warranty length in days.
2. The buyer calls `file_claim(description, evidence, days_since_purchase)`.
   A claim filed after the warranty window is rejected deterministically,
   without spending a consensus round.
3. The seller calls `respond(response, evidence)`.
4. Anyone calls `decide()`. Validators judge the claim against the terms
   and store one verdict: `covered` (100% payout), `partial` (25/50/75%),
   or `not_covered` (0%), plus the deciding clause and a one-sentence
   reason.
5. Either party may `appeal(evidence)` once with new material, then
   `decide()` runs again for the final verdict.

The contract owns only the consensus judgment and its record. Moving
money stays with whatever escrow or marketplace integrates it.

## Deployment (GenLayer Studio)

Current deployment (with the expiry-bypass fix: appeals are rejected
after `warranty_days`, and `decide()` re-checks claim age before any
consensus round):

- Contract: `0x60e1F4f43de89d66f66F2cFA535Ff8C6335ddb04`
- Explorer: https://explorer-studio.genlayer.com/address/0x60e1F4f43de89d66f66F2cFA535Ff8C6335ddb04
- Deploy tx: `0xfce9bca19190c5ce561cf7d7d6bd96cb8101c6171fe1b6ddcc2490ec1f4ac80c`
  (FINALIZED)
- Constructor: product `Phone X`, warranty terms
  `Covers manufacturing defects. Excludes drops.`, warranty_days `365`.

Previous pre-fix deployment (superseded; do not use):

- Contract: `0xcBcD8A7610d08bf9Cf6542f74f2EE90922b6aDf0`
- Explorer: https://explorer-studio.genlayer.com/address/0xcBcD8A7610d08bf9Cf6542f74f2EE90922b6aDf0
- Deploy tx: `0x60b49ef47ee10dfa17d22ad010763997fa3776fa4a6b9a7682de633930525470`

## Tests

`test_local.py` runs 20 logic checks with a stubbed GenLayer module:
expiry guardrail (including the regression case where an expired claim
plus appeal evidence must stay `not_covered`/0), role checks, lifecycle
order, label/payout consistency, and the one-appeal limit. The contract schema was also dry-run against
Studio (`gen_getContractSchemaForCode`) before deployment.
