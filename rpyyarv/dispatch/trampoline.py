from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import value
from rpyyarv import rubycall
from rpyyarv.error import RubyException
from rpyyarv.visibility import PUBLIC
from rpyyarv.rlib import dont_look_inside, elidable, intmask
from rpyyarv.dispatch.core import (registry, record_class, own_lookup,
                                   MAX_ANCESTORS, MethodEntry, KIND_BMETHOD,
                                   bump_name, name_version, _put_row)


class _Trampoline(object):
    def __init__(self):
        self.enabled = False


trampoline = _Trampoline()


def enable_trampolines():
    trampoline.enabled = True


@dont_look_inside
def _install_trampoline(klass, mid, visibility, entry, before):
    rid = rubycall.rid(mid)
    if not trampoline.enabled and boot.method_owner(klass, rid) != value.Q_NIL:
        return
    prev = own_install.now
    replaced = boot.method_def(klass, rid)
    own_install.now = Install(klass, rid, replaced)
    try:
        key = boot.define_method_entry(klass, rid, visibility,
                                       entry.w_iseq.native,
                                       boot.native_cref(entry.lexical))
    except RubyException:
        if boot.method_def(klass, rid) == replaced:
            _put_row(klass, mid, before)
        raise
    finally:
        own_install.now = prev
    if key != 0:
        registry.defs.install(key, entry)
        if mid not in guest_names.tab:
            guest_names.tab[mid] = None
            bump_name(mid)


class _GuestNames(object):
    def __init__(self):
        self.tab = {}


guest_names = _GuestNames()


@elidable
def _guest_named(mid, nversion):
    return mid in guest_names.tab


def guest_named(mid):
    return _guest_named(mid, name_version(mid))


@dont_look_inside
def _record_ancestry(klass):
    k = klass
    n = 0
    while k != 0 and not value.is_immediate(k) and n < MAX_ANCESTORS:
        if k in registry.supers:
            return
        parent = boot.class_superclass(k)
        if parent == 0 or value.is_immediate(parent):
            return
        record_class(k, parent)
        k = parent
        n += 1


@dont_look_inside
def lookup_from_cruby(klass, mid):
    entry = own_lookup(owner_of(klass, mid), mid)
    if entry is not None:
        return entry
    k = klass
    n = 0
    while k != 0 and not value.is_immediate(k) and n < MAX_ANCESTORS:
        entry = own_lookup(k, mid)
        if entry is not None:
            return entry
        k = boot.class_superclass(k)
        n += 1
    return None


_TC_SIZE = 512
_TC_MASK = _TC_SIZE - 1
_tc_rids = [0] * _TC_SIZE
_tc_klasses = [0] * _TC_SIZE
_tc_mids = [0] * _TC_SIZE
_tc_entries = [None] * _TC_SIZE


def flush_trampoline_cache():
    i = 0
    while i < _TC_SIZE:
        _tc_klasses[i] = 0
        i += 1


_bmethod_idents = {}


@dont_look_inside
def bmethod_identity(owner, mid, w_block):
    key = (owner, mid)
    entry = _bmethod_idents.get(key, None)
    if entry is None or entry.w_block is not w_block:
        gcroots.register_class(owner)
        entry = MethodEntry(None, PUBLIC, owner, mid, 0, KIND_BMETHOD, 0,
                            None, w_block)
        _bmethod_idents[key] = entry
    return entry


@dont_look_inside
def lookup_from_def(key):
    return registry.defs.lookup(key)


@dont_look_inside
def trampoline_entry(rid, owner, def_key, recv_klass):
    entry = registry.defs.lookup(def_key)
    if entry is not None:
        mid = rubycall.mid_of_rid(rid)
        if mid == rubycall.NO_MID:
            mid = rubycall.intern_rid(rid)
        return mid, entry
    if owner == value.Q_NIL or owner == 0:
        owner = recv_klass
    mid, entry = lookup_from_trampoline(rid, owner)
    if entry is None and owner != recv_klass:
        mid, entry = lookup_from_trampoline(rid, recv_klass)
    return mid, entry


@dont_look_inside
def lookup_from_trampoline(rid, klass):
    idx = intmask(rid * 1000003 ^ klass) & _TC_MASK
    if _tc_klasses[idx] == klass and _tc_rids[idx] == rid:
        return _tc_mids[idx], _tc_entries[idx]
    mid = rubycall.mid_of_rid(rid)
    entry = lookup_from_cruby(klass, mid) if mid != rubycall.NO_MID else None
    gcroots.register_class(klass)
    _tc_rids[idx] = rid
    _tc_klasses[idx] = klass
    _tc_mids[idx] = mid
    _tc_entries[idx] = entry
    return mid, entry


from rpyyarv.dispatch.caches import owner_of, own_install, Install
