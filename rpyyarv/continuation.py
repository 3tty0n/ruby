"""Bounded green keys that give one loop a copy per dominant caller value.

A loop that runs a value supplied by its caller (a block, a callback, a
comparator) is compiled once per green key. If the key names only the
loop, every new caller value fails a guard inside it and the rest of the
iteration is compiled again as a bridge. A third green key separates the
callers instead. It must be a trace constant, keep a stable identity and
stay bounded per loop. This module only knows identities and counts. The
guest decides which loops own such a key, which identities describe the
caller value and when an identity counts as seen again.

GENERIC (0) is the key of every value outside the table. A key is a label
and never a proof. Compiled code still checks the value it runs, so a
stale or shared key costs a guard exit, never a wrong result.
"""
from __future__ import absolute_import

from rpyyarv.rlib import elidable

GENERIC = 0


class KeyTable(object):
    """The admitted (primary, secondary) identity pairs of one loop owner.

    Token i + 1 names entry i. Entries are only appended, so a token once
    handed out keeps naming the same pair for the life of the table.
    """

    def __init__(self):
        self.primary = []
        self.secondary = []


def make_key_selector(bound):
    """Bind a table policy at translation time.

    lookup(table, a, b) reports the pair's token or GENERIC; it never
    admits. admit(table, a, b) also gives an unknown pair the next token
    while fewer than bound pairs are admitted. Both are elidable: a pair's
    answer changes at most once, from GENERIC to its token, and only in
    admit. Call admit where admission is earned, typically while tracing
    on constants, which folds the call into the trace. At most bound + 1
    keys exist per table.
    """
    assert bound > 0

    @elidable
    def lookup(table, a, b):
        i = 0
        n = len(table.primary)
        while i < n:
            if table.primary[i] is a and table.secondary[i] is b:
                return i + 1
            i += 1
        return GENERIC

    @elidable
    def admit(table, a, b):
        found = lookup(table, a, b)
        if found != GENERIC or len(table.primary) >= bound:
            return found
        table.primary.append(a)
        table.secondary.append(b)
        return len(table.primary)

    return lookup, admit
