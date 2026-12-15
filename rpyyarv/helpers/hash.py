"""Hash and Set fast paths."""
from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import value
from rpyyarv.helpers.core import *
from rpyyarv.helpers.core import _core_op, _owned_by_core


def hash_measure(recv, mid):
    """Plain receiver, template, or zero for an unallocated empty hash."""
    if not measure_allowed(value.C_HASH, boot.HASH_MEASURE, mid):
        return value.Q_UNDEF
    n = 0 if recv == 0 else boot.hash_size(recv)
    if mid == EMPTY_P:
        return value.newbool(n == 0)
    return value.int2fix(n)


def _hash_key_cannot_reenter(key):
    """Immediates and plain Strings hash in C: no Ruby, so no rb_protect."""
    return value.is_immediate(key) or value.is_plain_string(key)


def hash_aref(recv, key):
    """Hash#[] in one protected call, the default value or proc included."""
    if not value.is_plain_hash(recv):
        return value.Q_UNDEF
    if not _core_op(value.C_HASH, B_HASH_AREF, AREF):
        return value.Q_UNDEF
    if (key & value.SYMBOL_MASK) == value.SYMBOL_FLAG \
            and value.hash_ar_table(recv):
        # A static Symbol in an ar table: a plain call, no frame flush.
        v = boot.hash_lookup_sym(recv, key)
        if v != value.Q_UNDEF:
            return v
        if boot.hash_has_sym(recv, key) == 0:
            # Absent, and only Symbols compared: the default, in one call.
            return boot.hash_aref_value(recv, key)
        # An st table or a non-Symbol key ahead: the path below.
    if _hash_key_cannot_reenter(key):
        v = boot.hash_lookup_fast(recv, key)
        if v != value.Q_UNDEF:
            return v
        # A miss still consults the default below, under rb_protect.
    return boot.hash_aref_value(recv, key)


def hash_aset(recv, key, val):
    """Hash#[]= in one protected call; the frozen check raises inside it."""
    if not value.is_plain_hash(recv):
        return value.Q_UNDEF
    if not _core_op(value.C_HASH, B_HASH_ASET, ASET):
        return value.Q_UNDEF
    # An existing static Symbol key: a store and its barrier, a plain call.
    if (key & value.SYMBOL_MASK) == value.SYMBOL_FLAG \
            and value.hash_ar_table(recv) \
            and boot.hash_store_sym(recv, key, val) != 0:
        return val
    if _hash_key_cannot_reenter(key) \
            and not value.heap_frozen(recv):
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
