from __future__ import absolute_import

from rpyyarv.rlib import always_inline, specialize, unrolling_iterable


def make_operator_dispatch(rows, steps_aside, send, miss, witness):
    table = unrolling_iterable(rows)

    @always_inline
    @specialize.arg(1, 2, 3, 4)
    def apply(frame, name, primitive, arity, guarded):
        c = frame.pop() if arity > 2 else 0
        b = frame.pop() if arity > 1 else 0
        a = frame.pop()
        v = miss
        if primitive is not None and not (guarded and steps_aside(frame, name)):
            collections = witness.collections() if witness.checking else 0
            if arity == 1:
                v = primitive(a)
            elif arity == 2:
                v = primitive(a, b)
            else:
                v = primitive(a, b, c)
            if witness.checking and not frame.gc_pushed and \
                    witness.collections() != collections:
                witness.violated('operator %d' % name,
                                 'collected under an unrooted frame')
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
