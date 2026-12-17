from __future__ import absolute_import

from rpyyarv.rlib import promote, unroll_safe


def make_arg_window(mark, count_of, is_mark):
    @unroll_safe
    def lend(frame, slot, base, width, words, start, count):
        if base < 0 or count < 0 or count > width:
            return False
        i = 0
        while i < count:
            frame.local_set(base + i, words[start + i])
            i += 1
        frame.local_set(slot, mark(count))
        return True

    def holds(word, base):
        return base >= 0 and is_mark(word)

    @unroll_safe
    def spread(frame, base, word, out):
        n = promote(count_of(word))
        i = 0
        while i < n:
            out.append(frame.local_get(base + i))
            i += 1
        return out

    return lend, holds, spread
