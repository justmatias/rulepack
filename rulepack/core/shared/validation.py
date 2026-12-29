from pydantic import ValidationError


def describe_validation_error(error: ValidationError) -> str:
    """Each failed field of `error` with its reason, as `path: reason`."""
    reasons = []
    for detail in error.errors(include_url=False):
        *parents, last = detail["loc"] or ("",)
        # pydantic reports a bad dictionary key as (..., key, "[key]").
        if last == "[key]":
            *parents, key = parents
            last = repr(key)
        path = ".".join(str(part) for part in (*parents, last))
        reasons.append(f"{path}: {detail['msg']}" if path else detail["msg"])
    return "; ".join(reasons)
