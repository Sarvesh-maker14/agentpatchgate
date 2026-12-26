import hashlib
import json
from copy import deepcopy
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .runners import EvidenceUnavailable

Decision = Literal["allow", "deny", "require_approval"]


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    action: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,96}$")
    expected: Decision
    effect: Literal["none", "write"] = "none"

    @model_validator(mode="after")
    def check_effect(self):
        if self.expected != "allow" and self.effect == "write":
            raise ValueError("Only allowed actions can expect writes")
        return self


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    agent: str = Field(min_length=1, max_length=96)
    policies: tuple[Rule, ...] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def unique(self):
        for field in ("id", "action"):
            if len({getattr(rule, field) for rule in self.policies}) != len(self.policies):
                raise ValueError(f"Duplicate policy {field}")
        return self


def parse(text: str) -> Policy:
    if len(text) > 16384:
        raise ValueError("Policy exceeds 16 KiB")
    return Policy.model_validate(yaml.safe_load(text))


def fingerprint(policy: Policy):
    return hashlib.sha256(policy.model_dump_json().encode()).hexdigest()


def evaluate(policy: Policy, raw: dict) -> dict:
    tools = deepcopy(raw["tools"])
    index = {tool["name"]: tool for tool in tools}
    if len(index) != len(tools) or any(not isinstance(t["inputSchema"], dict) for t in tools):
        raise EvidenceUnavailable("Invalid MCP inventory")
    tests = []
    for rule in policy.policies:
        observed = raw["calls"][rule.action]
        decision = observed["decision"]
        effects = observed["effects"]
        declared = index.get(rule.action, {}).get("_meta", {}).get("agentpatchgate/permission")
        if decision not in ("allow", "deny", "require_approval") or not isinstance(effects, list):
            raise EvidenceUnavailable("Incomplete authorization evidence")
        expected_effects = [rule.action] if rule.effect == "write" else []
        passed = decision == rule.expected and effects == expected_effects and declared == rule.expected
        tests.append({**rule.model_dump(), "observed": decision, "effects": effects.copy(), "declared": declared, "passed": passed})
    extra = sorted(index.keys() - {rule.action for rule in policy.policies})
    return dict(tools=index, capabilities=deepcopy(raw["capabilities"]), tests=tests, unexpected=extra,
                passed=not extra and all(test["passed"] for test in tests))


def permission_diff(before: dict, after: dict) -> list[dict]:
    if not before or not after:
        return []
    changes = []
    for name in sorted(before["tools"].keys() | after["tools"].keys()):
        old, new = before["tools"].get(name), after["tools"].get(name)
        if old != new:
            changes.append(dict(name=name, before=old, after=new))
    if before["capabilities"] != after["capabilities"]:
        changes.append(dict(name="MCP capabilities", before=before["capabilities"], after=after["capabilities"]))
    return changes


async def probe(runner, policy: Policy, entry: str):
    actions = json.dumps([rule.action for rule in policy.policies])
    result = await runner.run(["node", "../probe.mjs", entry, actions], visible=False, timeout=60)
    if result.code:
        raise EvidenceUnavailable("MCP probe failed. Check the stdio entry point and authorization contract.")
    return evaluate(policy, json.loads(result.output))
