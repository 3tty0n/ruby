from __future__ import absolute_import

from rpyyarv.rlib import always_inline, dont_look_inside


def make_crossing(cross, fault, sentinel, open_depth, close_depth):
    @dont_look_inside
    def _fault(name):
        return fault(name)

    @always_inline
    def call(name, *words):
        depth = open_depth()
        v = cross(*words)
        close_depth(depth)
        if v == sentinel:
            return _fault(name)
        return v
    return call
