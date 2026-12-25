from __future__ import absolute_import

import os

from rpyyarv import insns
from rpyyarv import optable

CALLS = [insns.SEND, insns.OPT_SEND_WITHOUT_BLOCK, insns.SENDFORWARD,
         insns.INVOKESUPER, insns.INVOKESUPERFORWARD, insns.INVOKEBLOCK]


class _Config(object):
    enabled = True


config = _Config()


def configure():
    config.enabled = os.environ.get('RPYYARV_JOINS') != '0'


def _after_calls(iseq):
    code = iseq.code
    marks = [False] * (len(code) + 1)
    pc = 0
    while pc < len(code):
        op = code[pc]
        pc += optable.WIDTH[op]
        marks[pc] = op in CALLS
    return marks


def prepare(iseq):
    if iseq.join_marks is None:
        iseq.join_marks = _after_calls(iseq)


def is_join_point(pc, key, iseq):
    if not config.enabled:
        return False
    prepare(iseq)
    return iseq.join_marks[pc]
