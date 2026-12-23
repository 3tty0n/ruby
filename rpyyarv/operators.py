from __future__ import absolute_import

from rpyyarv.host_effects import COLLECTIONS, seen, witness
from rpyyarv.rlib import always_inline, specialize, unrolling_iterable


def make_operator_dispatch(rows, steps_aside, send, miss):
    table = unrolling_iterable(rows)

    @always_inline
    @specialize.arg(1, 2, 3, 4)
    def apply(frame, name, primitive, arity, guarded):
        c = frame.pop() if arity > 2 else 0
        b = frame.pop() if arity > 1 else 0
        a = frame.pop()
        v = miss
        if primitive is not None and not (guarded and steps_aside(frame, name)):
            collections = seen(COLLECTIONS) if witness.checking else 0
            if arity == 1:
                v = primitive(a)
            elif arity == 2:
                v = primitive(a, b)
            else:
                v = primitive(a, b, c)
            if witness.checking and not frame.gc_pushed:
                witness.verify_unrooted(name, collections)
        if v != miss:
            frame.push(v)
            return
        frame.push(a)
        if arity > 1:
            frame.push(b)
        if arity > 2:
            frame.push(c)
        frame.push(send(frame, name, arity - 1))

    @always_inline
    def run(frame, opcode):
        for code, name, primitive, arity, guarded in table:
            if opcode == code:
                apply(frame, name, primitive, arity, guarded)
                return True
        return False

    return run


def make_name_table(rows, miss):
    last = []
    for i in range(len(rows)):
        later = [r for r in rows[i + 1:] if r[0] == rows[i][0]]
        last.append(rows[i] + (len(later) == 0,))
    table = unrolling_iterable(last)

    def answer(recv, arg, name):
        for row_name, primitive, takes_name, final in table:
            if name == row_name:
                if takes_name:
                    v = primitive(recv, arg, name)
                else:
                    v = primitive(recv, arg)
                if final or v != miss:
                    return v
        return miss

    return answer
