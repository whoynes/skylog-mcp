"""Roman WFI Tools visit parser, MIT. See LICENSE.txt."""

import re

# Roman visit_id = PPPPPCCAAASSSOOOVVV (19 digits)
#   PPPPP program (5)   CC execution plan (2)   AAA pass (3)
#   SSS segment (3)     OOO observation (3)     VVV visit (3)
_VISIT_ID_RE = re.compile(
    r"^(?P<program>\d{5})(?P<execution_plan>\d{2})(?P<pass_>\d{3})"
    r"(?P<segment>\d{3})(?P<observation>\d{3})(?P<visit>\d{3})$"
)


def parse_visit_id(visit_id):
    """Split a 19-digit Roman visit_id into its six numeric components.

    Returns a dict: program, execution_plan, pass, segment, observation, visit
    (all ints). Raises ValueError on a malformed input.
    """
    m = _VISIT_ID_RE.match(str(visit_id))
    if not m:
        raise ValueError(
            f"visit_id {visit_id!r} is not 19 digits (PPPPPCCAAASSSOOOVVV)"
        )
    d = m.groupdict()
    # 'pass' is a Python keyword — normalize to 'pass' in the returned dict
    # (callers can `d['pass']`), but the regex uses 'pass_'.
    d["pass"] = d.pop("pass_")
    return {k: int(v) for k, v in d.items()}
