from __future__ import absolute_import

from rpython.rlib.hostanswers import Signals

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import host_effects
from rpyyarv import rubycall
from rpyyarv import value
from rpyyarv.rlib import dont_look_inside
from rpyyarv.dispatch.core import answers, class_cell


class HeldValue(object):
    _immutable_fields_ = ['value']

    def __init__(self, v):
        self.value = v
        self.root_slot = gcroots.add_const_root(v)


def _let_go(held):
    gcroots.clear_const_root(held.root_slot)
    held.root_slot = -1


class SiteEntry(HeldValue):
    _immutable_fields_ = ['base']

    def __init__(self, base, v):
        HeldValue.__init__(self, v)
        self.base = base


SITE_POLY = SiteEntry(0, value.Q_NIL)


class ConstSite(object):
    _immutable_fields_ = ['entry?']

    def __init__(self):
        self.entry = None


class _Consts(object):
    def __init__(self):
        self.rooted = {}
        self.by_name = {}


consts = _Consts()
const_names = Signals(1024)


def new_const_site(path):
    site = ConstSite()
    i = 0
    while i < len(path):
        mid = path[i]
        sites = consts.by_name.get(mid, None)
        if sites is None:
            sites = []
            consts.by_name[mid] = sites
        sites.append(site)
        i += 1
    return site


class _Invalidations(object):

    def __init__(self):
        self.count = 0
        self.skipped = 0
        self.unswept = 0


const_invalidations = _Invalidations()


class _ConstScope(object):
    _immutable_fields_ = ['global_?']

    def __init__(self):
        self.global_ = False


const_invalidation_scope = _ConstScope()


def _empty_sites(sites):
    for site in sites:
        if site.entry is not None:
            _let_go(site.entry)
            site.entry = None


def _invalidate_all_consts():
    for sites in consts.by_name.values():
        _empty_sites(sites)
    const_names.fire_all()
    const_invalidations.count += 1
    constants.drop_stale()


def invalidate_consts(rid):
    host_effects.witness.note(host_effects.INVALIDATIONS)
    if const_invalidation_scope.global_:
        _invalidate_all_consts()
        return
    mid = rubycall.mid_of_rid(boot.as_signed(rid))
    if mid == rubycall.NO_MID:
        const_invalidations.skipped += 1
        return
    sites = consts.by_name.get(mid, None)
    if sites is not None:
        _empty_sites(sites)
    const_names.of(mid).fire()
    const_invalidations.count += 1
    const_invalidations.unswept += 1
    if const_invalidations.unswept * 2 > constants.size():
        const_invalidations.unswept = 0
        constants.drop_stale()


def const_site(site):
    return site.entry


@dont_look_inside
def const_site_fill(site, base, v):
    entry = site.entry
    if entry is None:
        root_base(base)
        site.entry = SiteEntry(base, v)
    elif entry is not SITE_POLY:
        _let_go(entry)
        site.entry = SITE_POLY


def root_base(v):
    if v not in consts.rooted:
        consts.rooted[v] = None
        gcroots.register_class(v)


def forget_const_base(base):
    if base not in consts.rooted:
        return
    del consts.rooted[base]
    for sites in consts.by_name.values():
        for site in sites:
            entry = site.entry
            if entry is not None and entry.base == base:
                _let_go(entry)
                site.entry = None


INHERITED = 0
SCOPED = 1
OWN = 2


def _ask_const(how, klass, mid):
    rid = rubycall.const_rid(mid)
    if how == INHERITED:
        return HeldValue(boot.const_get(klass, rid))
    if how == SCOPED:
        return HeldValue(boot.const_get_from(klass, rid))
    return HeldValue(boot.const_at(klass, rid))


def _const_signals(how, klass, mid):
    return const_names.of(mid), class_cell(klass)


def _same_value(a, b):
    return a.value == b.value


constants = answers.table('constant', _ask_const, _const_signals, [1],
                          _same_value, _let_go, reenters=True)
gcroots.state.constants = constants


def const_get(klass, mid):
    return constants.find(INHERITED, klass, mid).value


def const_get_from(klass, mid):
    return constants.find(SCOPED, klass, mid).value


def const_at(klass, mid):
    return constants.find(OWN, klass, mid).value


@dont_look_inside
def const_set(klass, mid, v):
    boot.const_set(klass, rubycall.rid(mid), v)
