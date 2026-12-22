from __future__ import absolute_import

from rpython.rlib import rgc

from rpyyarv import boot
from rpyyarv.boot import native
from rpyyarv import debug
from rpyyarv import host_effects
from rpyyarv import gcroots
from rpyyarv.host_callee import make_host_entry
from rpyyarv.memo import make_memo, make_partitioned_memo
from rpyyarv.residency import make_residency
from rpyyarv.site_resolution import make_site_resolver
from rpyyarv.specialization import make_ladder
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv import rubycall
from rpyyarv import threading
from rpyyarv.rlib import (always_inline, dont_look_inside, elidable,
                          isconstant, not_in_trace, specialize, we_are_jitted)
from rpyyarv.dispatch.refine import note_refined_name, bump_refinements
from rpyyarv.dispatch.core import (lookup, lookup_opaque, own_lookup, registry, MethodEntry, Version,
                                   bump_name, name_version,
                                   bump_class, bump_singleton, class_version, class_cell,
                                   singleton_cells, _class_bucket)


class _Owners(object):
    def __init__(self):
        self.tab = {}
        self.shown = {}
        self.intact = {}
        self.stab = {}
        self.smtab = {}
        self.atab = {}
        self.rtab = {}
        self.ktab = {}
        self.by_mid = {}
        self.by_sup = {}
        self.by_sym = {}
        self.res = {}
        self.res_by_mid = {}
        self.cres = None
        self.invalidations = 0
        self.skipped = 0


owners = _Owners()


class _InvalidationScope(object):
    _immutable_fields_ = ['method_global?', 'class_global?']

    def __init__(self):
        self.method_global = False
        self.class_global = False


invalidation_scope = _InvalidationScope()


class _Invalidations(object):

    def __init__(self):
        self.hook = None


invalidations = _Invalidations()


def set_invalidation_hook(hook):
    invalidations.hook = hook


class Install(object):
    _immutable_fields_ = ['klass', 'rid', 'replaced']

    def __init__(self, klass, rid, replaced):
        self.klass = klass
        self.rid = rid
        self.replaced = replaced

    def announces(self, rid):
        return rid == self.rid and \
            boot.method_def(self.klass, rid) == self.replaced


class _OwnInstall(object):
    def __init__(self):
        self.now = None


own_install = _OwnInstall()


def method_state_changed(klass, rid):
    host_effects.witness.invalidated()
    own_rid = boot.as_signed(rid)
    own_klass = boot.as_signed(klass)
    if own_klass != 0 and own_rid != 0 and boot.is_refinement(own_klass):
        _refinement_changed(own_rid)
    install = own_install.now
    if install is not None and install.announces(own_rid):
        owners.skipped += 1
        return
    debug.count_invalidation(own_klass, own_rid)
    _drop_redefined(own_klass, own_rid)
    mid = rubycall.mid_of_rid(own_rid) if own_rid != 0 else rubycall.NO_MID
    if mid != rubycall.NO_MID:
        invalidate_for(mid, heirless(own_klass))
    elif own_klass != 0:
        invalidate_class(own_klass)
    else:
        invalidate_owners()


def _refinement_changed(rid):
    mid = rubycall.mid_of_rid(rid)
    if mid == rubycall.NO_MID:
        mid = rubycall.intern_rid(rid)
    if mid != rubycall.NO_MID:
        note_refined_name(mid)
    bump_refinements()


@dont_look_inside
def _drop_redefined(klass, rid):
    if rid == 0:
        return
    table = registry.methods.get(klass, None)
    if table is None:
        return
    mid = rubycall.mid_of_rid(rid)
    if mid != rubycall.NO_MID and mid in table:
        del table[mid]


OWNER_UNKNOWN = -1
VISI_PRIVATE = 1
VISI_PROTECTED = 2


def _note_key(index, name, klass):
    if name in index:
        index[name].append(klass)
    else:
        index[name] = [klass]


LOOKUP_PENDING = MethodEntry(None, False)
LOOKUP_MISS = MethodEntry(None, False)


@elidable
def resolved(klass, mid, version, nversion):
    table = owners.res.get(klass, None)
    if table is None:
        return LOOKUP_PENDING
    return table.get(mid, LOOKUP_PENDING)


_HAVE_ENTRY = 1
_HAVE_OWNER = 2
_HAVE_ANSWER = 1
target_memo = make_memo(6, 14)()
known_memo = make_memo(8, 10, False)()
name_memo = make_memo(8, 10, False)()
entry_memos = make_partitioned_memo(3, 7, True)()
owner_memos = make_partitioned_memo(3, 7, False)()
site_memos = make_partitioned_memo(3, 7, True)()
attr_memos = make_partitioned_memo(3, 7, False)()


def memo_stats():
    return [('target', target_memo.stats()),
            ('known', known_memo.stats()), ('name', name_memo.stats()),
            ('entry', entry_memos.stats()), ('owner', owner_memos.stats()),
            ('site', site_memos.stats()), ('attr', attr_memos.stats())]


def keep_memo_census():
    target_memo.keep_census()
    known_memo.keep_census()
    name_memo.keep_census()


def memo_shapes():
    return [('target', target_memo.shape()),
            ('known', known_memo.shape()), ('name', name_memo.shape()),
            ('entry', entry_memos.shape()), ('owner', owner_memos.shape()),
            ('site', site_memos.shape()), ('attr', attr_memos.shape())]


def settle_memos():
    target_memo.settle()
    known_memo.settle()
    name_memo.settle()


def memo_census():
    return [('target', target_memo.census_counts()),
            ('known', known_memo.census_counts()),
            ('name', name_memo.census_counts())]


def forget_memos():
    target_memo.forget_all()
    known_memo.forget_all()
    name_memo.forget_all()
    entry_memos.forget_all()
    owner_memos.forget_all()
    site_memos.forget_all()
    attr_memos.forget_all()


@dont_look_inside
def _miss_entry_memo(memo, klass, mid):
    got = resolved(klass, mid, registry.version, name_version(mid))
    if got is LOOKUP_PENDING:
        entry = lookup_opaque(klass, mid)
    else:
        entry = None if got is LOOKUP_MISS else got
    if klass != 0:
        memo.keep_ref(klass, entry)
    return entry


@dont_look_inside
def _probe_entry_memo(memo, klass, mid):
    slot = memo.probe(klass)
    if slot >= 0:
        return memo.ref_at(slot)
    return _miss_entry_memo(memo, klass, mid)


@always_inline
def entry_memo_lookup(klass, mid):
    return _probe_entry_memo(entry_memos.for_key(mid), klass, mid)


@dont_look_inside
def memo_lookup(klass, mid):
    if target_memo.due:
        return LOOKUP_PENDING
    e = target_memo.find(klass, mid, _HAVE_ENTRY)
    if e >= 0:
        return target_memo.ref_at(e)
    got = resolved(klass, mid, registry.version, name_version(mid))
    if got is LOOKUP_PENDING:
        return got
    entry = None if got is LOOKUP_MISS else got
    target_memo.keep_ref(klass, mid, _HAVE_ENTRY, entry)
    return entry


@dont_look_inside
def keep_resolved(klass, mid, entry):
    table = owners.res.get(klass, None)
    if table is None:
        table = {}
        owners.res[klass] = table
        gcroots.register_class(klass)
    table[mid] = LOOKUP_MISS if entry is None else entry
    _note_key(owners.res_by_mid, mid, klass)


class _Receiver(object):
    def __init__(self, klass, entry):
        self.update(klass, entry)

    def update(self, klass, entry):
        self.klass = klass
        self.entry = entry
        self.cell = class_cell(klass)
        self.version = self.cell.version


_CORE_NAMES = 256
_RECEIVERS = 8


class _CoreSite(object):
    def __init__(self, mid):
        self.mid = mid
        self.table = [None] * _RECEIVERS


@always_inline
def _receiver(table, klass):
    slot = table[_class_bucket(klass) & (_RECEIVERS - 1)]
    if slot is not None and slot.klass == klass and slot.version is slot.cell.version:
        return slot.entry
    return LOOKUP_PENDING


def _remember(table, klass, entry):
    index = _class_bucket(klass) & (_RECEIVERS - 1)
    slot = table[index]
    if slot is None:
        table[index] = _Receiver(klass, entry)
    else:
        slot.update(klass, entry)


def core_resolved(klass, mid):
    sites = owners.cres
    if sites is not None:
        site = sites[mid & (_CORE_NAMES - 1)]
        if site is not None and site.mid == mid:
            return _receiver(site.table, klass)
    return LOOKUP_PENDING


@dont_look_inside
def keep_core(klass, mid, entry):
    sites = owners.cres
    if sites is None:
        sites = [None] * _CORE_NAMES
        owners.cres = sites
    index = mid & (_CORE_NAMES - 1)
    site = sites[index]
    if site is None or site.mid != mid:
        site = _CoreSite(mid)
        sites[index] = site
    gcroots.register_class(klass)
    _remember(site.table, klass, entry)


class _SharedTarget(object):
    _immutable_fields_ = ['left', 'right']

    def __init__(self, left, right):
        self.left = left
        self.right = right

    def match(self, klass, mid):
        entry = lookup(self.left, mid)
        if entry is not None and entry is lookup(self.right, mid):
            if (klass == self.left) | (klass == self.right):
                return entry
        return None


_BY_CLASS = _SharedTarget(0, 0)


@elidable
def _specialization(site):
    if site.shared_target is None:
        choice = _BY_CLASS
        table = site.ic_more
        if (table is not None and site.ic_entry is not None and
                site.ic_version is registry.version and
                site.ic_name is name_version(site.mid) and
                site.ic_cls is site.ic_cell.version and
                not boot.weak_class_p(site.ic_klass)):
            other = None
            for slot in table:
                if slot is None or slot.version is not slot.cell.version:
                    continue
                if other is not None or slot.entry is not site.ic_entry:
                    other = None
                    break
                other = slot
            if other is not None and not boot.weak_class_p(other.klass):
                choice = _SharedTarget(site.ic_klass, other.klass)
        site.shared_target = choice
    return site.shared_target


BY_CLASS = 0
BY_TARGET = 1
SITE_CLASSES = 32
send_ladder = make_ladder([SITE_CLASSES])


@always_inline
def site_class(site, klass):
    if we_are_jitted():
        if send_ladder.level(site) == BY_CLASS:
            return send_ladder.key_int(site, BY_CLASS, klass)
        return klass
    send_ladder.observe(site, BY_CLASS, klass)
    return klass


@always_inline
def site_declines_class(site):
    return we_are_jitted() and send_ladder.level(site) != BY_CLASS


@always_inline
def site_lookup(site, klass, mid):
    if we_are_jitted():
        at = send_ladder.level(site)
        if at == BY_CLASS:
            if isconstant(site) and mid == site.mid and \
                    not isconstant(klass):
                pair = _specialization(site)
                if pair is not _BY_CLASS:
                    entry = pair.match(klass, mid)
                    if entry is not None:
                        return entry
            return lookup(send_ladder.key_int(site, BY_CLASS, klass), mid)
        entry = lookup(klass, mid)
        return send_ladder.key_ref(site, BY_TARGET, entry)
    send_ladder.observe(site, BY_CLASS, klass)
    if mid != site.mid:
        return lookup(klass, mid)
    return _cached_lookup(site, klass, mid)


@always_inline
def _cached_lookup(site, klass, mid):
    if site.ic_version is registry.version and site.ic_name is name_version(mid):
        if site.ic_klass != klass:
            return _other_receiver(site, klass)
        if site.ic_cls is site.ic_cell.version:
            return site.ic_entry

    return _fill_site(site, klass)


def _fill_site(site, klass):
    mid = site.mid
    entry = lookup(klass, mid)
    site.ic_more = None
    site.ic_entry = entry
    site.ic_klass = klass
    site.ic_version = registry.version
    site.ic_name = name_version(mid)
    site.ic_cell = class_cell(klass)
    site.ic_cls = site.ic_cell.version
    return entry


def _other_receiver(site, klass):
    table = site.ic_more
    if table is None:
        table = [None] * _RECEIVERS
        site.ic_more = table
    entry = _receiver(table, klass)
    if entry is LOOKUP_PENDING:
        entry = lookup(klass, site.mid)
        _remember(table, klass, entry)
    return entry


def _drop_resolved(tables, by_mid, mid, only):
    klasses = by_mid.get(mid, None)
    if klasses is None:
        return
    for klass in klasses:
        table = tables.get(klass, None)
        if (only == 0 or klass == only) and table is not None \
                and mid in table:
            del table[mid]
    if only == 0:
        del by_mid[mid]


def invalidate_for(mid, only=0):
    if invalidation_scope.method_global:
        flush_trampoline_cache()
        invalidate_owners()
        return
    owners.skipped += 1
    _respond_protocol_changed(mid)
    entry_memos.forget_part(mid, only)
    owner_memos.forget_part(mid, only)
    site_memos.forget_part(mid, only)
    attr_memos.forget_part(mid, only)
    if mid in owners.res_by_mid or mid in owners.by_mid:
        target_memo.forget_all()
    _drop_resolved(owners.res, owners.res_by_mid, mid, only)
    if owners.cres is not None:
        owners.cres[mid & (_CORE_NAMES - 1)] = None
    sites.forget(mid, only)
    klasses = owners.by_mid.get(mid, None)
    if klasses is not None:
        for klass in klasses:
            if only != 0 and klass != only:
                continue
            if (klass, mid) in owners.tab:
                del owners.tab[(klass, mid)]
            if (klass, mid) in owners.shown:
                del owners.shown[(klass, mid)]
            if (klass, mid) in owners.intact:
                del owners.intact[(klass, mid)]
            if (klass, mid) in struct_slots.tab:
                del struct_slots.tab[(klass, mid)]
            if (klass, mid) in owners.atab:
                del owners.atab[(klass, mid)]
        if only == 0:
            del owners.by_mid[mid]
    pairs = owners.by_sup.get(mid, None)
    if pairs is not None:
        for klass, owner in pairs:
            if only != 0 and klass != only:
                continue
            if (klass, owner, mid) in owners.stab:
                del owners.stab[(klass, owner, mid)]
            if (klass, owner, mid) in owners.smtab:
                del owners.smtab[(klass, owner, mid)]
        if only == 0:
            del owners.by_sup[mid]
    sym = rubycall.sym_value(mid)
    syms = owners.by_sym.get(sym, None)
    if syms is not None:
        for klass in syms:
            if (only == 0 or klass == only) and (klass, sym) in owners.rtab:
                del owners.rtab[(klass, sym)]
        if only == 0:
            del owners.by_sym[sym]
            registry.version = Version()
    if only != 0:
        bump_singleton(only)
    else:
        bump_name(mid)
    flush_trampoline_cache()


def _purge_tables():
    if owners.cres is None and len(owners.tab) == 0 and len(owners.stab) == 0 \
            and len(owners.intact) == 0 \
            and len(owners.smtab) == 0 and len(owners.atab) == 0 \
            and len(owners.rtab) == 0 and len(owners.ktab) == 0 \
            and len(owners.res) == 0 and sites.size() == 0:
        return False
    forget_memos()
    sites.clear()
    owners.tab = {}
    owners.shown = {}
    owners.intact = {}
    owners.stab = {}
    owners.smtab = {}
    owners.atab = {}
    owners.rtab = {}
    owners.ktab = {}
    owners.res = {}
    owners.res_by_mid = {}
    owners.cres = None
    owners.by_mid = {}
    owners.by_sup = {}
    owners.by_sym = {}
    return True


def heirless(klass):
    return klass if klass != 0 and boot.weak_class_p(klass) else 0


def invalidate_class(klass):
    if invalidation_scope.class_global:
        flush_trampoline_cache()
        invalidate_owners()
        return
    if not gcroots.seen_class(klass):
        owners.skipped += 1
        return
    bump_class(klass)
    if _purge_tables():
        owners.invalidations += 1
        if invalidations.hook is not None:
            invalidations.hook()
    flush_trampoline_cache()


def invalidate_owners():
    if not _purge_tables():
        return
    owners.invalidations += 1
    debug.note_invalidation(owners.invalidations)
    if invalidations.hook is not None:
        invalidations.hook()
    registry.version = Version()
    flush_trampoline_cache()


@elidable
def _owner_of(klass, mid, version, nversion, cversion):
    return owners.tab.get((klass, mid), OWNER_UNKNOWN)


@dont_look_inside
def _fill_owner(klass, mid):
    settle_memos()
    got = owners.tab.get((klass, mid), OWNER_UNKNOWN)
    if got != OWNER_UNKNOWN:
        return got
    owner = boot.method_owner(klass, rubycall.rid(mid))
    gcroots.register_class(klass)
    gcroots.register_class(owner)
    owners.tab[(klass, mid)] = owner
    _note_key(owners.by_mid, mid, klass)
    if own_lookup(owner, mid) is None:
        _fill_shown(klass, mid, owner)
    return owner


def _fill_shown(klass, mid, owner):
    rid = rubycall.rid(mid)
    entry = own_lookup(boot.shown_owner(klass, owner, rid), mid)
    if entry is None:
        return
    visibility = boot.method_visibility(klass, rid)
    owners.shown[(klass, mid)] = MethodEntry(
        entry.w_iseq, visibility == VISI_PRIVATE, entry.owner, entry.mid,
        entry.cref, entry.kind, entry.ivar, entry.lexical, entry.w_block,
        visibility == VISI_PROTECTED, entry.block_only, owner)


CORE_UNKNOWN = -1


@elidable
def _core_intact(klass, mid, version, nversion, cversion):
    return owners.intact.get((klass, mid), CORE_UNKNOWN)


def _fill_core_intact(klass, mid):
    gcroots.register_class(klass)
    owners.intact[(klass, mid)] = 1 if boot.basic_method_p(
        klass, rubycall.rid(mid)) else 0
    _note_key(owners.by_mid, mid, klass)


@not_in_trace
def _fill_core_untraced(klass, mid):
    _fill_core_intact(klass, mid)


def core_intact(klass, mid):
    got = _core_intact(klass, mid, registry.version, name_version(mid),
                       class_version(klass))
    if got == CORE_UNKNOWN:
        _fill_core_untraced(klass, mid)
        got = _core_intact(klass, mid, registry.version, name_version(mid),
                           class_version(klass))
    return got == 1


@not_in_trace
def _fill_untraced(klass, mid):
    if rubycall.rid_known(mid):
        _fill_owner(klass, mid)


@dont_look_inside
def _memo_owner(klass, mid):
    if target_memo.due:
        return OWNER_UNKNOWN
    e = target_memo.find(klass, mid, _HAVE_OWNER)
    if e >= 0:
        return target_memo.int_at(e)
    got = owners.tab.get((klass, mid), OWNER_UNKNOWN)
    if got != OWNER_UNKNOWN:
        target_memo.keep_int(klass, mid, _HAVE_OWNER, got)
    return got


@dont_look_inside
def _miss_owner_memo(memo, klass, mid):
    got = owners.tab.get((klass, mid), OWNER_UNKNOWN)
    if got == OWNER_UNKNOWN:
        got = _fill_owner(klass, mid)
    if klass != 0:
        memo.keep_int(klass, got)
    return got


@dont_look_inside
def _probe_owner_memo(memo, klass, mid):
    slot = memo.probe(klass)
    if slot >= 0:
        return memo.int_at(slot)
    return _miss_owner_memo(memo, klass, mid)


@always_inline
def owner_memo_lookup(klass, mid):
    return _probe_owner_memo(owner_memos.for_key(mid), klass, mid)


def owner_of(klass, mid):
    if we_are_jitted() and not isconstant(klass):
        if isconstant(mid):
            return owner_memo_lookup(klass, mid)
        got = _memo_owner(klass, mid)
        if got == OWNER_UNKNOWN:
            got = _fill_owner(klass, mid)
        return got
    got = _owner_of(klass, mid, registry.version, name_version(mid),
                    class_version(klass))
    if got == OWNER_UNKNOWN:
        got = _fill_owner(klass, mid)
    return got


RESPONDS_UNKNOWN = -2
RESPONDS_RECV = -1
RESPONDS_MISSING = 2
RESPOND_PROTOCOL = [symbols.intern('respond_to?'),
                    symbols.intern('respond_to_missing?')]


class _RespondState(object):
    _immutable_fields_ = ['version?']

    def __init__(self):
        self.version = Version()


respond_state = _RespondState()


def _respond_protocol_changed(mid):
    for m in RESPOND_PROTOCOL:
        if m == mid:
            owners.rtab = {}
            owners.by_sym = {}
            respond_state.version = Version()


@elidable
def _responds(klass, sym, version, cversion, rversion):
    return owners.rtab.get((klass, sym), RESPONDS_UNKNOWN)


@dont_look_inside
def _fill_responds(klass, sym):
    got = owners.rtab.get((klass, sym), RESPONDS_UNKNOWN)
    if got != RESPONDS_UNKNOWN:
        return got
    if (sym & value.SYMBOL_MASK) == value.SYMBOL_FLAG:
        rubycall.rid(symbols.intern(boot.sym_of(sym)))
    got = boot.responds(klass, sym)
    gcroots.register_class(klass)
    gcroots.register_class(sym)
    owners.rtab[(klass, sym)] = got
    _note_key(owners.by_sym, sym, klass)
    return got


def responds(klass, sym):
    got = _responds(klass, sym, registry.version, class_version(klass),
                    respond_state.version)
    if got == RESPONDS_UNKNOWN:
        got = _fill_responds(klass, sym)
    return got


class _SymNames(object):
    def __init__(self):
        self.tab = {}


sym_names = _SymNames()


@elidable
def _sym_name(sym, version):
    return sym_names.tab.get(sym, 0)


@dont_look_inside
def _fill_sym_name(sym):
    settle_memos()
    got = sym_names.tab.get(sym, 0)
    if got != 0:
        return got
    v = boot.sym_name(sym)
    gcroots.pin_forever(v)
    sym_names.tab[sym] = v
    return v


@dont_look_inside
def _memo_sym_name(sym):
    if name_memo.due:
        return 0
    e = name_memo.find(sym, 0, _HAVE_ANSWER)
    if e >= 0:
        return name_memo.int_at(e)
    got = sym_names.tab.get(sym, 0)
    if got != 0:
        name_memo.keep_int(sym, 0, _HAVE_ANSWER, got)
    return got


def sym_name(sym):
    if we_are_jitted() and not isconstant(sym):
        got = _memo_sym_name(sym)
        if got == 0:
            got = _fill_sym_name(sym)
        return got
    got = _sym_name(sym, registry.version)
    if got == 0:
        got = _fill_sym_name(sym)
    return got


@elidable
def _kind_of(klass, target, version, cversion):
    return owners.ktab.get((klass, target), RESPONDS_UNKNOWN)


@dont_look_inside
def _fill_kind_of(klass, target):
    got = owners.ktab.get((klass, target), RESPONDS_UNKNOWN)
    if got != RESPONDS_UNKNOWN:
        return got
    got = boot.class_le(klass, target)
    gcroots.register_class(klass)
    gcroots.register_class(target)
    owners.ktab[(klass, target)] = got
    return got


@dont_look_inside
def memo_known(klass):
    e = known_memo.find(klass, 0, _HAVE_ANSWER)
    if e >= 0:
        return known_memo.int_at(e) != 0
    got = klass in registry.supers
    known_memo.keep_int(klass, 0, _HAVE_ANSWER, 1 if got else 0)
    return got


def kind_of(klass, target):
    got = _kind_of(klass, target, registry.version,
                   class_version(klass))
    if got == RESPONDS_UNKNOWN:
        got = _fill_kind_of(klass, target)
    return got


class _StructSlots(object):
    def __init__(self):
        self.tab = {}


struct_slots = _StructSlots()


@elidable
def _struct_index(klass, mid, version, nversion, cversion):
    return struct_slots.tab.get((klass, mid), IV_UNKNOWN)


@dont_look_inside
def _fill_struct_index(klass, mid):
    got = struct_slots.tab.get((klass, mid), IV_UNKNOWN)
    if got != IV_UNKNOWN:
        return got
    got = boot.struct_accessor(klass, rubycall.rid(mid))
    gcroots.register_class(klass)
    struct_slots.tab[(klass, mid)] = got
    _note_key(owners.by_mid, mid, klass)
    return got


def struct_member_index(klass, mid):
    got = _struct_index(klass, mid, registry.version, name_version(mid),
                        class_version(klass))
    if got == IV_UNKNOWN:
        got = _fill_struct_index(klass, mid)
    return got


ATTR_NONE = -1
NATIVE_BASE = -4


@elidable
def _cruby_attr(klass, mid, version, nversion, cversion):
    return owners.atab.get((klass, mid), IV_UNKNOWN)


@dont_look_inside
def _fill_cruby_attr(klass, mid):
    got = owners.atab.get((klass, mid), IV_UNKNOWN)
    if got != IV_UNKNOWN:
        return got
    writer = symbols.name_of(mid).endswith('=')
    r = boot.attr_ivar(klass, rubycall.rid(mid), 1 if writer else 0)
    got = ATTR_NONE
    if r != 0:
        ivar = rubycall.intern_rid(r if r > 0 else -r)
        if ivar != rubycall.NO_MID:
            got = ivar * 4 + (2 if r < 0 else 0) + (1 if writer else 0)
    else:
        n = native.index(klass, rubycall.rid(mid))
        if n != 0:
            got = NATIVE_BASE - (n - 1)
    gcroots.register_class(klass)
    owners.atab[(klass, mid)] = got
    _note_key(owners.by_mid, mid, klass)
    return got


@dont_look_inside
def _miss_attr_memo(memo, klass, mid):
    got = owners.atab.get((klass, mid), IV_UNKNOWN)
    if got == IV_UNKNOWN:
        got = _fill_cruby_attr(klass, mid)
    if klass != 0:
        memo.keep_int(klass, got)
    return got


@dont_look_inside
def _probe_attr_memo(memo, klass, mid):
    slot = memo.probe(klass)
    if slot >= 0:
        return memo.int_at(slot)
    return _miss_attr_memo(memo, klass, mid)


@always_inline
def attr_memo_lookup(klass, mid):
    return _probe_attr_memo(attr_memos.for_key(mid), klass, mid)


def cruby_attr(klass, mid):
    if we_are_jitted() and isconstant(mid) and not isconstant(klass):
        return attr_memo_lookup(klass, mid)
    got = _cruby_attr(klass, mid, registry.version, name_version(mid),
                      class_version(klass))
    if got == IV_UNKNOWN:
        got = _fill_cruby_attr(klass, mid)
    return got


class _PinnedEntries(object):
    def __init__(self):
        self.tab = {}


pinned_entries = _PinnedEntries()


@dont_look_inside
def _resolve_callee(klass, mid):
    cme = boot.send_entry(klass, rubycall.rid(mid))
    if cme == 0:
        debug.note_host_why(klass, mid)
    elif debug.coverage.enabled:
        debug.note_host_iseq(klass, mid, boot.entry_iseq_kind(cme))
    gcroots.register_class(klass)
    return cme


def _retain_callee(cme):
    if cme not in pinned_entries.tab:
        pinned_entries.tab[cme] = None
        gcroots.pin_forever(cme)


@dont_look_inside
def _resolve_super_entry(klass, owner, mid):
    expect = _fill_super_owner(klass, owner, mid)
    gcroots.register_class(klass)
    gcroots.register_class(owner)
    if expect == value.Q_NIL:
        return 0
    return boot.super_entry(klass, owner, rubycall.rid(mid), expect)


SEND_ENTRY = 0
SUPER_ENTRY = 1


def _resolve_method_site(kind, key, name, qual):
    if kind == SEND_ENTRY:
        return _resolve_callee(key, name)
    return _resolve_super_entry(key, qual, name)


def _retain_method_site(kind, handle):
    _retain_callee(handle)


@dont_look_inside
def _guest_of(kind, key, name, qual, handle, token):
    rid = boot.entry_original_id(handle)
    if rid != rubycall.rid(name):
        debug.note_round_trip(key, name, kind, 'renamed')
        return None
    found, entry = trampoline_entry(rid, boot.entry_owner(handle), token, key)
    if found != name or entry is None:
        debug.note_round_trip(key, name, kind, 'no guest entry')
        return None
    debug.note_round_trip(key, name, kind, 'resident' if
                          boot.entry_public(handle) else 'resident private')
    return entry


_reside, residency = make_residency(boot.entry_guest_def, _guest_of,
                                    boot.entry_public)
sites = make_site_resolver(_resolve_method_site, _retain_method_site,
                           _reside)
callees = make_host_entry(rubycall.call_entry_words,
                          rubycall.call_entry_vector)


@dont_look_inside
def _miss_site_memo(memo, klass, mid):
    got = sites.find(SEND_ENTRY, klass, mid, 0, registry.version,
                     name_version(mid), class_version(klass))
    if klass != 0:
        memo.keep_ref(klass, got)
    return got


@dont_look_inside
def _probe_site_memo(memo, klass, mid):
    slot = memo.probe(klass)
    if slot >= 0:
        return memo.ref_at(slot)
    return _miss_site_memo(memo, klass, mid)


@always_inline
def site_memo_lookup(klass, mid):
    return _probe_site_memo(site_memos.for_key(mid), klass, mid)


def host_callee(klass, mid):
    if we_are_jitted() and isconstant(mid) and not isconstant(klass):
        return site_memo_lookup(klass, mid)
    return sites.find(SEND_ENTRY, klass, mid, 0, registry.version,
                      name_version(mid), class_version(klass))


def super_callee(klass, owner, mid):
    return sites.find(SUPER_ENTRY, klass, mid, owner, registry.version,
                      name_version(mid), class_version(klass))


@always_inline
def resident_entry(site, klass, mid, explicit, has_block):
    if not guest_named(mid):
        return None
    return resident_for(site_class(site, klass), mid, explicit, has_block)


@always_inline
def resident_for(klass, mid, explicit, has_block):
    if not guest_named(mid) or rubycall.has_send_policy(mid):
        return None
    entry = residency.resident(host_callee(klass, mid), explicit)
    if entry is not None and skips_send(entry, klass, has_block):
        return None
    if entry is not None:
        debug.count_resident(mid)
    return entry


@always_inline
def resident_super(klass, owner, mid, has_block):
    if not guest_named(mid):
        return None
    entry = residency.resident(super_callee(klass, owner, mid), False)
    if entry is not None and skips_send(entry, klass, has_block):
        return None
    if entry is not None:
        debug.count_resident(mid)
    return entry


class _CvarState(object):
    _immutable_fields_ = ['version?']

    def __init__(self):
        self.version = Version()


cvar_state = _CvarState()
CVAR_HOLDER = 0


@dont_look_inside
def _resolve_cvar_site(kind, key, name, qual):
    holder = boot.cvar_holder(key, rubycall.rid(name))
    gcroots.register_class(key)
    return holder


def _retain_cvar_site(kind, holder):
    gcroots.register_class(holder)


cvar_sites = make_site_resolver(_resolve_cvar_site, _retain_cvar_site)


def cvar_holder(base, mid):
    return cvar_sites.find(CVAR_HOLDER, base, mid, 0, cvar_state.version,
                           cvar_state.version, class_version(base))


def cvar_state_changed():
    host_effects.witness.invalidated()
    cvar_state.version = Version()
    cvar_sites.clear()


@elidable
def _super_owner(klass, owner, mid, version, nversion, cversion):
    return owners.stab.get((klass, owner, mid), OWNER_UNKNOWN)


@dont_look_inside
def _fill_super_owner(klass, owner, mid):
    got = owners.stab.get((klass, owner, mid), OWNER_UNKNOWN)
    if got != OWNER_UNKNOWN:
        return got
    found = boot.super_owner(klass, owner, rubycall.rid(mid))
    gcroots.register_class(klass)
    gcroots.register_class(owner)
    gcroots.register_class(found)
    owners.stab[(klass, owner, mid)] = found
    if mid in owners.by_sup:
        owners.by_sup[mid].append((klass, owner))
    else:
        owners.by_sup[mid] = [(klass, owner)]
    return found


def super_owner(klass, owner, mid):
    got = _super_owner(klass, owner, mid, registry.version,
                       name_version(mid), class_version(klass))
    if got == OWNER_UNKNOWN:
        got = _fill_super_owner(klass, owner, mid)
    return got


@elidable
def _super_method(klass, owner, mid, version, nversion, cversion):
    return owners.smtab.get((klass, owner, mid), 0)


@dont_look_inside
def _fill_super_method(klass, owner, mid):
    m = owners.smtab.get((klass, owner, mid), 0)
    if m != 0:
        return m
    m = boot.super_method(klass, owner, rubycall.rid(mid))
    gcroots.pin_forever(m)
    owners.smtab[(klass, owner, mid)] = m
    if mid in owners.by_sup:
        owners.by_sup[mid].append((klass, owner))
    else:
        owners.by_sup[mid] = [(klass, owner)]
    return m


def super_method(klass, owner, mid):
    m = _super_method(klass, owner, mid, registry.version,
                      name_version(mid), class_version(klass))
    if m == 0:
        m = _fill_super_method(klass, owner, mid)
    return m


class _StructArity(object):
    def __init__(self):
        self.tab = {}


struct_arities = _StructArity()

STRUCT_UNKNOWN = -2


@elidable
def _struct_arity(klass, version, cversion):
    return struct_arities.tab.get(klass, STRUCT_UNKNOWN)


@dont_look_inside
def _fill_struct_arity(klass):
    got = struct_arities.tab.get(klass, STRUCT_UNKNOWN)
    if got != STRUCT_UNKNOWN:
        return got
    got = boot.struct_arity(klass)
    gcroots.register_class(klass)
    struct_arities.tab[klass] = got
    return got


def struct_arity(klass):
    got = _struct_arity(klass, registry.version, class_version(klass))
    if got == STRUCT_UNKNOWN:
        got = _fill_struct_arity(klass)
    return got


IV_UNKNOWN = -3


@dont_look_inside
def classes_gone(n):
    acquired = threading.enter_callback()
    try:
        if rubycall.stress.purge:
            rgc.collect(0)
        _forget_classes(n)
    finally:
        threading.leave_callback(acquired)


@specialize.call_location()
def _drop_pairs(tab, dead):
    keys = []
    for key in tab:
        if key[0] in dead or key[1] in dead:
            keys.append(key)
    for key in keys:
        del tab[key]


def _drop_listed(index, dead):
    names = []
    for name in index:
        names.append(name)
    for name in names:
        index[name] = [k for k in index[name] if k not in dead]


def _forget_classes(n):
    forget_memos()
    dead = {}
    dropped = {}
    i = 0
    while i < n:
        k = boot.gone_class(i)
        dead[k] = None
        gcroots.forget_class(k)
        cell = singleton_cells.tab.get(k, None)
        if cell is not None:
            del singleton_cells.tab[k]
            cell.version = Version()
        table = registry.methods.get(k, None)
        if table is not None:
            del registry.methods[k]
            for entry in table.values():
                dropped[entry] = None
        if k in registry.supers:
            del registry.supers[k]
        if k in owners.res:
            del owners.res[k]
        if k in struct_arities.tab:
            del struct_arities.tab[k]
        forget_const_base(k)
        i += 1
    if len(dropped) > 0:
        registry.defs.discard(dropped)
    _drop_pairs(owners.tab, dead)
    _drop_pairs(owners.shown, dead)
    _drop_pairs(owners.intact, dead)
    _drop_pairs(owners.rtab, dead)
    _drop_pairs(owners.ktab, dead)
    _drop_pairs(struct_slots.tab, dead)
    _drop_pairs(owners.atab, dead)
    sites.forget_keys(dead)
    cvar_sites.forget_keys(dead)
    skeys = []
    for skey in owners.stab:
        if skey[0] in dead:
            skeys.append(skey)
    for skey in skeys:
        del owners.stab[skey]
    skeys = []
    for skey in owners.smtab:
        if skey[0] in dead:
            skeys.append(skey)
    for skey in skeys:
        del owners.smtab[skey]
    _drop_listed(owners.by_mid, dead)
    _drop_listed(owners.by_sym, dead)
    _drop_listed(owners.res_by_mid, dead)
    mids = []
    for mid in owners.by_sup:
        mids.append(mid)
    for mid in mids:
        owners.by_sup[mid] = [p for p in owners.by_sup[mid]
                              if p[0] not in dead]
    i = 0
    while i < _TC_SIZE:
        if _tc_klasses[i] in dead:
            _tc_klasses[i] = 0
        i += 1


from rpyyarv.dispatch.trampoline import (flush_trampoline_cache, _TC_SIZE,
                                         _tc_klasses, trampoline_entry,
                                         guest_named)
from rpyyarv.dispatch.core import skips_send
from rpyyarv.dispatch.consts import forget_const_base
