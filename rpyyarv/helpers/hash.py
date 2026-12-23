from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import dispatch
from rpyyarv import value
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


def _hash_key_cannot_reenter(key):
    return value.is_immediate(key) or value.is_plain_string(key)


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
    if (key & value.SYMBOL_MASK) == value.SYMBOL_FLAG \
            and value.hash_ar_table(recv):
        v = boot.hash_scan_sym(recv, key)
        if value.answered(v):
            return v
        if v == value.Q_UNDEF:
            return hash_miss(recv)
    if _hash_key_cannot_reenter(key):
        v = boot.hash_lookup_fast(recv, key)
        if v != value.Q_UNDEF:
            return v
        return hash_miss(recv)
    return boot.hash_aref_value(recv, key)


def hash_aset(recv, key, val):
    if not value.is_plain_hash(recv):
        return value.Q_UNDEF
    if not _core_op(value.C_HASH, B_HASH_ASET, ASET):
        return value.Q_UNDEF
    if (key & value.SYMBOL_MASK) == value.SYMBOL_FLAG \
            and value.hash_ar_table(recv) \
            and boot.hash_store_sym(recv, key, val) != 0:
        return val
    if _hash_key_cannot_reenter(key) and value.hash_writable(recv):
        boot.hash_aset_fast(recv, key, val)
        return val
    boot.hash_aset(recv, key, val)
    return val


def hash_keys(recv):
    if not value.is_plain_hash(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_HASH, KEYS_MID):
        return value.Q_UNDEF
    return boot.hash_keys_fast(recv)
