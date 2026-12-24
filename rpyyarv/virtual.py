from __future__ import absolute_import

from rpyyarv.rlib import always_inline, newlist_hint, unroll_safe


@always_inline
def short_slots(frame, start, count):
    assert start >= 0 and 0 <= count <= 3
    a = frame.slots[start] if count else 0
    b = frame.slots[start + 1] if count > 1 else 0
    c = frame.slots[start + 2] if count > 2 else 0
    return a, b, c


@unroll_safe
def copy_slots(frame, start, count):
    assert start >= 0
    items = newlist_hint(count)
    i = 0
    while i < count:
        items.append(frame.slots[start + i])
        i += 1
    return items


def make_stack_call(drop, call_vector, call_words=None):
    @always_inline
    def invoke(frame, recv, base, method, count, mode):
        if call_words is not None and count <= 3:
            a, b, c = short_slots(frame, base + 1, count)
            drop(frame, base)
            return call_words(recv, method, a, b, c, count, mode)
        args = copy_slots(frame, base + 1, count)
        drop(frame, base)
        return call_vector(recv, method, args, mode)
    return invoke
