from __future__ import absolute_import

from rpyyarv.rlib import always_inline
from rpyyarv.site_resolution import make_site_resolver


def make_host_entry(call_words, call_vector, call_code=None):
    class HostEntry(object):
        @staticmethod
        @always_inline
        def call_words(recv, target, a, b, c, count, mode):
            if call_code is not None:
                code = target.code
                if code is not None and code.takes(count, mode):
                    return call_code(recv, target.key, target.name,
                                     target.handle, code, a, b, c, count,
                                     mode)
            return call_words(recv, target.key, target.name, target.handle,
                              a, b, c, count, mode)

        @staticmethod
        @always_inline
        def call_vector(recv, target, args, mode):
            return call_vector(recv, target.key, target.name, target.handle,
                               args, mode)

    return HostEntry


def make_callee_cache(resolve, call_words, call_vector, retain=None,
                      code_of=None, call_code=None):
    def _resolve(kind, key, name, qual):
        return resolve(key, name)

    def _retain(kind, handle):
        if retain is not None:
            retain(handle)

    sites = make_site_resolver(_resolve, _retain, None, code_of)
    entry = make_host_entry(call_words, call_vector, call_code)

    class CalleeCache(object):
        @staticmethod
        @always_inline
        def find(key, name, e1, e2, e3):
            return sites.find(0, key, name, 0, e1, e2, e3)

        call_words = staticmethod(entry.call_words)
        call_vector = staticmethod(entry.call_vector)

        @staticmethod
        def forget(name, only=0):
            sites.forget(name, only)

        @staticmethod
        def clear():
            sites.clear()

        @staticmethod
        def forget_keys(dead):
            sites.forget_keys(dead)

        @staticmethod
        def size():
            return sites.size()

    return CalleeCache
