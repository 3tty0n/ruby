from __future__ import absolute_import

from rpyyarv.rlib import always_inline


def make_tail_callback(callback_of, call_guest, declined):
    @always_inline
    def finish(site, at, recv, arg, probed):
        if probed != declined:
            return probed
        callback = callback_of(recv)
        if callback is None:
            return declined
        return call_guest(callback, site, at, recv, arg)

    return finish
