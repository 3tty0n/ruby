"""Consume a literal before it escapes to the host.

The PC and instruction stream are green. Only fuse adjacent operations with
no Ruby callbacks, branches or observable intermediate stack. On a guard
miss resume with the normal fresh object and the original consumer PC.
"""
from __future__ import absolute_import

from rpyyarv import boot, helpers, insns, optable, value


def consume_array(frame, iseq, pc, proxy):
    code = iseq.code
    op = code[pc]
    if op == insns.OPT_LENGTH and helpers._ary_op(helpers.B_ARY_LENGTH):
        return value.int2fix(proxy.length()), pc + 1
    if op == insns.OPT_SIZE and helpers._ary_op(helpers.B_ARY_SIZE):
        return value.int2fix(proxy.length()), pc + 1
    if op == insns.OPT_EMPTY_P and helpers._ary_op(helpers.B_ARY_EMPTY_P):
        return value.newbool(proxy.length() == 0), pc + 1
    if (op == insns.PUTOBJECT or op == insns.GETLOCAL) and pc + 2 < len(code) \
            and code[pc + 2] == insns.OPT_AREF:
        operand = code[pc + 1]
        index = value.Q_UNDEF
        if op == insns.PUTOBJECT:
            index = iseq.consts[operand]
        elif operand == (operand & optable.LOCAL_SLOT_MASK):
            assert operand >= 0
            index = frame.local_get(operand)
        if value.is_fixnum(index) and helpers._ary_op(helpers.B_ARY_AREF):
            return proxy.entry(value.fix2int(index)), pc + 3
    return proxy.materialize(), pc


def borrow_string(frame, iseq, pc, literal):
    """The RHS of native String comparison/append is only read, never kept."""
    op = iseq.code[pc]
    if op != insns.OPT_EQ and op != insns.OPT_LTLT:
        return False
    top = frame.sp - 1
    if top < 0:
        return False
    recv = frame.slots[top]
    if not value.is_plain_string(recv):
        return False
    if op == insns.OPT_EQ:
        if not helpers._str_eq_op():
            return False
        result = boot.str_eq(recv, literal)
    else:
        if not helpers._core_op(value.C_STRING, helpers.B_STR_LTLT, helpers.LTLT):
            return False
        # The shim declines frozen receivers and encoding negotiation before
        # changing anything. The ordinary send then owns errors and its PC.
        result = boot.str_append(recv, literal)
    if result == value.Q_UNDEF:
        return False
    frame.slots[top] = result
    return True
