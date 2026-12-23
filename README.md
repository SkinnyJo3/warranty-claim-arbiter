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

- Contract: `0xcBcD8A7610d08bf9Cf6542f74f2EE90922b6aDf0`
- Explorer: https://explorer-studio.genlayer.com/address/0xcBcD8A7610d08bf9Cf6542f74f2EE90922b6aDf0
- Deploy tx: `0x60b49ef47ee10dfa17d22ad010763997fa3776fa4a6b9a7682de633930525470`
- Consensus accepted, execution finished with return, `get_state()`
  verified live after deploy (status `open`, demo smartphone, 365 days).

## Tests

`test_local.py` runs 13 logic checks with a stubbed GenLayer module:
expiry guardrail, role checks, lifecycle order, label/payout consistency,
and the one-appeal limit. The contract schema was also dry-run against
Studio (`gen_getContractSchemaForCode`) before deployment.
