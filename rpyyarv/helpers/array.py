from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv.host import arrays
from rpyyarv import dispatch
from rpyyarv import value
from rpyyarv.rlib import promote
from rpyyarv.helpers.core import *
from rpyyarv.helpers.core import _ary_op, _cruby_owns, _owned_by_core


def ary_pop(recv):
    if not value.is_plain_array(recv) \
            or value.heap_frozen(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_ARRAY, POP_MID):
        return value.Q_UNDEF
    return boot.ary_pop(recv)


def ary_push_one(recv, arg):
    if not value.is_plain_array(recv) \
            or value.heap_frozen(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_ARRAY, PUSH_MID):
        return value.Q_UNDEF
    return boot.ary_push1(recv, arg)


def ary_shift(recv):
    if not value.is_plain_array(recv) \
            or value.heap_frozen(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_ARRAY, SHIFT_MID):
        return value.Q_UNDEF
    return boot.ary_shift(recv)


def ary_unshift1(recv, arg):
    if not value.is_plain_array(recv) \
            or value.heap_frozen(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_ARRAY, UNSHIFT_MID):
        return value.Q_UNDEF
    return boot.ary_unshift1(recv, arg)


def ary_flatten_bang(recv):
    if not value.is_plain_array(recv) \
            or value.heap_frozen(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_ARRAY, FLATTEN_BANG_MID):
        return value.Q_UNDEF
    return boot.ary_flatten_bang1(recv)


def ary_hash_freeze(recv):
    if value.is_immediate(recv):
        return value.Q_UNDEF
    if value.is_plain_array(recv):
        klass_i = value.C_ARRAY
    elif value.is_plain_hash(recv):
        klass_i = value.C_HASH
    else:
        return value.Q_UNDEF
    if not _owned_by_core(recv, klass_i, FREEZE):
        return value.Q_UNDEF
    return boot.ary_hash_freeze(recv)


def ary_sub_aref(recv, idx):
    if value.is_immediate(recv) or not value.is_fixnum(idx) \
            or not boot.is_array(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_ARRAY, AREF):
        return value.Q_UNDEF
    return boot.ary_entry(recv, value.fix2int(idx))


def ary_sub_length(recv, mid):
    if value.is_immediate(recv) or not boot.is_array(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_ARRAY, mid):
        return value.Q_UNDEF
    return value.int2fix(boot.ary_len(recv))


def _ary_eq_false(a, b):
    if not (value.is_plain_array(a) and value.is_immediate(b)):
        return False
    if dispatch.owner_of(promote(value.class_of(b)), TO_ARY) != value.Q_NIL:
        return False
    klass = value.core_class(value.C_ARRAY)
    return (dispatch.owner_of(klass, EQ) == klass
            and dispatch.lookup_core(klass, EQ) is None)


def ary_new_pristine(recv):
    return (recv == value.core_class(value.C_ARRAY)
            and _cruby_owns(B_ARY_NEW) and _cruby_owns(B_ARY_INITIALIZE)
            and dispatch.lookup_core(value.core_class(value.C_ARRAY),
                                     INITIALIZE) is None)


def ary_rotate_bang(recv, cnt):
    if not value.is_plain_array(recv) or not value.is_fixnum(cnt) \
            or not value.ary_writable(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_ARRAY, ROTATE_BANG):
        return value.Q_UNDEF
    n = value.ary_len(recv)
    if n > 1:
        k = value.fix2int(cnt) % n
        if k < 0:
            k += n
        if k != 0:
            arrays.reverse_range(recv, 0, k)
            arrays.reverse_range(recv, k, n)
            arrays.reverse_range(recv, 0, n)
    return recv


def ary_splice_set(recv, beg, cnt, src):
    if not value.is_plain_array(recv) or not value.is_plain_array(src) \
            or not value.is_fixnum(beg) or not value.is_fixnum(cnt):
        return value.Q_UNDEF
    if not _ary_op(B_ARY_ASET) or not value.ary_writable(recv):
        return value.Q_UNDEF
    i = value.fix2int(beg)
    n = value.fix2int(cnt)
    if i < 0 or n < 0 or i + n > value.ary_len(recv) \
            or value.ary_len(src) != n or src == recv:
        return value.Q_UNDEF
    if arrays.copy_into(recv, i, src, n):
        return src
    return value.Q_UNDEF
