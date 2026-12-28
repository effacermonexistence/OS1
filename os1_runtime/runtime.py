"""One route, one adoption decision, at most one baseline invocation."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from hashlib import sha256
from importlib.resources import files
import json
import re
from threading import Lock
from typing import Callable, Optional, Union

from . import _depth, solvers
from ._labels import build_messages, normalize_answer
from .prefix import retail

PROMPT = files("os1_runtime").joinpath("OS1.txt").read_text(encoding="utf-8")


@dataclass(frozen=True)
class Reply:
    text: str
    model: Optional[str] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None  # already part of output, if reported


Provider = Callable[[list[dict[str, str]]], Union[Reply, str]]


@dataclass(frozen=True)
class Result:
    answer: str
    receipt: dict


class NeedsBaseline(RuntimeError):
    """No admissible local answer, and no baseline adapter was supplied."""


def _fallback(messages, provider, baseline):
    if baseline is not None:
        reply = Reply(baseline)
        source = "supplied"
    elif provider is not None:
        raw = provider(messages)
        reply = Reply(raw) if isinstance(raw, str) else raw
        source = "adapter"
    else:
        raise NeedsBaseline("No verified candidate. Supply a baseline or connect a model.")
    if not isinstance(reply, Reply) or not isinstance(reply.text, str) or not reply.text.strip():
        raise ValueError("missing baseline answer")
    return Result(
        reply.text,
        dict(
            source=source,
            adapter_calls=int(source == "adapter"),
            model=reply.model,
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
            reasoning_tokens=reply.reasoning_tokens,
        ),
    )


def _local(text):
    return Result(
        text,
        dict(
            source="local",
            adapter_calls=0,
            model=None,
            input_tokens=0,
            output_tokens=0,
            reasoning_tokens=0,
        ),
    )


def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


class SemanticVerifier:
    """Recheck the proposed value against constraints bound to this input."""

    @staticmethod
    def check(candidate):
        s = candidate.answer
        return (
            isinstance(s, str)
            and 0 < len(s) <= 1024
            and s == s.strip()
            and s.isprintable()
            and candidate.check(s) is True
        )

    @staticmethod
    def carry(decision, prior, donor, labels):
        if decision["route"] != _depth.ROUTE_CERTIFIED or donor is None:
            return False
        raw, depth = donor
        label = decision["carried_answer"]
        # A normalized label embedded in extra prose is insufficient for re-use.
        return (
            0 < depth < len(prior) + 1
            and label in labels
            and raw.strip() == label
            and prior[-2:] == [label, label]
        )


class REVAS:
    """Evaluate candidates before invoking the lazy model fallback."""

    @staticmethod
    def adopt(accepted, local_value, fallback, route):
        if accepted:
            final = _local(local_value)
        else:
            final = fallback()
        receipt = {**route, "decision": "adopt" if accepted else "fallback", **final.receipt}
        return Result(final.answer, receipt)


class OS1:
    def __init__(
        self,
        provider: Provider | None = None,
        *,
        intent_provider: Provider | None = None,
        include_os1_prompt: bool = False,
    ):
        if type(include_os1_prompt) is not bool:
            raise TypeError("include_os1_prompt must be a boolean")
        self._include_os1_prompt = include_os1_prompt
        self.provider = provider
        self.intent_provider = provider if intent_provider is None else intent_provider

    def answer(
        self, question: str, *, family: str | None = None, baseline: str | None = None
    ) -> Result:
        """Single prompt, not an action runner. No model called on an accepted local solve."""
        if family is not None and not isinstance(family, str):
            raise ValueError("family must be a string")
        if not isinstance(question, str) or not question.strip():
            raise ValueError("empty question")
        key = solvers.route(question, family)
        route = dict(route=key, input_sha256=_digest(question), verifier=None, reason="unsupported")
        executor = solvers.EXECUTORS.get(key)
        accepted = False
        value = None
        if executor is not None:
            route["executor"] = executor.__name__
            route["reason"] = "unresolved_constraints"
            try:
                candidate = executor(question.strip())
                route["verifier"] = candidate.method
                accepted = SemanticVerifier.check(candidate)
                value = candidate.answer
                route["reason"] = "constraints_passed" if accepted else "verification_failed"
            except (
                ValueError,
                TypeError,
                KeyError,
                IndexError,
                ArithmeticError,
                RecursionError,
                SyntaxError,
                AttributeError,
                csv.Error,
            ):
                # Input beyond a supported grammar; never retry with a weaker checker.
                pass

        def fallback():
            # The host owns its existing system instructions and generation
            # settings. An abstention must not add a policy prompt by default.
            messages = [{"role": "user", "content": question}]
            if self._include_os1_prompt and baseline is None and self.provider is not None:
                messages.insert(0, {"role": "system", "content": PROMPT})
            return _fallback(messages, self.provider, baseline)

        return REVAS.adopt(accepted, value, fallback, route)

    def intent_session(self, *, estimator=None, labels=None):
        """A new single-intent session per customer case. Never general chat."""
        model = retail() if estimator is None else estimator
        inventory = tuple(model.labels if labels is None else labels)
        if hasattr(model, "labels") and inventory != tuple(model.labels):
            raise ValueError("estimator inventory mismatch")
        return IntentSession(inventory, model, self.intent_provider)


class IntentSession:
    def __init__(self, labels, estimator, provider):
        if (
            len(labels) < 2
            or len(set(labels)) != len(labels)
            or not all(isinstance(k, str) and re.fullmatch("[a-z][a-z0-9_]*", k) for k in labels)
        ):
            raise ValueError("need distinct lowercase inventory labels")
        self._labels = labels
        self._estimator = estimator
        self._provider = provider
        self._guard = Lock()
        self._params = dict(
            controller_id=_depth.CONTROLLER_ID,
            k_sat=5,
            tau=0.975,
            min_agreeing_rungs=2,
            labels_sha256=_digest(labels),
            lock_once_certified=True,
            fit_split="prefix_estimator",
        )
        self.reset()

    @property
    def labels(self):
        return self._labels

    def reset(self):
        with self._guard:
            self._turns = ()
            self._prior = []
            self._donor = None
            self._last = None

    def step(self, customer_turn: str, *, baseline: str | None = None) -> Result:
        if not isinstance(customer_turn, str) or not customer_turn.strip():
            raise ValueError("empty customer turn")
        with self._guard:
            turns = self._turns + (customer_turn,)
            top, conf = self._estimator(turns)
            if top not in self._labels:
                raise ValueError("prefix estimator returned unknown label")
            signals = dict(depth=len(turns), nb_top=top, nb_conf=conf)
            carry = self._prior[-1] if self._donor is not None else None
            plan = _depth.lock_route(self._params, signals, self._prior, carry)
            donor = (self._last, len(self._prior)) if plan["first_certification"] else self._donor
            accept = SemanticVerifier.carry(plan, self._prior, donor, self._labels)
            reason = plan["reason_code"]
            if not accept and plan["route"] == _depth.ROUTE_CERTIFIED:
                reason = "DONOR_NOT_EXACT"
            receipt = dict(
                route="abcd",
                executor="prefix_estimator",
                verifier="stable_inventory_and_depth",
                controller=_depth.CONTROLLER_ID,
                depth=len(turns),
                reason=reason,
                policy=_depth.ROUTE_CERTIFIED if accept else _depth.ROUTE_FALLBACK,
                input_sha256=_digest(turns),
                labels_sha256=self._params["labels_sha256"],
                donor_depth=donor[1] if accept else None,
                nb_conf=conf,
            )

            def fallback():
                return _fallback(build_messages(self._labels, turns), self._provider, baseline)

            result = REVAS.adopt(accept, donor[0] if accept else None, fallback, receipt)
            parsed = normalize_answer(result.answer, self._labels)
            # Commit only after an actual result. Never let prose count as an agreement.
            self._prior.append(parsed if result.answer.strip() == parsed else "INVALID")
            self._last = result.answer
            self._turns = turns
            self._donor = donor if accept else None
            return result
