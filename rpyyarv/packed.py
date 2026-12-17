from __future__ import absolute_import

from rpyyarv.rlib import always_inline


def make_packed_binding(pack_many, count_word, sequence_length, sequence_at,
                        nil, get_local, set_local):
    @always_inline
    def bind(frame, args):
        n = len(args)
        if n == 1:
            set_local(frame, 0, args[0])
        elif n == 0:
            set_local(frame, 0, nil)
        else:
            set_local(frame, 0, pack_many(args))
        set_local(frame, 1, count_word(n))

    def repack(frame):
        seq = get_local(frame, 0)
        n = sequence_length(seq)
        if n == 1:
            set_local(frame, 0, sequence_at(seq, 0))
        elif n == 0:
            set_local(frame, 0, nil)
        set_local(frame, 1, count_word(n))

    return bind, repack
