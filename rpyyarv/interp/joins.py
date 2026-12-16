from __future__ import absolute_import

import os

from rpyyarv import insns
from rpyyarv import optable

JOIN_AFTER = [
    (insns.SEND, False),
    (insns.OPT_SEND_WITHOUT_BLOCK, False),
    (insns.SENDFORWARD, False),
    (insns.INVOKESUPER, False),
    (insns.INVOKESUPERFORWARD, False),
    (insns.INVOKEBLOCK, True),
]

MIN_TAIL = 8


class _Config(object):
    enabled = True


config = _Config()


def configure():
    config.enabled = os.environ.get('RPYYARV_JOINS') != '0'


def _joins_after(op, owned):
    for entry_op, only_owned in JOIN_AFTER:
        if entry_op == op:
            return owned or not only_owned
    return False


_BRANCHES = [insns.JUMP, insns.BRANCHIF, insns.BRANCHUNLESS, insns.BRANCHNIL]


def _compute(iseq):
    code = iseq.code
    marks = [False] * (len(code) + 1)
    headers = [False] * (len(code) + 1)
    starts = []
    pc = 0
    while pc < len(code):
        starts.append(pc)
        op = code[pc]
        if op in _BRANCHES:
            target = code[pc + 1]
            if 0 <= target <= pc:
                headers[target] = True
        pc += 1 + optable.NUM_OPERANDS[op]
    n = len(starts)
    i = 0
    while i + 1 < n:
        here = starts[i + 1]
        if (_joins_after(code[starts[i]], iseq.iterates)
                and n - (i + 1) >= MIN_TAIL
                and code[here] != insns.LEAVE
                and not headers[here]):
            marks[here] = True
        i += 1
    return marks


def prepare(iseq):
    if iseq.join_marks is None:
        iseq.join_marks = _compute(iseq)


def is_join_point(pc, key, iseq):
    if not config.enabled:
        return False
    marks = iseq.join_marks
    if marks is None:
        marks = _compute(iseq)
        iseq.join_marks = marks
    if pc < 0 or pc >= len(marks):
        return False
    return marks[pc]
