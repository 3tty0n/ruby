from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import value
from rpyyarv import rubycall
from rpyyarv.error import RubyException
from rpyyarv.visibility import PUBLIC
from rpyyarv.rlib import dont_look_inside, elidable
from rpyyarv.dispatch.core import (answers, method_signals,
                                   registry, record_class, own_lookup,
                                   MAX_ANCESTORS, MethodEntry, KIND_BMETHOD,
                                   names, name_version, _put_row)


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
            names.of(mid).fire()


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


def _ask_guest_row(klass, mid):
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


guest_row = answers.table('guest row', _ask_guest_row, method_signals,
                          [0]).find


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
def trampoline_entry(rid, owner, def_key, recv_klass):
    entry = registry.defs.lookup(def_key)
    if entry is not None:
        return rubycall.intern_rid(rid), entry
    if owner == value.Q_NIL or owner == 0:
        owner = recv_klass
    mid = rubycall.mid_of_rid(rid)
    if mid == rubycall.NO_MID:
        return mid, None
    entry = guest_row(owner, mid)
    if entry is None and owner != recv_klass:
        entry = guest_row(recv_klass, mid)
    return mid, entry


from rpyyarv.dispatch.caches import owner_of, own_install, Install
