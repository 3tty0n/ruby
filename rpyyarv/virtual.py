"""Trace-local sequences of machine words, independent of the guest language.

The factory runs at translation time. A descriptor borrows slots from the
current frame or a constant template. Neither the slots nor an interior
pointer are retained. The caller consumes it once before changing the source.
"""
from __future__ import absolute_import

from rpyyarv.rlib import unroll_safe


@unroll_safe
def copy_slots(frame, start, count):
    assert start >= 0
    items = [0] * count
    i = 0
    while i < count:
        items[i] = frame.slots[start + i]
        i += 1
    return items


def make_virtual_sequence(storage):
    """Bind new, resurrect, length and at statically, outside the trace."""
    class VirtualSequence(object):
        _immutable_fields_ = ['start', 'count', 'template']

        def __init__(self, start, count, template):
            self.start = start
            self.count = count
            self.template = template

        @staticmethod
        def from_stack(start, count):
            assert start >= 0 and count >= 0
            return VirtualSequence(start, count, 0)

        @staticmethod
        def from_template(template):
            return VirtualSequence(-1, storage.length(template), template)

        @unroll_safe
        def at(self, frame, index):
            """Caller has normalized and checked the guest index."""
            if self.start < 0:
                return storage.at(self.template, index)
            # A dynamic virtualizable index can force the whole frame.
            start = self.start
            assert start >= 0
            i = 0
            while i < self.count:
                if i == index:
                    return frame.slots[start + i]
                i += 1
            raise AssertionError("index outside borrowed slots")

        def materialize(self, frame):
            if self.start < 0:
                return storage.resurrect(self.template)
            return storage.new(copy_slots(frame, self.start, self.count))

    return VirtualSequence
