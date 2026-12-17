from __future__ import absolute_import

from rpyyarv.rlib import always_inline

LEAF_NONE = 0
LEAF_CONST = 1
LEAF_SELF = 2
LEAF_ARG = 3
LEAF_GET = 4
LEAF_SET = 5
LEAF_MEMO = 6
LEAF_KINDS = 7
NIL_OPERAND = -1


class LeafOps(object):
    def __init__(self, nil, const, self_, local, get, set, dup, branch_true,
                 leave):
        self.nil = nil
        self.const = const
        self.self_ = self_
        self.local = local
        self.get = get
        self.set = set
        self.dup = dup
        self.branch_true = branch_true
        self.leave = leave


def make_leaf_classifier(ops):
    def classify(code, nparams):
        n = len(code)
        if n == 0 or code[n - 1] != ops.leave:
            return LEAF_NONE, 0
        if n == 2:
            if code[0] == ops.nil:
                return LEAF_CONST, NIL_OPERAND
            if code[0] == ops.self_:
                return LEAF_SELF, 0
            return LEAF_NONE, 0
        if n == 3:
            if code[0] == ops.const:
                return LEAF_CONST, code[1]
            if code[0] == ops.local and code[1] == 0 and nparams >= 1:
                return LEAF_ARG, 0
            if code[0] == ops.get:
                return LEAF_GET, code[1]
            return LEAF_NONE, 0
        if n == 6 and nparams == 1 and code[0] == ops.local and \
                code[1] == 0 and code[2] == ops.dup and \
                code[3] == ops.set:
            return LEAF_SET, code[4]
        if n >= 6 and code[0] == ops.get and code[2] == ops.dup and \
                code[3] == ops.branch_true:
            target = code[4]
            if 0 <= target < n and code[target] == ops.leave and \
                    target == n - 1:
                return LEAF_MEMO, code[1]
        return LEAF_NONE, 0

    return classify


def make_leaf_callee(nil, ready, get, settable, set, truthy):
    @always_inline
    def admits(kind, recv):
        if kind == LEAF_NONE or not ready(recv):
            return False
        if kind == LEAF_SET:
            return settable(recv)
        return True

    @always_inline
    def answer(kind, operand, consts, recv, first):
        if kind == LEAF_CONST:
            if operand == NIL_OPERAND:
                return nil
            return consts[operand]
        if kind == LEAF_SELF:
            return recv
        if kind == LEAF_ARG:
            return first
        if kind == LEAF_SET:
            set(recv, operand, first)
            return first
        return get(recv, operand)

    @always_inline
    def holds(kind, v):
        return kind != LEAF_MEMO or truthy(v)

    return admits, answer, holds
