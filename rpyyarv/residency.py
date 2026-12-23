from __future__ import absolute_import

from rpyyarv.rlib import always_inline


def make_residency(own_impl, guest_of):
    def reside(kind, key, name, qual, handle):
        token = own_impl(handle)
        if token == 0:
            return None
        return guest_of(kind, key, name, qual, handle, token)

    class Residency(object):
        @staticmethod
        def own(handle):
            return own_impl(handle) != 0

        @staticmethod
        @always_inline
        def resident(target):
            return None if target is None else target.resident

    return reside, Residency
