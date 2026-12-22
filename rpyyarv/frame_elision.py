from __future__ import absolute_import

from rpyyarv.rlib import always_inline

FRAME_NORMAL = 0
FRAME_PURE = 1
FRAME_GUARDED_PURE = 2


class FrameElisionOps(object):
    def __init__(self, nop, putnil, putself, putobject, getlocal, setlocal,
                 local_slot_mask, dup, pop, swap, topn, setn, dupn,
                 adjuststack, opt_reverse, jump, branchif, branchunless,
                 branchnil, leave, checkkeyword, getivar, definedivar,
                 opt_nil_p, opt_not, opt_eq, opt_neq, opt_lt, opt_le,
                 opt_gt, opt_ge, operand_counts):
        self.nop = nop
        self.putnil = putnil
        self.putself = putself
        self.putobject = putobject
        self.getlocal = getlocal
        self.setlocal = setlocal
        self.local_slot_mask = local_slot_mask
        self.dup = dup
        self.pop = pop
        self.swap = swap
        self.topn = topn
        self.setn = setn
        self.dupn = dupn
        self.adjuststack = adjuststack
        self.opt_reverse = opt_reverse
        self.jump = jump
        self.branchif = branchif
        self.branchunless = branchunless
        self.branchnil = branchnil
        self.leave = leave
        self.checkkeyword = checkkeyword
        self.getivar = getivar
        self.definedivar = definedivar
        self.opt_nil_p = opt_nil_p
        self.opt_not = opt_not
        self.opt_eq = opt_eq
        self.opt_neq = opt_neq
        self.opt_lt = opt_lt
        self.opt_le = opt_le
        self.opt_gt = opt_gt
        self.opt_ge = opt_ge
        self.operand_counts = operand_counts


def make_frame_elision_classifier(ops):
    counts = ops.operand_counts
    max_op = len(counts)
    pure = [False] * max_op
    guarded = [False] * max_op
    for op in (ops.nop, ops.putnil, ops.putself, ops.putobject,
               ops.dup, ops.pop, ops.swap, ops.topn, ops.setn, ops.dupn,
               ops.adjuststack, ops.opt_reverse, ops.jump, ops.branchif,
               ops.branchunless, ops.branchnil, ops.leave, ops.checkkeyword,
               ops.getivar, ops.definedivar):
        if op >= 0:
            pure[op] = True
            guarded[op] = True
    for op in (ops.opt_nil_p, ops.opt_not, ops.opt_eq, ops.opt_neq,
               ops.opt_lt, ops.opt_le, ops.opt_gt, ops.opt_ge):
        if op >= 0:
            guarded[op] = True
    getlocal = ops.getlocal
    setlocal = ops.setlocal
    mask = ops.local_slot_mask

    def classify(code):
        kind = FRAME_PURE
        pc = 0
        n = len(code)
        while pc < n:
            op = code[pc]
            if op < 0 or op >= max_op:
                return FRAME_NORMAL
            if op == getlocal or op == setlocal:
                if pc + 1 >= n:
                    return FRAME_NORMAL
                packed = code[pc + 1]
                if packed != (packed & mask):
                    return FRAME_NORMAL
            elif guarded[op]:
                if not pure[op]:
                    kind = FRAME_GUARDED_PURE
            else:
                return FRAME_NORMAL
            pc += 1 + counts[op]
        return kind

    return classify


def make_frame_elision_guard(ready):
    @always_inline
    def can_elide(kind):
        return kind != FRAME_NORMAL and ready()

    return can_elide
