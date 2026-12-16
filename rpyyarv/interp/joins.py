"""Ruby policy for join points: where a bridge may stop and share code.

A bridge that resumes in the outermost frame of its trace runs to the
end of that frame unless it meets compiled code. Patch 0012 lets the
tracer split such a bridge at a declared position: the rest becomes a
procedure that the next bridge reaching the same position jumps to.
This module only declares the positions; the tracer asks while tracing
a bridge, never in the interpreter or in compiled code.

A position qualifies when a call has just returned there and enough of
the ISeq is left to be worth sharing. The table and the tail length are
the tuning knobs.
"""
from __future__ import absolute_import

import os

from rpyyarv import insns
from rpyyarv import optable

# A call returns to the next instruction: (opcode, only in owned loops).
JOIN_AFTER = [
    (insns.SEND, False),
    (insns.OPT_SEND_WITHOUT_BLOCK, False),
    (insns.SENDFORWARD, False),
    (insns.INVOKESUPER, False),
    (insns.INVOKESUPERFORWARD, False),
    # The resume position of a yield inside a prelude iterator's loop.
    (insns.INVOKEBLOCK, True),
]

# Instructions left after the join, counting it: shorter tails are
# cheaper to copy than to reach through a jump that forces virtuals.
MIN_TAIL = 8


class _Config(object):
    enabled = True


config = _Config()


def configure():
    """RPYYARV_JOINS=0 declares no join point: bridges trace as before."""
    config.enabled = os.environ.get('RPYYARV_JOINS') != '0'


def _joins_after(op, owned):
    for entry_op, only_owned in JOIN_AFTER:
        if entry_op == op:
            return owned or not only_owned
    return False


# A loop header owns its jitcell: a join procedure there would stand in
# for the loop the interpreter is about to trace.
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
    """Fill the cache ahead of the tracer. The prelude does this at load,
    which also lets the annotator see the field before the late-annotated
    JitDriver hook below writes it."""
    if iseq.join_marks is None:
        iseq.join_marks = _compute(iseq)


def is_join_point(pc, key, iseq):
    """JitDriver hook on the greens; cached per ISeq on first use."""
    if not config.enabled:
        return False
    marks = iseq.join_marks
    if marks is None:
        marks = _compute(iseq)
        iseq.join_marks = marks
    if pc < 0 or pc >= len(marks):
        return False
    return marks[pc]
