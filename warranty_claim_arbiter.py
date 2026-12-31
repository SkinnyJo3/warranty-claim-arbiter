# v0.4.0
# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }

import genlayer as gl
from genlayer.types import *

LABELS = ("covered", "partial", "not_covered")
PAYOUT_BUCKETS = (0, 25, 50, 75, 100)
ERROR_EXPECTED = "[EXPECTED]"
ERROR_LLM = "[LLM_ERROR]"


def _nearest_bucket(value: int) -> int:
    return min(PAYOUT_BUCKETS, key=lambda bucket: abs(bucket - value))


class WarrantyClaimArbiter(gl.contract.Contract):
    """Arbitrate one product warranty claim against its written terms.

    Why this needs GenLayer: whether a defect is a manufacturing fault
    covered by the warranty, normal wear, or buyer misuse is a judgment
    call over free-text terms and two conflicting evidence accounts. No
    deterministic rule can settle it, and neither party should be the
    sole judge. Validators independently re-run the same assessment and
    must agree on the verdict label, with the payout percentage compared
    within one bucket, before any verdict is stored.

    Boundary: the seller deploys with the product, the warranty terms,
    and the warranty length in days. The buyer files the claim, the
    seller responds, then anyone can trigger the decision. The contract
    owns only the consensus judgment and its record; moving money stays
    with whatever escrow or marketplace integrates it.

    Deterministic guardrail: a claim filed after the warranty window
    is rejected by rule, without spending an LLM consensus round.
    One appeal with new evidence is allowed after a verdict.

    Lifecycle: open -> claimed -> responded -> decided, with one
    optional appeal round: decided -> appealed -> decided (final).
    """

    seller: Address
    buyer: Address
    product: str
    warranty_terms: str
    warranty_days: u256
    claim_description: str
    claim_evidence: str
    days_since_purchase: u256
    seller_response: str
    seller_evidence: str
    appeal_evidence: str
    status: str
    verdict: str
    payout_percent: u256
    reason: str
    clause: str
    appeals_used: u256

    def __init__(self, product: str, warranty_terms: str, warranty_days: u256):
        if not product.strip():
            raise gl.vm.UserError(f"{ERROR_EXPECTED} empty product")
        if not warranty_terms.strip():
            raise gl.vm.UserError(f"{ERROR_EXPECTED} empty warranty terms")
        if int(warranty_days) <= 0:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} warranty_days must be positive")
        self.seller = gl.message.sender_address
        self.buyer = gl.message.sender_address
        self.product = product[:500]
        self.warranty_terms = warranty_terms[:4000]
        self.warranty_days = warranty_days
        self.claim_description = ""
        self.claim_evidence = ""
        self.days_since_purchase = u256(0)
        self.seller_response = ""
        self.seller_evidence = ""
        self.appeal_evidence = ""
        self.status = "open"
        self.verdict = ""
        self.payout_percent = u256(0)
        self.reason = ""
        self.clause = ""
        self.appeals_used = u256(0)

    @gl.public.write
    def file_claim(
        self, description: str, evidence: str, days_since_purchase: u256
    ) -> None:
        if gl.message.sender_address == self.seller:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} seller cannot claim own warranty")
        if self.status != "open":
            raise gl.vm.UserError(f"{ERROR_EXPECTED} claim already filed")
        if not description.strip():
            raise gl.vm.UserError(f"{ERROR_EXPECTED} empty claim description")
        self.buyer = gl.message.sender_address
        self.claim_description = description[:3000]
        self.claim_evidence = evidence[:3000]
        self.days_since_purchase = days_since_purchase
        if int(days_since_purchase) > int(self.warranty_days):
            # Deterministic expiry: no consensus round needed.
            self.status = "decided"
            self.verdict = "not_covered"
            self.payout_percent = u256(0)
            self.reason = "Claim filed after the warranty window expired."
            self.clause = "warranty period"
        else:
            self.status = "claimed"

    @gl.public.write
    def respond(self, response: str, evidence: str) -> None:
        if gl.message.sender_address != self.seller:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} only seller responds")
        if self.status != "claimed":
            raise gl.vm.UserError(f"{ERROR_EXPECTED} no open claim to answer")
        if not response.strip():
            raise gl.vm.UserError(f"{ERROR_EXPECTED} empty seller response")
        self.seller_response = response[:3000]
        self.seller_evidence = evidence[:3000]
        self.status = "responded"

    @gl.public.write
    def appeal(self, evidence: str) -> None:
        sender = gl.message.sender_address
        if sender != self.seller and sender != self.buyer:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} only a party can appeal")
        if self.status != "decided":
            raise gl.vm.UserError(f"{ERROR_EXPECTED} nothing to appeal yet")
        if int(self.days_since_purchase) > int(self.warranty_days):
            # Expiry is mandatory: an out-of-window claim can never be
            # reopened by appeal evidence or a consensus round.
            raise gl.vm.UserError(
                f"{ERROR_EXPECTED} warranty expired, appeal not allowed"
            )
        if int(self.appeals_used) >= 1:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} appeal already used")
        if not evidence.strip():
            raise gl.vm.UserError(f"{ERROR_EXPECTED} empty appeal evidence")
        self.appeal_evidence = evidence[:3000]
        self.appeals_used = u256(1)
        self.status = "appealed"

    @gl.public.write
    def decide(self) -> None:
        if self.status not in ("responded", "appealed"):
            raise gl.vm.UserError(f"{ERROR_EXPECTED} not ready to decide")
        if int(self.days_since_purchase) > int(self.warranty_days):
            # Defense in depth: even if an expired claim somehow reaches
            # decide() (e.g. appealed before this guard existed), expiry
            # wins deterministically and no consensus round runs.
            self.status = "decided"
            self.verdict = "not_covered"
            self.payout_percent = u256(0)
            self.reason = "Claim filed after the warranty window expired."
            self.clause = "warranty period"
            return

        product = self.product
        terms = self.warranty_terms
        warranty_days = int(self.warranty_days)
        days = int(self.days_since_purchase)
        claim = self.claim_description
        claim_evidence = self.claim_evidence
        response = self.seller_response
        seller_evidence = self.seller_evidence
        appeal_evidence = self.appeal_evidence

        def leader_fn():
            prompt = f"""You are arbitrating a product warranty claim.

Product: {product}
Warranty length: {warranty_days} days. Claim filed {days} days after purchase.

Written warranty terms:
{terms}

Buyer claim:
{claim}

Buyer evidence:
{claim_evidence}

Seller response:
{response}

Seller evidence:
{seller_evidence}

Appeal evidence (may be empty):
{appeal_evidence}

Decide exactly one label, based only on the written terms:
- "covered": the defect falls under the warranty (for example a
  manufacturing fault) and no exclusion in the terms applies.
- "partial": part of the claim is covered, or fault is shared between
  a covered defect and misuse or wear.
- "not_covered": an exclusion applies (misuse, accidental damage,
  normal wear, consumables) or the defect is outside the terms.

Also give a payout percentage of the repair or replacement cost the
seller should bear: 100 for covered, 0 for not_covered, and 25, 50,
or 75 for partial. Name the single clause of the terms that decides
the case, in a few words, and give one short reason sentence.
Respond with JSON only:
{{"label": "<one label>", "payout_percent": <0, 25, 50, 75, or 100>,
"clause": "<deciding clause>", "reason": "<one sentence>"}}"""
            result = gl.nondet.exec_prompt(prompt, response_format="json")
            if not isinstance(result, dict):
                raise gl.vm.UserError(f"{ERROR_LLM} non-dict arbiter response")
            label = result.get("label")
            if label not in LABELS:
                raise gl.vm.UserError(f"{ERROR_LLM} invalid arbiter label")
            try:
                payout = int(round(float(str(result.get("payout_percent")))))
            except (ValueError, TypeError):
                raise gl.vm.UserError(f"{ERROR_LLM} invalid payout percent")
            payout = _nearest_bucket(max(0, min(100, payout)))
            # Keep label and payout consistent so consensus compares a
            # coherent pair, not two independent guesses.
            if label == "covered":
                payout = 100
            elif label == "not_covered":
                payout = 0
            elif payout in (0, 100):
                payout = 50
            return {
                "label": label,
                "payout_percent": payout,
                "clause": str(result.get("clause", ""))[:120],
                "reason": str(result.get("reason", ""))[:300],
            }

        def validator_fn(leader_result) -> bool:
            if not isinstance(leader_result, gl.vm.Return):
                return False
            leader = leader_result.calldata
            if not isinstance(leader, dict) or leader.get("label") not in LABELS:
                return False
            try:
                mine = leader_fn()
            except Exception:
                return False
            if mine["label"] != leader["label"]:
                return False
            return abs(mine["payout_percent"] - int(leader["payout_percent"])) <= 25

        outcome = gl.vm.run_nondet(leader_fn, validator_fn)
        self.verdict = outcome["label"]
        self.payout_percent = u256(int(outcome["payout_percent"]))
        self.clause = outcome["clause"]
        self.reason = outcome["reason"]
        self.status = "decided"

    @gl.public.view
    def get_state(self) -> dict:
        return {
            "seller": str(self.seller),
            "buyer": str(self.buyer),
            "product": self.product,
            "warranty_days": int(self.warranty_days),
            "days_since_purchase": int(self.days_since_purchase),
            "status": self.status,
            "verdict": self.verdict,
            "payout_percent": int(self.payout_percent),
            "clause": self.clause,
            "reason": self.reason,
            "appeals_used": int(self.appeals_used),
        }
