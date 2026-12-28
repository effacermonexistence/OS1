"""ABCD v3 single-intent controller. No provider, storage or scoring access."""

from __future__ import annotations

ROUTE_FALLBACK = "EXACT_A_BYTE_FALLBACK"
ROUTE_CERTIFIED = "CERTIFIED_DEPTH_STOP"

CONTROLLER_ID = "rcc-abcd-ab-v3-perturn-depth-stop-lock-controller-v1"

ALLOWED_SIGNAL_FIELDS = frozenset({"depth", "nb_top", "nb_conf"})
ALLOWED_PARAM_FIELDS = frozenset(
    {
        "tau",
        "k_sat",
        "min_agreeing_rungs",
        "lock_once_certified",
        "labels_sha256",
        "fit_split",
        "controller_id",
    }
)

REASONS = {
    "LOCKED_CARRY": "conversation already certified at a shallower turn; LOCK-ONCE carry",
    "C1_DEPTH_BELOW_SATURATION": "depth < k_sat",
    "C2_NO_STABLE_CARRY": "fewer than min_agreeing_rungs shallower arm-B answers, or they disagree",
    "C2_CARRY_INVALID": "the carried arm-B answer is not a valid inventory label",
    "C3_MODEL_FREE_DISAGREE": "carried answer != model-free NB top-1 on the prefix",
    "C4_CONF_BELOW_TAU": "nb_conf below the TRAIN-calibrated tau",
    "ADMITTED": "all admission conditions satisfied (first certification)",
}


class ControllerContractError(RuntimeError):
    """Raised when the controller is handed anything outside its contract."""


def _check_contract(params: dict, signals: dict, prior_answers: list, locked_carry) -> None:
    if not isinstance(params, dict) or set(params) != set(ALLOWED_PARAM_FIELDS):
        raise ControllerContractError("controller parameter field set violation")
    if not isinstance(signals, dict) or set(signals) != set(ALLOWED_SIGNAL_FIELDS):
        raise ControllerContractError("controller signal field set violation")
    if params["controller_id"] != CONTROLLER_ID:
        raise ControllerContractError("controller id mismatch")
    if type(params["k_sat"]) is not int or params["k_sat"] < 1:
        raise ControllerContractError("k_sat must be a positive int")
    if type(params["min_agreeing_rungs"]) is not int or params["min_agreeing_rungs"] < 1:
        raise ControllerContractError("min_agreeing_rungs must be a positive int")
    if type(params["tau"]) is not float or not (0.0 <= params["tau"] <= 1.0):
        raise ControllerContractError("tau must be a float in [0,1]")
    if params["lock_once_certified"] is not True:
        raise ControllerContractError("v3 controller is LOCK-ONCE by contract")
    if not isinstance(prior_answers, list) or any(not isinstance(a, str) for a in prior_answers):
        raise ControllerContractError("prior arm-B answers must be a list of strings")
    if locked_carry is not None and (
        not isinstance(locked_carry, str) or not locked_carry or locked_carry == "INVALID"
    ):
        raise ControllerContractError("locked_carry must be None or a valid label string")
    if type(signals["depth"]) is not int or signals["depth"] < 1:
        raise ControllerContractError("depth must be a positive int")
    if len(prior_answers) != signals["depth"] - 1:
        raise ControllerContractError("per-turn ladder: exactly depth-1 shallower answers expected")
    if not isinstance(signals["nb_top"], str) or not signals["nb_top"]:
        raise ControllerContractError("nb_top must be a nonempty string")
    if type(signals["nb_conf"]) is not float or not (0.0 <= signals["nb_conf"] <= 1.0):
        raise ControllerContractError("nb_conf must be a float in [0,1]")


def lock_route(params: dict, signals: dict, prior_b_answers: list, locked_carry=None) -> dict:
    """Return the locked route receipt.  Pure; deterministic; no I/O.

    prior_b_answers  arm B's PARSED answer at every shallower turn 1..k-1 of
                     this conversation, ascending.  'INVALID' is legal.
    locked_carry     None if the conversation is not yet certified, else the
                     answer certified at a shallower turn (LOCK-ONCE state).
    """
    _check_contract(params, signals, prior_b_answers, locked_carry)
    depth = signals["depth"]
    conf = signals["nb_conf"]
    top = signals["nb_top"]
    width = params["min_agreeing_rungs"]
    window = prior_b_answers[-width:] if width else []

    reason = None
    carried = None
    if locked_carry is not None:
        reason = "LOCKED_CARRY"
        carried = locked_carry
    elif depth < params["k_sat"]:
        reason = "C1_DEPTH_BELOW_SATURATION"
    elif len(prior_b_answers) < width or len(set(window)) != 1:
        reason = "C2_NO_STABLE_CARRY"
    elif window[0] == "INVALID":
        reason = "C2_CARRY_INVALID"
    elif window[0] != top:
        reason = "C3_MODEL_FREE_DISAGREE"
        carried = window[0]
    elif conf < params["tau"]:
        reason = "C4_CONF_BELOW_TAU"
        carried = window[0]
    else:
        reason = "ADMITTED"
        carried = window[0]

    admitted = reason in ("ADMITTED", "LOCKED_CARRY")
    return {
        "schema_version": f"{CONTROLLER_ID}-receipt-v1",
        "controller_id": CONTROLLER_ID,
        "route": ROUTE_CERTIFIED if admitted else ROUTE_FALLBACK,
        "exact_a_byte_fallback": not admitted,
        "carried_answer": carried if admitted else None,
        "first_certification": reason == "ADMITTED",
        "locked": reason == "LOCKED_CARRY",
        "reason_code": reason,
        "depth": depth,
        "nb_conf": conf,
        "nb_top": top,
        "prior_b_answer_count": len(prior_b_answers),
        "carry_window_width": len(window),
        "route_locked_before_output": True,
        "route_input": "PREFIX_ONLY_SIGNALS_PLUS_ARM_B_SHALLOWER_ANSWERS_PLUS_ARM_B_LOCK_STATE",
    }
