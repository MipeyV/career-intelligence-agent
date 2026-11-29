"""Strict JSON decoding callbacks for untrusted provider output."""


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate response key")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError("non-finite JSON number")
