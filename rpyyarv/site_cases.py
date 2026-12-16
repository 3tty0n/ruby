from __future__ import absolute_import

from rpyyarv.rlib import always_inline, unrolling_iterable

ANY = -1
ANSWER = 0
TAKE = 1
OPERANDS = 0
CONTEXT = 1


class Case(object):
    def __init__(self, name, answer, argc=ANY, atleast=ANY, needs=(),
                 test=None, owner=None, then=None, kind=ANSWER, sure=False,
                 reads=OPERANDS, named=False, upto=ANY):
        assert kind == ANSWER or kind == TAKE
        assert reads == OPERANDS or reads == CONTEXT
        assert reads == CONTEXT or 0 <= argc <= 3
        self.name = name
        self.answer = answer
        self.argc = argc
        self.atleast = atleast
        self.needs = list(needs)
        self.test = test
        self.owner = owner
        self.then = then
        self.kind = kind
        self.sure = sure
        self.reads = reads
        self.named = named
        self.upto = upto


class Group(object):
    def __init__(self, needs, cases, argc=ANY, atmost=ANY):
        self.needs = list(needs)
        self.cases = list(cases)
        self.argc = argc
        self.atmost = atmost


def make_case_table(cases, miss, holds, owned, operand, answered,
                    declines=None):

    def _needs(codes):
        needs = unrolling_iterable(codes)

        @always_inline
        def all_hold(ctx):
            for code in needs:
                if not holds(code, ctx):
                    return False
            return True
        return all_hold

    def _row(c, final):
        name, answer, argc, atleast = c.name, c.answer, c.argc, c.atleast
        test, owner, upto, named = c.test, c.owner, c.upto, c.named
        then = c.then
        reads = c.reads
        all_hold = _needs(c.needs)

        @always_inline
        def shape(n, k):
            if name != ANY and n != name:
                return False
            if argc != ANY and k != argc:
                return False
            if atleast != ANY and k < atleast:
                return False
            return True

        @always_inline
        def valid(site, frame, recv_at, ctx):
            if upto != ANY and declines is not None and \
                    declines(site, upto, ctx):
                return False
            if not all_hold(ctx):
                return False
            if test is not None and not test(frame, recv_at, ctx):
                return False
            if owner is not None and not owned(name, owner, ctx):
                return False
            if then is not None and not then(frame, recv_at, ctx):
                return False
            return True

        @always_inline
        def compute(n, frame, recv_at, ctx):
            if reads == CONTEXT:
                return answer(frame, recv_at, ctx, n)
            recv = operand(frame, recv_at, 0, ctx)
            if argc == 0:
                return answer(recv, n) if named else answer(recv)
            a = operand(frame, recv_at, 1, ctx)
            if argc == 1:
                return answer(recv, a, n) if named else answer(recv, a)
            b = operand(frame, recv_at, 2, ctx)
            if argc == 2:
                return answer(recv, a, b, n) if named else answer(recv, a, b)
            return answer(recv, a, b, operand(frame, recv_at, 3, ctx))

        return (shape, valid, compute, c.kind == ANSWER, c.sure, final)

    def _group(g):
        rows = []
        for i in range(len(g.cases)):
            c = g.cases[i]
            final = c.name != ANY and not [
                d for d in g.cases[i + 1:]
                if d.name == c.name and d.argc == c.argc]
            rows.append(_row(c, final))
        inner = unrolling_iterable(rows)
        gate = _needs(g.needs)
        gargc, gatmost = g.argc, g.atmost

        @always_inline
        def try_group(n, k, site, frame, recv_at, ctx):
            if gargc != ANY and k != gargc:
                return miss
            if gatmost != ANY and k > gatmost:
                return miss
            if not gate(ctx):
                return miss
            done = False
            for shape, valid, compute, answers, sure, final in inner:
                if not done and shape(n, k):
                    if valid(site, frame, recv_at, ctx):
                        v = compute(n, frame, recv_at, ctx)
                        if sure or v != miss:
                            if answers:
                                return answered(frame, recv_at, v, ctx)
                            return v
                    done = final
            return miss
        return try_group

    entries = []
    for c in cases:
        if isinstance(c, Group):
            entries.append((_group(c), None))
        else:
            entries.append((None, _row(c, False)))
    table = unrolling_iterable(entries)

    @always_inline
    def run(name, argc, site, frame, recv_at, ctx):
        for try_group, row in table:
            if try_group is not None:
                v = try_group(name, argc, site, frame, recv_at, ctx)
                if v != miss:
                    return v
            else:
                shape, valid, compute, answers, sure, final = row
                if shape(name, argc) and valid(site, frame, recv_at, ctx):
                    v = compute(name, frame, recv_at, ctx)
                    if sure or v != miss:
                        if answers:
                            return answered(frame, recv_at, v, ctx)
                        return v
        return miss

    return run
