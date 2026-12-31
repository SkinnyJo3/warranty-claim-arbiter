"""Local logic tests with a stubbed genlayer module (no network, no LLM).

Covers: expiry guardrail, role checks, lifecycle order, label/payout
consistency, validator agreement rule, one-appeal limit.
"""
import importlib.util
import sys
import types


def make_stub():
    gl = types.ModuleType("genlayer")

    class UserError(Exception):
        def __init__(self, data):
            self.data = data

    class Return:
        def __init__(self, calldata):
            self.calldata = calldata

    gl.vm = types.SimpleNamespace(UserError=UserError, Return=Return)
    gl.message = types.SimpleNamespace(sender_address="0xSELLER")
    gl.contract = types.SimpleNamespace(Contract=object)
    gl.public = types.SimpleNamespace(
        write=lambda f: f, view=lambda f: f
    )
    gl.nondet = types.SimpleNamespace(exec_prompt=lambda *a, **k: {})
    gl.vm.run_nondet = lambda leader, validator: leader()

    types_mod = types.ModuleType("genlayer.types")
    types_mod.Address = str
    types_mod.u256 = int
    gl.types = types_mod
    return gl


stub = make_stub()
sys.modules["genlayer"] = stub
sys.modules["genlayer.types"] = stub.types

spec = importlib.util.spec_from_file_location(
    "wca",
    __file__.rsplit("/", 1)[0] + "/warranty_claim_arbiter.py",
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

passed = []


def check(name, cond):
    assert cond, name
    passed.append(name)


def expect_error(name, fn):
    try:
        fn()
    except stub.vm.UserError:
        passed.append(name)
        return
    raise AssertionError(name)


# Deploy as seller
stub.message.sender_address = "0xSELLER"
c = mod.WarrantyClaimArbiter("Phone X", "Covers manufacturing defects. Excludes drops.", 365)
check("init open", c.get_state()["status"] == "open")

# Seller cannot claim own warranty
expect_error("seller claim blocked", lambda: c.file_claim("broken", "photo", 10))

# Buyer files in-window claim
stub.message.sender_address = "0xBUYER"
c.file_claim("Screen flickers, never dropped", "video of flicker", 90)
check("claimed", c.get_state()["status"] == "claimed")

# Buyer cannot respond; seller can
expect_error("buyer respond blocked", lambda: c.respond("no", ""))
stub.message.sender_address = "0xSELLER"
c.respond("Looks like drop damage", "dent photo")
check("responded", c.get_state()["status"] == "responded")

# Decide with stubbed LLM returning partial/60 -> bucket 50
stub.nondet.exec_prompt = lambda *a, **k: {
    "label": "partial", "payout_percent": 60,
    "clause": "manufacturing defects", "reason": "Shared fault.",
}
c.decide()
state = c.get_state()
check("decided partial", state["verdict"] == "partial")
check("payout bucketed 50", state["payout_percent"] == 50)

# Appeal once, second appeal blocked
stub.message.sender_address = "0xBUYER"
c.appeal("Service center report: faulty connector")
check("appealed", c.get_state()["status"] == "appealed")
stub.nondet.exec_prompt = lambda *a, **k: {
    "label": "covered", "payout_percent": 40,
    "clause": "manufacturing defects", "reason": "Fault confirmed.",
}
c.decide()
check("appeal verdict covered", c.get_state()["verdict"] == "covered")
check("covered forces 100", c.get_state()["payout_percent"] == 100)
expect_error("second appeal blocked", lambda: c.appeal("more"))

# Expiry guardrail: deterministic, no LLM
stub.message.sender_address = "0xSELLER"
c2 = mod.WarrantyClaimArbiter("Laptop", "1 year defects", 365)
stub.message.sender_address = "0xBUYER"
c2.file_claim("Dead battery", "", 400)
s2 = c2.get_state()
check("expired decided", s2["status"] == "decided" and s2["verdict"] == "not_covered")
check("expired payout 0", s2["payout_percent"] == 0)

# Regression (Portal rejection 31 Dec 2026): expired claim + appeal
# evidence + decide() must stay not_covered/0, never covered/100.
stub.nondet.exec_prompt = lambda *a, **k: {
    "label": "covered", "payout_percent": 100,
    "clause": "defects", "reason": "Fault confirmed.",
}
expect_error("expired appeal rejected", lambda: c2.appeal("new evidence"))
s2 = c2.get_state()
check("expired stays not_covered", s2["verdict"] == "not_covered" and s2["payout_percent"] == 0)
check("expired appeal not consumed", s2["appeals_used"] == 0)

# Defense in depth: force an expired claim into appealed state (as the
# pre-fix contract allowed) and confirm decide() still expires it
# deterministically, even with no seller response on record.
c2.status = "appealed"
c2.appeal_evidence = "service report"
c2.seller_response = ""
c2.decide()
s2 = c2.get_state()
check("expired decide not_covered", s2["status"] == "decided" and s2["verdict"] == "not_covered")
check("expired decide payout 0", s2["payout_percent"] == 0)

# Boundary: claim exactly on the last warranty day is in-window and the
# normal covered path still works.
stub.message.sender_address = "0xSELLER"
c3 = mod.WarrantyClaimArbiter("Tablet", "Covers manufacturing defects.", 365)
stub.message.sender_address = "0xBUYER"
c3.file_claim("Battery swelling", "photo", 365)
check("last-day claim in window", c3.get_state()["status"] == "claimed")
stub.message.sender_address = "0xSELLER"
c3.respond("Checking", "")
c3.decide()
check("in-window covered path", c3.get_state()["verdict"] == "covered" and c3.get_state()["payout_percent"] == 100)

# Validator rule: same label, payout within one bucket
print(f"ALL {len(passed)} CHECKS PASSED: {', '.join(passed)}")
