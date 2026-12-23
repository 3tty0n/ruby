from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import rubycall
from rpyyarv import value
from rpyyarv.helpers.core import *
from rpyyarv.helpers.core import _owned_by_core
from rpyyarv.rlib import dont_look_inside


class _Deadline(object):
    _immutable_fields_ = ['applies?']

    def __init__(self):
        self.applies = False


deadline = _Deadline()


@dont_look_inside
def _note_deadline():
    deadline.applies = True


def _matches(s, re):
    if not deadline.applies:
        v = boot.str_match_p_fast(s, re)
        if value.answered(v):
            return v
        if v == value.DECLINED:
            _note_deadline()
    return boot.str_match_p(s, re)


def str_match_p(recv, arg):
    if value.is_immediate(recv) or value.is_immediate(arg) \
            or not boot.is_string(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_STRING, MATCH_P):
        return value.Q_UNDEF
    return _matches(recv, arg)


def reg_match_p(recv, arg, regexp):
    if bops.disabled or not value.is_plain_string(arg) \
            or dispatch.owner_of(regexp, MATCH_P) != regexp:
        return value.Q_UNDEF
    return _matches(arg, recv)


def str_gsub2(recv, pat, rep, mid):
    if not value.is_plain_string(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_STRING, mid):
        return value.Q_UNDEF
    return boot.str_gsub2(recv, pat, rep, rubycall.rid(mid), mid)


def str_eq_tilde(a, b):
    if value.is_plain_string(a):
        if not _owned_by_core(a, value.C_STRING, MATCH_TILDE):
            return value.Q_UNDEF
        return boot.str_eq_tilde(a, b)
    if value.is_plain_string(b):
        return boot.str_eq_tilde(a, b)
    return value.Q_UNDEF


def reg_eqq(re, s):
    if value.is_immediate(re) or not value.is_plain_string(s):
        return value.Q_UNDEF
    return boot.reg_eqq(re, s)


def last_match0():
    return boot.last_match0()


def last_match1(n):
    if not value.is_fixnum(n):
        return value.Q_UNDEF
    return boot.last_match1(n)


def str_match(recv, arg):
    if not value.is_plain_string(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_STRING, MATCH_MID):
        return value.Q_UNDEF
    return boot.str_match(recv, arg)
