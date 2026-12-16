from __future__ import absolute_import

from rpyyarv.rlib import elidable

GENERIC = 0


class KeyTable(object):

    def __init__(self):
        self.primary = []
        self.secondary = []


def make_key_selector(bound):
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
