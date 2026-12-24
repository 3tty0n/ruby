from __future__ import absolute_import

from rpyyarv.rlib import always_inline


def make_residency(own_impl, guest_of):
    def reside(kind, key, name, handle):
        token = own_impl(handle)
        if token == 0:
            return None
        return guest_of(kind, key, name, handle, token)

    class Residency(object):
        @staticmethod
        @always_inline
        def resident(target):
            return None if target is None else target.resident

    return reside, Residency
