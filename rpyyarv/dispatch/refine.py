from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import rubycall
from rpyyarv import symbols
from rpyyarv.rlib import dont_look_inside
from rpyyarv.scoped_dispatch import Scope, make_scoped_resolver
from rpyyarv.dispatch.core import (registry, name_version, class_version,
                                   own_lookup, KIND_UNDEF)


class W_Refinements(Scope):
    _immutable_fields_ = ['hash']

    def __init__(self, hash):
        Scope.__init__(self, hash)
        self.hash = hash


class RefinedTarget(object):
    _immutable_fields_ = ['entry']

    def __init__(self, entry):
        self.entry = entry


def _refine_query(klass, mid, hash):
    rid = rubycall.rid(mid)
    d = boot.refined_def(klass, rid, hash)
    if d == 0:
        return None
    owner = boot.refined_owner(klass, rid, hash)
    entry = registry.defs.lookup(d)
    if entry is None or entry.owner != owner:
        entry = own_lookup(owner, mid)
    if entry is not None and entry.kind == KIND_UNDEF:
        entry = None
    gcroots.register_class(owner)
    gcroots.register_class(klass)
    return RefinedTarget(entry)


def _refine_stamp(klass, mid):
    return registry.version, name_version(mid), class_version(klass)


refined = make_scoped_resolver(_refine_query, _refine_stamp)


def bump_refinements():
    refined.invalidate()


def note_refined_name(mid):
    refined.note_name(mid)


def refined_name(mid):
    return refined.scoped_name(mid)


@dont_look_inside
def note_refinement_names(refs):
    names = boot.refinement_names(refs.hash)
    n = boot.ary_len(names)
    i = 0
    while i < n:
        sym = boot.ary_entry(names, i)
        note_refined_name(symbols.intern(boot.sym_of(sym)))
        i += 1


def new_scope(hash):
    gcroots.pin_forever(hash)
    return W_Refinements(hash)


_by_hash = {}


@dont_look_inside
def refine_scope(hash):
    refs = _by_hash.get(hash, None)
    if refs is None:
        refs = new_scope(hash)
        _by_hash[hash] = refs
    return refs


def refined_lookup(klass, mid, refs):
    return refined.lookup(refs, klass, mid)
