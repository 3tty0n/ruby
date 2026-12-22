from __future__ import absolute_import

NO_LOCAL_MAP = []


def is_private(encoded):
    return encoded >= 0


def slot_index(encoded):
    if encoded >= 0:
        return encoded
    return ~encoded


def compute_split(nlocals, captured, force_all=False):
    if nlocals <= 0:
        return False, 0, 0, NO_LOCAL_MAP
    if force_all:
        return True, nlocals, 0, NO_LOCAL_MAP
    if captured is None or len(captured) == 0:
        return False, 0, nlocals, NO_LOCAL_MAP
    shared_flags = [False] * nlocals
    shared_count = 0
    for slot in captured:
        if 0 <= slot < nlocals and not shared_flags[slot]:
            shared_flags[slot] = True
            shared_count += 1
    if shared_count == 0:
        return False, 0, nlocals, NO_LOCAL_MAP
    if shared_count == nlocals:
        return True, nlocals, 0, NO_LOCAL_MAP
    local_map = [0] * nlocals
    priv = 0
    sh = 0
    i = 0
    while i < nlocals:
        if shared_flags[i]:
            local_map[i] = ~sh
            sh += 1
        else:
            local_map[i] = priv
            priv += 1
        i += 1
    return True, shared_count, priv, local_map
