from __future__ import print_function

try:
    from rpython.rlib.jit import virtual_ref, virtual_ref_finish, vref_None
except ImportError:
    class _VRef(object):
        def __init__(self, obj):
            self._obj = obj

        def __call__(self):
            return self._obj

    vref_None = _VRef(None)

    def virtual_ref(obj):
        return _VRef(obj)

    def virtual_ref_finish(ref, obj):
        ref._obj = obj

from rpyyarv.frame_elision import (FRAME_GUARDED_PURE, FRAME_NORMAL,
                                   FRAME_PURE, FrameElisionOps,
                                   make_frame_elision_classifier,
                                   make_frame_elision_guard)
from rpyyarv.rlib import JitDriver, hint, promote, unroll_safe

(NOP, PUTNIL, PUTSELF, PUTOBJECT, GETLOCAL, SETLOCAL, DUP, POP, SWAP,
 TOPN, SETN, DUPN, ADJUSTSTACK, OPT_REVERSE, JUMP, BRANCHIF, BRANCHUNLESS,
 BRANCHNIL, LEAVE, CHECKKEYWORD, GETIVAR, DEFINEDIVAR, OPT_NIL_P, OPT_NOT,
 OPT_EQ, OPT_NEQ, OPT_LT, OPT_LE, OPT_GT, OPT_GE, SEND, SETIVAR) = range(32)

WIDTH = [0, 0, 0, 1, 1, 1, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 2, 1, 2,
         0, 0, 0, 0, 0, 0, 0, 0, 1, 1]

LOCAL_SLOT_MASK = (1 << 20) - 1

classify = make_frame_elision_classifier(FrameElisionOps(
    NOP, PUTNIL, PUTSELF, PUTOBJECT, GETLOCAL, SETLOCAL, LOCAL_SLOT_MASK,
    DUP, POP, SWAP, TOPN, SETN, DUPN, ADJUSTSTACK, OPT_REVERSE, JUMP,
    BRANCHIF, BRANCHUNLESS, BRANCHNIL, LEAVE, CHECKKEYWORD, GETIVAR,
    DEFINEDIVAR, OPT_NIL_P, OPT_NOT, OPT_EQ, OPT_NEQ, OPT_LT, OPT_LE,
    OPT_GT, OPT_GE, WIDTH))


class Roots(object):
    def __init__(self):
        self.top = vref_None
        self.pushes = 0
        self.seen_top_in_send = 0


roots = Roots()


class Ready(object):
    _immutable_fields_ = ['on?']

    def __init__(self):
        self.on = True


ready_state = Ready()


def _ready():
    return ready_state.on


can_elide = make_frame_elision_guard(_ready)


class Frame(object):
    _virtualizable_ = ['sp', 'slots[*]']

    def __init__(self, self_val, arg):
        self = hint(self, access_directly=True, fresh_virtualizable=True)
        self.slots = [0] * 8
        self.sp = 0
        self.self_val = self_val
        self.arg = arg
        self.gc_pushed = False
        self.f_backref = vref_None


def push_root(frame):
    frame.f_backref = roots.top
    frame.gc_pushed = True
    ref = virtual_ref(frame)
    roots.top = ref
    roots.pushes += 1
    return ref


def pop_root(frame, ref):
    roots.top = frame.f_backref
    frame.f_backref = vref_None
    frame.gc_pushed = False
    virtual_ref_finish(ref, frame)


class Method(object):
    _immutable_fields_ = ['code[*]', 'consts[*]', 'kind']

    def __init__(self, code, consts):
        self.code = code
        self.consts = consts
        self.kind = classify(code)


@unroll_safe
def run_body(m, frame):
    code = m.code
    pc = 0
    while True:
        op = code[pc]
        if op == PUTOBJECT:
            sp = frame.sp
            assert sp >= 0
            frame.slots[sp] = m.consts[code[pc + 1]]
            frame.sp = sp + 1
        elif op == GETLOCAL:
            sp = frame.sp
            assert sp >= 0
            frame.slots[sp] = frame.arg
            frame.sp = sp + 1
        elif op == OPT_EQ:
            s1 = frame.sp - 1
            s2 = frame.sp - 2
            assert s1 >= 0 and s2 >= 0
            b = frame.slots[s1]
            a = frame.slots[s2]
            frame.sp = s1
            if a >= 0 and b >= 0:
                frame.slots[s2] = 1 if a == b else 0
            else:
                if not frame.gc_pushed:
                    ref = push_root(frame)
                    try:
                        roots.seen_top_in_send = 1 if roots.top() is frame else -1
                        frame.slots[s2] = 1 if a == b else 0
                    finally:
                        pop_root(frame, ref)
                else:
                    roots.seen_top_in_send = 1 if roots.top() is frame else -1
                    frame.slots[s2] = 1 if a == b else 0
        elif op == SEND:
            sp = frame.sp
            assert sp >= 0
            roots.seen_top_in_send = 1 if roots.top() is frame else -1
            frame.slots[sp] = frame.arg
            frame.sp = sp + 1
        elif op == LEAVE:
            s1 = frame.sp - 1
            assert s1 >= 0
            return frame.slots[s1]
        pc += 1 + WIDTH[op]


def execute(m, frame, allow_elide):
    if allow_elide and can_elide(m.kind):
        return run_body(m, frame)
    ref = push_root(frame)
    try:
        return run_body(m, frame)
    finally:
        pop_root(frame, ref)


def check():
    cases = [
        ([NOP, PUTNIL, LEAVE], FRAME_PURE),
        ([PUTSELF, LEAVE], FRAME_PURE),
        ([GETLOCAL, 0, SETLOCAL, 1, GETLOCAL, 1, LEAVE], FRAME_PURE),
        ([GETLOCAL, (1 << 20) | 0, LEAVE], FRAME_NORMAL),
        ([SETLOCAL, (1 << 20) | 0, LEAVE], FRAME_NORMAL),
        ([GETIVAR, 0, LEAVE], FRAME_PURE),
        ([DEFINEDIVAR, 0, 1, LEAVE], FRAME_PURE),
        ([CHECKKEYWORD, 0, 1, LEAVE], FRAME_PURE),
        ([GETLOCAL, 0, OPT_NIL_P, LEAVE], FRAME_GUARDED_PURE),
        ([GETLOCAL, 0, OPT_NOT, LEAVE], FRAME_GUARDED_PURE),
        ([GETLOCAL, 0, PUTOBJECT, 0, OPT_EQ, LEAVE], FRAME_GUARDED_PURE),
        ([GETLOCAL, 0, PUTOBJECT, 0, OPT_NEQ, LEAVE], FRAME_GUARDED_PURE),
        ([GETLOCAL, 0, PUTOBJECT, 0, OPT_LT, LEAVE], FRAME_GUARDED_PURE),
        ([GETLOCAL, 0, PUTOBJECT, 0, OPT_LE, LEAVE], FRAME_GUARDED_PURE),
        ([GETLOCAL, 0, PUTOBJECT, 0, OPT_GT, LEAVE], FRAME_GUARDED_PURE),
        ([GETLOCAL, 0, PUTOBJECT, 0, OPT_GE, LEAVE], FRAME_GUARDED_PURE),
        ([GETLOCAL, 0, SETIVAR, 0, LEAVE], FRAME_NORMAL),
        ([SEND, 0, LEAVE], FRAME_NORMAL),
        ([GETLOCAL], FRAME_NORMAL),
        ([999, LEAVE], FRAME_NORMAL),
    ]
    for i, (code, want) in enumerate(cases):
        got = classify(code)
        if got != want:
            print('classify mismatch', i, got, want)
            return False

    pure_m = Method([GETLOCAL, 0, LEAVE], [])
    guarded_m = Method([GETLOCAL, 0, PUTOBJECT, 0, OPT_EQ, LEAVE], [5])
    send_m = Method([SEND, 0, LEAVE], [])

    roots.pushes = 0
    if execute(pure_m, Frame(0, 7), True) != 7 or roots.pushes != 0:
        print('pure elide failed')
        return False
    if roots.top() is not None:
        print('pure left root')
        return False

    roots.pushes = 0
    roots.seen_top_in_send = 0
    if execute(guarded_m, Frame(0, 5), True) != 1 or roots.pushes != 0:
        print('guarded fast elide failed')
        return False

    roots.pushes = 0
    roots.seen_top_in_send = 0
    if execute(guarded_m, Frame(0, -1), True) != 0 or roots.pushes != 1:
        print('guarded slow push failed')
        return False
    if roots.seen_top_in_send != 1 or roots.top() is not None:
        print('guarded slow root state wrong')
        return False

    roots.pushes = 0
    roots.seen_top_in_send = 0
    if execute(send_m, Frame(0, 9), True) != 9 or roots.pushes != 1:
        print('normal push failed')
        return False
    if roots.seen_top_in_send != 1 or roots.top() is not None:
        print('normal root state wrong')
        return False

    return True


jitdriver = JitDriver(greens=['elide', 'which'], reds=['i', 'n', 's', 'frame'],
                      virtualizables=['frame'])

METHODS = [
    Method([GETLOCAL, 0, LEAVE], []),
    Method([GETLOCAL, 0, PUTOBJECT, 0, OPT_EQ, LEAVE], [5]),
]


def loop(elide, which, n):
    frame = Frame(0, 0)
    s = 0
    i = 0
    while i < n:
        jitdriver.jit_merge_point(elide=elide, which=which, i=i, n=n, s=s,
                                  frame=frame)
        m = promote(METHODS[which])
        s += execute(m, Frame(0, i), elide)
        i += 1
    return s


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    def count(elide, which):
        r = Test().meta_interp(loop, [elide, which, 60], inline=True, listops=True)
        assert r == loop(elide, which, 60), r
        force_tokens = 0
        vrefs = 0
        top_sets = 0
        for l in get_stats().get_all_loops():
            for op in l.operations:
                name = op.getopname()
                if name == 'force_token':
                    force_tokens += 1
                elif name == 'new_with_vtable' and 'VirtualRef' in str(op):
                    vrefs += 1
                elif name == 'setfield_gc' and 'top' in str(op):
                    top_sets += 1
        return force_tokens, vrefs, top_sets

    cf, cv, ct = count(False, 0)
    pf, pv, pt = count(True, 0)
    gf, gv, gt = count(True, 1)
    print('frame_elision jit: control=(force=%d vref=%d top=%d) '
          'pure=(force=%d vref=%d top=%d) '
          'guarded=(force=%d vref=%d top=%d)'
          % (cf, cv, ct, pf, pv, pt, gf, gv, gt))
    assert cf > 0 or ct > 0, (cf, cv, ct)
    assert pf == 0 and pv == 0 and pt == 0, (pf, pv, pt)
    assert gf == 0 and gv == 0 and gt == 0, (gf, gv, gt)


def entry_point(argv):
    if not check():
        print('frame elision check failed')
        return 1
    print('frame elision ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
