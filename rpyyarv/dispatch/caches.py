"""Elidable lookup caches: owner, respond_to?, kind_of?, struct, ivar slot."""
from __future__ import absolute_import

from rpython.rlib import rgc

from rpyyarv import boot
from rpyyarv.boot import native
from rpyyarv import debug
from rpyyarv import host_effects
from rpyyarv import gcroots
from rpyyarv.host_callee import make_host_entry
from rpyyarv.site_resolution import make_site_resolver
from rpyyarv.specialization import make_ladder
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv import rubycall
from rpyyarv import threading
from rpyyarv.rlib import (always_inline, dont_look_inside, elidable,
                          isconstant, not_in_trace, we_are_jitted)
from rpyyarv.dispatch.refine import note_refined_name, bump_refinements
from rpyyarv.dispatch.core import (lookup, registry, MethodEntry, Version,
                                   bump_name, name_version,
                                   bump_class, bump_singleton, class_version, class_cell,
                                   singleton_cells, _class_bucket)


class _Owners(object):
    # Tagged by registry.version: one quasi-immutable, one guard.
    def __init__(self):
        self.tab = {}       # (klass VALUE, mid) -> owning module VALUE
        self.stab = {}      # the same, for the module above that one
        self.smtab = {}     # stab's keys -> the UnboundMethod super calls
        self.atab = {}      # tab's keys -> a CRuby attr method's ivar
        self.rtab = {}  # (klass VALUE, Symbol VALUE) -> respond_to? per inst
        self.ktab = {}  # (klass VALUE, module VALUE) -> kind_of? per instance
        # Which cached answers name each mid, so a def drops those and
        # leaves every other name's answers standing.
        self.by_mid = {}    # mid -> [klass, ...] keys held in tab
        self.by_sup = {}    # mid -> [(klass, owner), ...] keys held in stab
        self.by_sym = {}    # respond_to? Symbol -> [klass, ...] keys in rtab
        # lookup's own answer, so a repeat send skips the ancestor walk.
        self.res = {}       # klass VALUE -> {mid: MethodEntry}
        self.res_by_mid = {}   # mid -> [klass, ...] keys held in res
        # The same for lookup_core, which every core operator asks first.
        self.cres = None
        self.invalidations = 0
        self.skipped = 0


owners = _Owners()


class _InvalidationScope(object):
    """Ablation switch: fall back to invalidating the whole cache."""
    # Quasi-immutable: startup writes it once, so the read folds away.
    _immutable_fields_ = ['method_global?', 'class_global?']

    def __init__(self):
        self.method_global = False
        self.class_global = False


invalidation_scope = _InvalidationScope()


class _Invalidations(object):
    """interp.install() puts the JIT's eagerness controller here."""

    def __init__(self):
        self.hook = None


invalidations = _Invalidations()


def set_invalidation_hook(hook):
    invalidations.hook = hook


class _OwnHook(object):
    """Depth of our own trampoline installs, which CRuby reports back to us."""
    def __init__(self):
        self.depth = 0
        # The name being installed; only a report for it is ours to skip.
        self.rid = 0


own_hook = _OwnHook()


def method_state_changed(klass, rid):
    """CRuby cleared its method cache. If our own def caused it, the precise
    invalidate_for has already run; anything else is someone else's change.
    A method_added hook can define or include under us, so only a report that
    names what we are installing may be skipped."""
    host_effects.witness.invalidated()
    own_rid = boot.as_signed(rid)
    own_klass = boot.as_signed(klass)
    if own_klass != 0 and own_rid != 0 and boot.is_refinement(own_klass):
        # Our own defs too: a refinement gaining a method changes what a
        # `using` scope resolves, and the name joins the refined set.
        _refinement_changed(own_rid)
    if own_hook.depth > 0 and own_rid != 0 and own_rid == own_hook.rid:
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
    """CRuby redefined rid on klass behind us, so our entry describes a method
    that no longer exists; drop it and let lookup fall through to CRuby's."""
    if rid == 0:
        return
    table = registry.methods.get(klass, None)
    if table is None:
        return
    mid = rubycall.mid_of_rid(rid)
    if mid != rubycall.NO_MID and mid in table:
        del table[mid]


OWNER_UNKNOWN = -1


def _note_key(index, name, klass):
    """Which classes hold a cached answer for this name."""
    if name in index:
        index[name].append(klass)
    else:
        index[name] = [klass]


# A walk that has not run yet, and one that ran and found nothing.
LOOKUP_PENDING = MethodEntry(None, False)
LOOKUP_MISS = MethodEntry(None, False)


@elidable
def resolved(klass, mid, version, nversion):
    """The cached answer, LOOKUP_PENDING when the walk still owes one."""
    table = owners.res.get(klass, None)
    if table is None:
        return LOOKUP_PENDING
    return table.get(mid, LOOKUP_PENDING)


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


# Off-trace core operators have fixed names but no W_CallInfo. Give
# each hot name the same bounded receiver cache as a polymorphic send.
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
    """A profile hint, never authority to call a previously seen method."""
    _immutable_fields_ = ['left', 'right']

    def __init__(self, left, right):
        self.left = left
        self.right = right

    def match(self, klass, mid):
        # Both lookups fold under the existing registry, name and class
        # dependencies. A redefinition may split or reunite the targets.
        entry = lookup(self.left, mid)
        if entry is not None and entry is lookup(self.right, mid):
            # One guard on membership. Short-circuiting would split paths.
            if (klass == self.left) | (klass == self.right):
                return entry
        return None


_BY_CLASS = _SharedTarget(0, 0)


@elidable
def _specialization(site):
    """Freeze a hint at the first trace. Later PIC writes never kill code."""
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
                # Check lifetime before inspecting a possibly dead singleton.
                if slot is None or slot.version is not slot.cell.version:
                    continue
                if other is not None or slot.entry is not site.ic_entry:
                    # More than two classes or a different target already
                    # observed. A pair would add a branch to the miss path.
                    other = None
                    break
                other = slot
            if other is not None and not boot.weak_class_p(other.klass):
                choice = _SharedTarget(site.ic_klass, other.klass)
        site.shared_target = choice
    return site.shared_target


# Ruby's ladder for a send site (specialization.org): promote the receiver
# class; past SITE_CLASSES distinct classes off trace, promote only the
# method the class resolves to. No third level: a host send there cost
# more than the exits it saved.
BY_CLASS = 0
BY_TARGET = 1
SITE_CLASSES = 32
send_ladder = make_ladder([SITE_CLASSES])


@always_inline
def site_class(site, klass):
    """The receiver class as the send site's level wants it on a trace:
    promoted at BY_CLASS, a variable above. Off trace, only reported."""
    if we_are_jitted():
        if send_ladder.level(site) == BY_CLASS:
            return send_ladder.key_int(site, BY_CLASS, klass)
        return klass
    send_ladder.observe(site, BY_CLASS, klass)
    return klass


@always_inline
def site_declines_class(site):
    """On a trace (and in the blackhole) past BY_CLASS: whatever answers
    the send for the site, a native included, must not promote the class."""
    return we_are_jitted() and send_ladder.level(site) != BY_CLASS


@always_inline
def site_lookup(site, klass, mid):
    """Choose the specialization before promoting a receiver class."""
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
        entry = lookup(klass, mid)      # lookup_opaque: one residual call
        return send_ladder.key_ref(site, BY_TARGET, entry)
    # Off trace: report the class (BY_TARGET is the top: nothing to count).
    send_ladder.observe(site, BY_CLASS, klass)
    if mid != site.mid:
        return lookup(klass, mid)
    return _cached_lookup(site, klass, mid)


@always_inline
def _cached_lookup(site, klass, mid):
    # Keep monomorphic sites allocation-free. None is a cached host lookup.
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
    # A small direct-mapped table bounds both miss cost and retention.
    # A dead singleton bumps its cell before its address can be reused.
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
    """A def of mid stales only answers naming mid; drop exactly those.
    only: the def's class has no heirs, so only its answers can change.
    kind_of? does not depend on methods, so ktab is never touched here."""
    if invalidation_scope.method_global:
        flush_trampoline_cache()
        invalidate_owners()
        return
    owners.skipped += 1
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
            # respond_to? answers hang off the global version, not the name's.
            registry.version = Version()
    if only != 0:
        bump_singleton(only)
    else:
        bump_name(mid)
    flush_trampoline_cache()


def _purge_tables():
    """The tables are a cache and are refilled; what a version bump decides
    is which compiled traces die with them."""
    if owners.cres is None and len(owners.tab) == 0 and len(owners.stab) == 0 \
            and len(owners.smtab) == 0 and len(owners.atab) == 0 \
            and len(owners.rtab) == 0 and len(owners.ktab) == 0 \
            and sites.size() == 0:
        return False
    sites.clear()
    owners.tab = {}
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
    """klass itself when it is a plain object's singleton class, else 0."""
    return klass if klass != 0 and boot.weak_class_p(klass) else 0


def invalidate_class(klass):
    """A chain move under klass: only an answer reached through klass or one
    of its subclasses can change, and CRuby reports every one of those."""
    if invalidation_scope.class_global:
        flush_trampoline_cache()
        invalidate_owners()
        return
    # Nokogiri decorates each node with Object#extend, so most reports name a
    # singleton class no lookup of ours ever touched. Nothing can be stale.
    if not gcroots.seen_class(klass):
        owners.skipped += 1
        return
    bump_class(klass)
    if _purge_tables():
        owners.invalidations += 1
        # A class-scoped kill is still a kill: the eagerness controller
        # counts these too, or a program that only moves chains stays greedy.
        if invalidations.hook is not None:
            invalidations.hook()
    flush_trampoline_cache()


def invalidate_owners():
    """rb_clear_method_cache with no class to name: def, undef, alias."""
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


# Filling never bumps the version: only a real redefinition invalidates.
@dont_look_inside
def _fill_owner(klass, mid):
    got = owners.tab.get((klass, mid), OWNER_UNKNOWN)
    if got != OWNER_UNKNOWN:
        return got
    owner = boot.method_owner(klass, rubycall.rid(mid))
    # Kept alive: a recycled class VALUE would otherwise read as a hit.
    gcroots.register_class(klass)
    gcroots.register_class(owner)
    owners.tab[(klass, mid)] = owner
    _note_key(owners.by_mid, mid, klass)
    return owner


@not_in_trace
def _fill_untraced(klass, mid):
    """Unsynced vable here: only a fill that cannot reach a host GC runs."""
    if rubycall.rid_known(mid):
        _fill_owner(klass, mid)


def owner_of(klass, mid):
    """The module klass resolves mid through; CRuby answers, iclasses count."""
    got = _owner_of(klass, mid, registry.version, name_version(mid),
                    class_version(klass))
    if got == OWNER_UNKNOWN:
        got = _fill_owner(klass, mid)
    return got


RESPONDS_UNKNOWN = -2
RESPONDS_RECV = -1


@elidable
def _responds(klass, sym, version, cversion):
    return owners.rtab.get((klass, sym), RESPONDS_UNKNOWN)


@dont_look_inside
def _fill_responds(klass, sym):
    got = owners.rtab.get((klass, sym), RESPONDS_UNKNOWN)
    if got != RESPONDS_UNKNOWN:
        return got
    got = boot.responds(klass, sym)
    gcroots.register_class(klass)
    gcroots.register_class(sym)
    owners.rtab[(klass, sym)] = got
    _note_key(owners.by_sym, sym, klass)
    return got


def responds(klass, sym):
    """respond_to? from the class alone, or RESPONDS_RECV when per-receiver."""
    got = _responds(klass, sym, registry.version, class_version(klass))
    if got == RESPONDS_UNKNOWN:
        got = _fill_responds(klass, sym)
    return got


class _SymNames(object):
    def __init__(self):
        self.tab = {}       # Symbol VALUE -> its frozen String VALUE


sym_names = _SymNames()


@elidable
def _sym_name(sym, version):
    return sym_names.tab.get(sym, 0)


@dont_look_inside
def _fill_sym_name(sym):
    got = sym_names.tab.get(sym, 0)
    if got != 0:
        return got
    v = boot.sym_name(sym)
    # A String in no frame, and never released: not on the held stack.
    gcroots.pin_forever(v)
    sym_names.tab[sym] = v
    return v


def sym_name(sym):
    """One frozen String per symbol for the process, so it is only filled."""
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


def kind_of(klass, target):
    """kind_of? from the two classes; include or prepend clears the table."""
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
    name = symbols.name_of(mid)
    if name.endswith('='):
        name = name[:-1]
    got = boot.struct_member_index(klass, boot.intern(name))
    gcroots.register_class(klass)
    struct_slots.tab[(klass, mid)] = got
    _note_key(owners.by_mid, mid, klass)
    return got


def struct_member_index(klass, mid):
    """A Struct-generated reader/writer's slot, or -1 for another method."""
    got = _struct_index(klass, mid, registry.version, name_version(mid),
                        class_version(klass))
    if got == IV_UNKNOWN:
        got = _fill_struct_index(klass, mid)
    return got


ATTR_NONE = -1
# Below this, NATIVE_BASE - (entry * 4 + 1 if private, 2 if protected).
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


def cruby_attr(klass, mid):
    """CRuby attr method: ivar mid * 4 + 2 if private + 1 if a writer.

    At or below NATIVE_BASE, a boot.native entry instead.
    """
    got = _cruby_attr(klass, mid, registry.version, name_version(mid),
                      class_version(klass))
    if got == IV_UNKNOWN:
        got = _fill_cruby_attr(klass, mid)
    return got


class _PinnedEntries(object):
    def __init__(self):
        self.tab = {}       # method entry address -> None, once pinned


pinned_entries = _PinnedEntries()


@dont_look_inside
def _resolve_callee(klass, mid):
    """CRuby's method entry for a send of mid to klass, 0 for none (host ABI:
    rb_rpyyarv_send_entry decides which entries it may hand out)."""
    cme = boot.send_entry(klass, rubycall.rid(mid))
    if cme == 0:
        debug.note_host_why(klass, mid)
    # Every key the table holds, a hit or not: a recycled class VALUE must
    # not read as one; a dead singleton is dropped by classes_gone.
    gcroots.register_class(klass)
    return cme


def _retain_callee(cme):
    # Forever: a trace folds the address in and may outlive the table.
    # Bounded by the methods ever reached this way, and it is never moved.
    if cme not in pinned_entries.tab:
        pinned_entries.tab[cme] = None
        gcroots.pin_forever(cme)


@dont_look_inside
def _resolve_super_entry(klass, owner, mid):
    """CRuby's entry for a super from owner's mid on an instance of klass,
    0 for none; it must agree with super_owner, which the site asked first."""
    expect = _fill_super_owner(klass, owner, mid)
    gcroots.register_class(klass)
    gcroots.register_class(owner)
    if expect == value.Q_NIL:
        return 0
    return boot.super_entry(klass, owner, rubycall.rid(mid), expect)


# Request kinds of the method-state family: answers depend on the method
# tables of key's ancestry, so they share owners' three version cells and
# its invalidation edges (invalidate_for, _purge_tables, classes_gone).
SEND_ENTRY = 0      # a send of name to an instance of key
SUPER_ENTRY = 1     # a super from qual's name on an instance of key


def _resolve_method_site(kind, key, name, qual):
    if kind == SEND_ENTRY:
        return _resolve_callee(key, name)
    return _resolve_super_entry(key, qual, name)


def _retain_method_site(kind, handle):
    _retain_callee(handle)


sites = make_site_resolver(_resolve_method_site, _retain_method_site)
callees = make_host_entry(rubycall.call_entry_words,
                          rubycall.call_entry_vector)


def host_callee(klass, mid):
    """The Target a send of mid to an instance of klass may enter directly,
    or None. Folded under the same version cells as owner_of; every edge
    that drops owners.tab's answers also drops these."""
    return sites.find(SEND_ENTRY, klass, mid, 0, registry.version,
                      name_version(mid), class_version(klass))


def super_callee(klass, owner, mid):
    """The Target a super from owner's mid on klass may enter, or None.
    The same cells as super_owner, whose answer it must agree with."""
    return sites.find(SUPER_ENTRY, klass, mid, owner, registry.version,
                      name_version(mid), class_version(klass))


class _CvarState(object):
    # Quasi-immutable: replaced at every bump of CRuby's cvar state.
    _immutable_fields_ = ['version?']

    def __init__(self):
        self.version = Version()


cvar_state = _CvarState()
CVAR_HOLDER = 0     # the class or module holding name, read from key


@dont_look_inside
def _resolve_cvar_site(kind, key, name, qual):
    holder = boot.cvar_holder(key, rubycall.rid(name))
    gcroots.register_class(key)
    return holder


def _retain_cvar_site(kind, holder):
    gcroots.register_class(holder)


# Its own table: the cvar state family is cleared as a whole, and often
# while classes load, so it must not walk the method-state answers.
cvar_sites = make_site_resolver(_resolve_cvar_site, _retain_cvar_site)


def cvar_holder(base, mid):
    """The Target holding class variable mid as read from base, or None.
    Valid while CRuby's cvar state is unchanged (CRuby's own inline cache
    rule) and base's chain has not moved."""
    return cvar_sites.find(CVAR_HOLDER, base, mid, 0, cvar_state.version,
                           cvar_state.version, class_version(base))


def cvar_state_changed():
    """CRuby bumped ruby_vm_global_cvar_state: a cvar was overtaken or a
    module entered a chain. Every holder answer may be stale."""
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
    """Where `super` from owner's mid lands; CRuby counts the iclasses."""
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
    # Forever: a trace folds m in and may outlive its smtab entry.
    # shortcut: one leaked Method per refill, bounded by invalidations.
    gcroots.pin_forever(m)
    owners.smtab[(klass, owner, mid)] = m
    if mid in owners.by_sup:
        owners.by_sup[mid].append((klass, owner))
    else:
        owners.by_sup[mid] = [(klass, owner)]
    return m


def super_method(klass, owner, mid):
    """The UnboundMethod `super` from owner's mid calls, or Qnil."""
    m = _super_method(klass, owner, mid, registry.version,
                      name_version(mid), class_version(klass))
    if m == 0:
        m = _fill_super_method(klass, owner, mid)
    return m


class _StructArity(object):
    def __init__(self):
        self.tab = {}       # class VALUE -> member count, -1 when not a Struct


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
    """Members of a positional Struct class; -1 for anything else."""
    got = _struct_arity(klass, registry.version, class_version(klass))
    if got == STRUCT_UNKNOWN:
        got = _fill_struct_arity(klass)
    return got


IV_UNKNOWN = -3


@dont_look_inside
def classes_gone(n):
    """n held singleton classes a GC found dead, before their sweep."""
    acquired = threading.enter_callback()
    try:
        if rubycall.stress.purge:
            rgc.collect(0)
        _forget_classes(n)
    finally:
        threading.leave_callback(acquired)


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
            # Kills exactly the traces that folded an answer about k.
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
        # Its method definitions are freed with it, and malloc reuses them.
        registry.defs.discard(dropped)
    # Only their keys: a trace recorded after a purge keeps its slow fills.
    _drop_pairs(owners.tab, dead)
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


# Imported at the bottom: trampoline's own bottom import needs owner_of,
# defined above, so caches must finish loading before trampoline does.
from rpyyarv.dispatch.trampoline import (flush_trampoline_cache, _TC_SIZE,
                                         _tc_klasses)
from rpyyarv.dispatch.consts import forget_const_base
