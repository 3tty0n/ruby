from __future__ import print_function

from rpyyarv.leaf_callee import (LEAF_ARG, LEAF_CONST, LEAF_GET, LEAF_MEMO,
                                 LEAF_NONE, LEAF_SELF, LEAF_SET, LeafOps,
                                 make_leaf_callee, make_leaf_classifier)
from rpyyarv.rlib import JitDriver, promote, unroll_safe

NIL, CONST, SELF, LOCAL, GET, SET, DUP, BRANCH, POP, LEAVE, ADD = range(11)
WIDTH = [0, 1, 0, 1, 1, 1, 0, 1, 0, 0, 0]
V_NIL = 0
MISSING = -99


class Obj(object):
    def __init__(self, frozen=False):
        self.ivars = [V_NIL] * 4
        self.frozen = frozen
        self.writes = 0


class Ready(object):
    _immutable_fields_ = ['on?']

    def __init__(self):
        self.on = True
        self.objs = []


ready_flag = Ready()


def handle(obj):
    ready_flag.objs.append(obj)
    return len(ready_flag.objs) - 1


def obj_of(recv):
    return ready_flag.objs[recv]


def get(recv, i):
    return obj_of(recv).ivars[i]


def put(recv, i, v):
    o = obj_of(recv)
    if o.frozen:
        raise ValueError
    o.writes += 1
    o.ivars[i] = v


def settable(recv):
    return not obj_of(recv).frozen


def ready(recv):
    return ready_flag.on


def truthy(v):
    return v != V_NIL


classify = make_leaf_classifier(LeafOps(NIL, CONST, SELF, LOCAL, GET, SET,
                                        DUP, BRANCH, LEAVE))
admits, answer, holds = make_leaf_callee(V_NIL, ready, get, settable, put,
                                        truthy)


def leaf_call(kind, operand, consts, recv, arg):
    if not admits(kind, recv):
        return MISSING
    v = answer(kind, operand, consts, recv, arg)
    if not holds(kind, v):
        return MISSING
    return v


class Method(object):
    _immutable_fields_ = ['code[*]', 'consts[*]', 'nparams', 'kind',
                          'operand']

    def __init__(self, code, consts, nparams):
        self.code = code
        self.consts = consts
        self.nparams = nparams
        self.kind, self.operand = classify(code, nparams)


@unroll_safe
def run(m, recv, arg):
    code = m.code
    stack = [0] * 8
    sp = 0
    pc = 0
    while True:
        op = code[pc]
        if op == NIL:
            stack[sp] = V_NIL
            sp += 1
        elif op == CONST:
            stack[sp] = m.consts[code[pc + 1]]
            sp += 1
        elif op == SELF:
            stack[sp] = recv
            sp += 1
        elif op == LOCAL:
            stack[sp] = arg
            sp += 1
        elif op == GET:
            stack[sp] = get(recv, code[pc + 1])
            sp += 1
        elif op == SET:
            sp -= 1
            put(recv, code[pc + 1], stack[sp])
        elif op == DUP:
            stack[sp] = stack[sp - 1]
            sp += 1
        elif op == POP:
            sp -= 1
        elif op == ADD:
            stack[sp - 2] = stack[sp - 2] + stack[sp - 1]
            sp -= 1
        elif op == BRANCH:
            sp -= 1
            if truthy(stack[sp]):
                pc = code[pc + 1]
                continue
        elif op == LEAVE:
            return stack[sp - 1]
        pc += 1 + WIDTH[op]


def call(m, recv, arg, leaf):
    if leaf and m.kind != LEAF_NONE:
        v = leaf_call(m.kind, m.operand, m.consts, recv, arg)
        if v != MISSING:
            return v
    return run(m, recv, arg)


def methods():
    return [
        Method([NIL, LEAVE], [], 0),
        Method([CONST, 0, LEAVE], [7], 0),
        Method([LOCAL, 0, LEAVE], [], 1),
        Method([GET, 1, LEAVE], [], 0),
        Method([LOCAL, 0, DUP, SET, 1, LEAVE], [], 1),
        Method([GET, 2, DUP, BRANCH, 11, POP, CONST, 0, DUP, SET, 2, LEAVE],
               [5], 0),
        Method([GET, 1, LOCAL, 0, ADD, LEAVE], [], 1),
        Method([LOCAL, 0, LEAVE], [], 0),
        Method([GET, 2, DUP, BRANCH, 8, POP, CONST, 0, LEAVE, LEAVE], [5], 0),
        Method([SELF, LEAVE], [], 0),
    ]


KINDS = [LEAF_CONST, LEAF_CONST, LEAF_ARG, LEAF_GET, LEAF_SET, LEAF_MEMO,
         LEAF_NONE, LEAF_NONE, LEAF_NONE, LEAF_SELF]


def check():
    ms = methods()
    for i in range(len(ms)):
        if ms[i].kind != KINDS[i]:
            print('kind', i, ms[i].kind, KINDS[i])
            return False
    for i in range(len(ms)):
        oa = Obj()
        ob = Obj()
        oa.ivars[1] = ob.ivars[1] = 3
        a = handle(oa)
        b = handle(ob)
        for arg in [0, 4, 9]:
            va = call(ms[i], a, arg, True)
            vb = call(ms[i], b, arg, False)
            if ms[i].kind == LEAF_SELF:
                va -= a
                vb -= b
            if va != vb:
                print('answer', i, arg)
                return False
            if oa.ivars != ob.ivars:
                print('ivars', i, arg)
                return False
    frozen = Obj(True)
    if leaf_call(LEAF_SET, 1, [], handle(frozen), 4) != MISSING or \
            frozen.writes != 0:
        return False
    fresh = Obj()
    if leaf_call(LEAF_MEMO, 2, [], handle(fresh), 0) != MISSING or \
            fresh.writes != 0:
        return False
    ready_flag.on = False
    if leaf_call(LEAF_CONST, 0, [7], 0, 0) != MISSING:
        return False
    ready_flag.on = True
    return True


driver = JitDriver(greens=['leaf'], reds=['i', 'n', 's', 'obj', 'ms',
                                          'target'])


def loop(leaf, n):
    ms = methods()
    target = Obj()
    obj = handle(target)
    s = 0
    i = 0
    while i < n:
        driver.jit_merge_point(leaf=leaf, i=i, n=n, s=s, obj=obj, ms=ms,
                               target=target)
        j = 0
        while j < 6:
            m = promote(ms[j])
            s += call(m, obj, i, leaf)
            j += 1
        if i % 2 == 0:
            target.ivars[2] = V_NIL
        i += 1
    return s


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.resoperation import rop
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    def ops(leaf):
        r = Test().meta_interp(loop, [leaf, 60])
        assert r == loop(leaf, 60), r
        n = 0
        heavy = 0
        for l in get_stats().get_all_loops():
            for op in l.operations:
                n += 1
                num = op.getopnum()
                if rop.is_call(num) or rop.is_malloc(num):
                    heavy += 1
        return n, heavy

    framed, framed_heavy = ops(False)
    leaf, leaf_heavy = ops(True)
    print('loop operations: framed %d (%d calls or allocations), '
          'leaf %d (%d)' % (framed, framed_heavy, leaf, leaf_heavy))
    assert leaf_heavy == 0, leaf_heavy


def entry_point(argv):
    if not check():
        print('leaf callee check failed')
        return 1
    print('leaf callee ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
