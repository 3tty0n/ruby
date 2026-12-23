from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import host_effects
from rpyyarv import rubycall
from rpyyarv.rlib import elidable, dont_look_inside
from rpyyarv.dispatch.core import Version


class CachedValue(object):
    _immutable_fields_ = ['value']

    def __init__(self, v):
        self.value = v
        self.live = True
        self.root_slot = -1


class ConstEntry(CachedValue):
    pass


class SiteEntry(CachedValue):
    _immutable_fields_ = ['base']

    def __init__(self, base, v):
        CachedValue.__init__(self, v)
        self.base = base


SITE_POLY = SiteEntry(0, 0)
SITE_POLY.live = False


class ConstSite(object):
    _immutable_fields_ = ['entry?']

    def __init__(self):
        self.entry = None


class _Consts(object):
    def __init__(self):
        self.tab = {}
        self.attab = {}
        self.ftab = {}
        self.rooted = {}
        self.by_name = {}
        self.entries = []
        self.dead = 0


consts = _Consts()
gcroots.state.const_cache = consts


def _track(entry):
    entry.root_slot = gcroots.add_const_root(entry.value)
    consts.entries.append(entry)


def _retire(entry):
    if entry.live:
        entry.live = False
        if entry.root_slot >= 0:
            gcroots.clear_const_root(entry.root_slot)
            entry.root_slot = -1
        consts.dead += 1


def _prune_entries():
    if consts.dead * 2 < len(consts.entries):
        return
    live = []
    i = 0
    while i < len(consts.entries):
        if consts.entries[i].live:
            live.append(consts.entries[i])
        i += 1
    consts.entries = live
    consts.dead = 0


CONST_BUCKETS = 1024


class _ConstCell(object):
    _immutable_fields_ = ['version?']

    def __init__(self):
        self.version = Version()


class _ConstNames(object):
    _immutable_fields_ = ['cells[*]']

    def __init__(self):
        self.cells = [_ConstCell() for _ in range(CONST_BUCKETS)]


const_names = _ConstNames()


def const_name_version(mid):
    return const_names.cells[mid & (CONST_BUCKETS - 1)].version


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


const_invalidations = _Invalidations()


class _ConstScope(object):
    _immutable_fields_ = ['global_?']

    def __init__(self):
        self.global_ = False


const_invalidation_scope = _ConstScope()


def _invalidate_all_consts():
    i = 0
    while i < len(consts.entries):
        _retire(consts.entries[i])
        i += 1
    consts.tab = {}
    consts.attab = {}
    consts.ftab = {}
    for sites in consts.by_name.values():
        i = 0
        while i < len(sites):
            if sites[i].entry is not None:
                sites[i].entry = None
            i += 1
    _prune_entries()
    i = 0
    while i < CONST_BUCKETS:
        const_names.cells[i].version = Version()
        i += 1
    const_invalidations.count += 1


def _drop_named(tab, mid):
    dead = []
    for key in tab:
        if key[1] == mid:
            dead.append(key)
    i = 0
    while i < len(dead):
        _retire(tab[dead[i]])
        del tab[dead[i]]
        i += 1


def invalidate_consts(rid):
    host_effects.witness.note(host_effects.INVALIDATIONS)
    if const_invalidation_scope.global_:
        _invalidate_all_consts()
        return
    mid = rubycall.mid_of_rid(boot.as_signed(rid))
    if mid == rubycall.NO_MID:
        const_invalidations.skipped += 1
        return
    _drop_named(consts.tab, mid)
    _drop_named(consts.attab, mid)
    _drop_named(consts.ftab, mid)
    sites = consts.by_name.get(mid, None)
    if sites is not None:
        i = 0
        while i < len(sites):
            if sites[i].entry is not None:
                _retire(sites[i].entry)
                sites[i].entry = None
            i += 1
    const_names.cells[mid & (CONST_BUCKETS - 1)].version = Version()
    _prune_entries()
    const_invalidations.count += 1


def const_site(site):
    return site.entry


@dont_look_inside
def const_site_fill(site, base, v):
    entry = site.entry
    if entry is None:
        root_base(base)
        site.entry = SiteEntry(base, v)
        _track(site.entry)
    elif entry is not SITE_POLY:
        _retire(entry)
        site.entry = SITE_POLY


def root_base(v):
    if v not in consts.rooted:
        consts.rooted[v] = None
        gcroots.register_class(v)


def _drop_base(tab, base):
    dead = []
    for key in tab:
        if key[0] == base:
            dead.append(key)
    for key in dead:
        _retire(tab[key])
        del tab[key]
        const_names.cells[key[1] & (CONST_BUCKETS - 1)].version = Version()


def forget_const_base(base):
    if base not in consts.rooted:
        return
    del consts.rooted[base]
    _drop_base(consts.tab, base)
    _drop_base(consts.attab, base)
    _drop_base(consts.ftab, base)
    for sites in consts.by_name.values():
        for site in sites:
            entry = site.entry
            if entry is not None and entry.base == base:
                _retire(entry)
                site.entry = None
    _prune_entries()


@elidable
def _const_cached(klass, mid, version):
    return consts.tab.get((klass, mid), None)


def const_get(klass, mid):
    entry = _const_cached(klass, mid, const_name_version(mid))
    if entry is None:
        entry = _const_fill(klass, mid)
    return entry.value


@elidable
def _const_from_cached(klass, mid, version):
    return consts.ftab.get((klass, mid), None)


def const_get_from(klass, mid):
    entry = _const_from_cached(klass, mid, const_name_version(mid))
    if entry is None:
        entry = _const_from_fill(klass, mid)
    return entry.value


@dont_look_inside
def _const_from_fill(klass, mid):
    entry = consts.ftab.get((klass, mid), None)
    if entry is not None:
        return entry
    entry = ConstEntry(boot.const_get_from(klass, rubycall.const_rid(mid)))
    root_base(klass)
    consts.ftab[(klass, mid)] = entry
    _track(entry)
    return entry


@elidable
def _const_at_cached(klass, mid, version):
    return consts.attab.get((klass, mid), None)


def const_at(klass, mid):
    entry = _const_at_cached(klass, mid, const_name_version(mid))
    if entry is None:
        entry = _const_at_fill(klass, mid)
    return entry.value


@dont_look_inside
def _const_at_fill(klass, mid):
    entry = consts.attab.get((klass, mid), None)
    if entry is not None:
        return entry
    entry = ConstEntry(boot.const_at(klass, rubycall.const_rid(mid)))
    root_base(klass)
    consts.attab[(klass, mid)] = entry
    _track(entry)
    return entry


@dont_look_inside
def _const_fill(klass, mid):
    entry = consts.tab.get((klass, mid), None)
    if entry is not None:
        return entry
    entry = ConstEntry(boot.const_get(klass, rubycall.const_rid(mid)))
    root_base(klass)
    consts.tab[(klass, mid)] = entry
    _track(entry)
    return entry


@dont_look_inside
def const_set(klass, mid, v):
    boot.const_set(klass, rubycall.rid(mid), v)
