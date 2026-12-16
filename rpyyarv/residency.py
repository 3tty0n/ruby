from __future__ import absolute_import

from rpyyarv.rlib import always_inline


class Resident(object):
    _immutable_fields_ = ['impl', 'open']

    def __init__(self, impl, open):
        self.impl = impl
        self.open = open


def make_residency(own_impl, guest_of, open_to):
    def reside(kind, key, name, qual, handle):
        token = own_impl(handle)
        if token == 0:
            return None
        impl = guest_of(kind, key, name, qual, handle, token)
        if impl is None:
            return None
        return Resident(impl, open_to(handle))

    class Residency(object):
        @staticmethod
        def own(handle):
            return own_impl(handle) != 0

        @staticmethod
        @always_inline
        def resident(target, explicit):
            if target is None:
                return None
            r = target.resident
            if r is None or (explicit and not r.open):
                return None
            return r.impl

    return reside, Residency
