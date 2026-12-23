from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import dispatch
from rpyyarv import value
from rpyyarv.boot import native as natives
from rpyyarv.helpers.core import *
from rpyyarv.helpers.core import _core_op, _owned_by_core
from rpyyarv.rlib import promote


def hash_measure(recv, mid):
    if not measure_allowed(value.C_HASH, boot.HASH_MEASURE, mid):
        return value.Q_UNDEF
    n = 0 if recv == 0 else boot.hash_size(recv)
    if mid == EMPTY_P:
        return value.newbool(n == 0)
    return value.int2fix(n)


def _is_static_sym(v):
    return (v & value.SYMBOL_MASK) == value.SYMBOL_FLAG


def _compared_by_identity(key):
    klass = value.class_of(key)
    return (dispatch.cruby_attr(klass, HASH)
            == dispatch.NATIVE_BASE - natives.KERNEL_HASH
            and dispatch.cruby_attr(klass, EQL_P)
            == dispatch.NATIVE_BASE - natives.IDENTITY)


def _is_quiet_key(key):
    if value.is_fixnum(key):
        klass = value.C_INTEGER
    elif value.is_flonum(key):
        klass = value.C_FLOAT
    elif _is_static_sym(key):
        klass = value.C_SYMBOL
    elif value.is_plain_string(key):
        klass = value.C_STRING
    else:
        return _compared_by_identity(key)
    return dispatch.core_intact(value.core_class(klass), EQL_P)


def _hash_probe(recv, key):
    if _is_quiet_key(key):
        return boot.hash_probe(recv, key)
    return value.DECLINED


def hash_find(recv, key):
    v = _hash_probe(recv, key)
    if value.answered(v) or v == value.Q_UNDEF:
        return v
    return boot.hash_lookup(recv, key)


def _hash_store_known(recv, key, val):
    return (_is_static_sym(key) and value.hash_ar_table(recv)
            and boot.hash_store_sym(recv, key, val) != 0)


def hash_native(n, recv, argc, a0, a1):
    if argc == 1 and (n == natives.HASH_AREF or n == natives.HASH_KEY_P):
        v = _hash_probe(recv, a0)
        if value.answered(v):
            return v if n == natives.HASH_AREF else value.Q_TRUE
        if v == value.Q_UNDEF:
            return v if n == natives.HASH_AREF else value.Q_FALSE
    elif argc == 2 and n == natives.HASH_ASET \
            and _hash_store_known(recv, a0, a1):
        return a1
    return value.DECLINED


def hash_store(recv, key, val):
    if not _is_quiet_key(key) or not boot.hash_store_quiet(recv, key, val):
        boot.hash_aset(recv, key, val)


def _default_is_basic(recv):
    return dispatch.core_intact(promote(value.class_of(recv)), DEFAULT)


def hash_miss(recv):
    if value.hash_proc_default(recv) or not _default_is_basic(recv):
        return value.Q_UNDEF
    return value.hash_ifnone(recv)


def hash_default_proc(recv):
    if value.hash_proc_default(recv) and _default_is_basic(recv):
        return value.hash_ifnone(recv)
    return value.Q_NIL


def hash_aref(recv, key):
    if not value.is_plain_hash(recv):
        return value.Q_UNDEF
    if not _core_op(value.C_HASH, B_HASH_AREF, AREF):
        return value.Q_UNDEF
    v = _hash_probe(recv, key)
    if value.answered(v):
        return v
    if v == value.Q_UNDEF:
        return hash_miss(recv)
    return boot.hash_aref_value(recv, key)


def hash_aset(recv, key, val):
    if not value.is_plain_hash(recv):
        return value.Q_UNDEF
    if not _core_op(value.C_HASH, B_HASH_ASET, ASET):
        return value.Q_UNDEF
    if not _hash_store_known(recv, key, val):
        hash_store(recv, key, val)
    return val


def hash_keys(recv):
    if not value.is_plain_hash(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_HASH, KEYS_MID):
        return value.Q_UNDEF
    return boot.hash_keys_fast(recv)
