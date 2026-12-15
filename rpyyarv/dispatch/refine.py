"""Refinements: Ruby's lexically scoped method resolution, bound to
scoped_dispatch. CRuby keeps the refinement tables; a `using` scope here is
the Hash a CRuby cref would hold, and a send of a refined name asks CRuby
once per (class, name, scope) what it reaches there."""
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
    """One scope's activated refinements: the Hash a CRuby cref would hold
    (refined class -> chain of refinement iclasses), pinned for good."""
    _immutable_fields_ = ['hash']

    def __init__(self, hash):
        Scope.__init__(self, hash)
        self.hash = hash


class RefinedTarget(object):
    """What a refined send reaches: entry is the MethodEntry RPyYARV runs,
    or None when CRuby runs it (a cfunc, or a def CRuby compiled)."""
    _immutable_fields_ = ['entry']

    def __init__(self, entry):
        self.entry = entry


def _refine_query(klass, mid, hash):
    """The host's answer: None when the scope leaves klass#mid as it is."""
    rid = rubycall.rid(mid)
    d = boot.refined_def(klass, rid, hash)
    if d == 0:
        return None
    owner = boot.refined_owner(klass, rid, hash)
    entry = registry.defs.lookup(d)
    if entry is None or entry.owner != owner:
        # attr_* or define_method in a refine block: no trampoline def.
        entry = own_lookup(owner, mid)
    if entry is not None and entry.kind == KIND_UNDEF:
        entry = None
    # Held for the cache key and the answer; classes are never unrooted.
    gcroots.register_class(owner)
    gcroots.register_class(klass)
    return RefinedTarget(entry)


def _refine_stamp(klass, mid):
    """The versions an unrefined lookup of klass#mid is elidable on."""
    return registry.version, name_version(mid), class_version(klass)


refined = make_scoped_resolver(_refine_query, _refine_stamp)


def bump_refinements():
    """A refinement gained or lost a method, or a scope gained a module."""
    refined.invalidate()


def note_refined_name(mid):
    refined.note_name(mid)


def refined_name(mid):
    """A constant for a green mid: False until a refinement defines it."""
    return refined.scoped_name(mid)


@dont_look_inside
def note_refinement_names(refs):
    """Every name the refinements in refs define, before a send needs it."""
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


_by_hash = {}       # refine-block Hash VALUE -> W_Refinements


@dont_look_inside
def refine_scope(hash):
    """A refine block's scope: one per module, as its Hash is the module's."""
    refs = _by_hash.get(hash, None)
    if refs is None:
        refs = new_scope(hash)
        _by_hash[hash] = refs
    return refs


def refined_lookup(klass, mid, refs):
    """None when the scope leaves this send as it was, else its target."""
    return refined.lookup(refs, klass, mid)
