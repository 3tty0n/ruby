from __future__ import absolute_import

from rpyyarv.rlib import always_inline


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
