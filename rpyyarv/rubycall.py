"""The one door from RPython into CRuby's method dispatch."""

from rpyyarv import boot
from rpyyarv import debug
from rpyyarv.error import errinfos
from rpyyarv import symbols
from rpyyarv import threading
from rpyyarv import value
from rpyyarv.rlib import always_inline, dont_look_inside, elidable, isconstant, we_are_jitted


class _State(object):
    def __init__(self):
        # A list, not a dict: ids are dense; 0 means unresolved, no ID is 0.
        self.rids = []      # rpyyarv symbol id -> CRuby ID
        self.mids = {}      # CRuby ID -> rpyyarv symbol id
        # Same shape, for the Symbol object a keyword name becomes.
        self.syms = []      # rpyyarv symbol id -> Symbol VALUE


state = _State()


class _Stress(object):
    # Quasi-immutable: the check folds away, entry_point's write kills it.
    _immutable_fields_ = ['flag?']

    def __init__(self):
        self.flag = False
        self.compact = False    # GC.compact instead of a plain full GC
        self.purge = False      # an RPython minor GC in every class purge
        self.every = 1          # dispatches between collections
        self.countdown = 1


stress = _Stress()

ERRINFO = symbols.intern('$!')
RAISE = symbols.intern('raise')
REQUIRE = symbols.intern('require')
REQUIRE_RELATIVE = symbols.intern('require_relative')
NEW = symbols.intern('new')
RACTOR_VALUE = symbols.intern('value')
RACTOR_TAKE = symbols.intern('take')
COMPACT = symbols.intern('compact')

# No VALUE is negative, so this cannot collide with a Ruby answer.
NOT_HANDLED = -1


class RequireHook(object):
    """Replaced by requires.install(); the base hands require to CRuby."""
    def handle(self, mid, arg):
        return NOT_HANDLED

    def from_cruby(self, arg):
        """The Kernel#require override's body, defined by requires.install()."""
        return value.Q_NIL


class _Relative(object):
    """What require_relative resolves against; load.c reads a CRuby frame."""
    def __init__(self):
        self.path = ''


relative = _Relative()


class _Hooks(object):
    # A field, not a module global: RPython freezes module globals.
    def __init__(self):
        self.require = RequireHook()


hooks = _Hooks()


@dont_look_inside
def rid(mid):
    if mid < len(state.rids):
        r = state.rids[mid]
        if r != 0:
            return r
    return _resolve_rid(mid)


def rid_known(mid):
    """rid() would answer without interning, so without a host allocation."""
    return mid < len(state.rids) and state.rids[mid] != 0


def _resolve_rid(mid):
    r = boot.intern(symbols.name_of(mid))
    while len(state.rids) <= mid:
        state.rids.append(0)
    state.rids[mid] = r
    state.mids[r] = mid
    return r


@elidable
def _pinned_name(mid, as_symbol):
    # Only successes are stable. RPython treats an exceptional elidable
    # call as an ordinary call, so the tracer cannot fold a cold miss.
    table = state.syms if as_symbol else state.rids
    if mid < len(table):
        v = table[mid]
        if v != 0:
            return v
    raise KeyError


def ensure_rid(mid):
    """Resolve before packing unrooted arguments, even for dynamic send."""
    if we_are_jitted() and isconstant(mid):
        try:
            _pinned_name(mid, False)
            return
        except KeyError:
            pass
    rid(mid)


def sym_value(mid):
    """Reuse pinned host symbols for names known to the tracer."""
    if we_are_jitted() and isconstant(mid):
        try:
            return _pinned_name(mid, True)
        except KeyError:
            pass
    return _resolve_symbol(mid)


@dont_look_inside
def _resolve_symbol(mid):
    # ID2SYM of rb_intern is pinned for the lifetime of the runtime.
    if mid < len(state.syms):
        v = state.syms[mid]
        if v != 0:
            return v
    v = boot.sym_new(symbols.name_of(mid))
    while len(state.syms) <= mid:
        state.syms.append(0)
    state.syms[mid] = v
    return v


NO_MID = -1


@dont_look_inside
def mid_of_rid(r):
    """rb_frame_this_func's ID back to the id the registry is keyed on."""
    return state.mids.get(r, NO_MID)


def intern_rid(r):
    """An unseen ID interned by name, so identity checks never fly blind."""
    name = boot.id_name(r)
    if name == '':
        return NO_MID
    mid = symbols.intern(name)
    while len(state.rids) <= mid:
        state.rids.append(0)
    state.rids[mid] = r
    state.mids[r] = mid
    return mid


def _publish_errinfo_now():
    """Lend the running rescue's $! to CRuby for the length of one call."""
    stack = errinfos.stack
    if len(stack) == 0:
        return value.Q_UNDEF
    return boot.swap_errinfo(stack[len(stack) - 1])


def _publish_errinfo(mid):
    """CRuby's raise reads ec->errinfo for `cause` and for a bare re-raise."""
    if mid != RAISE:
        return value.Q_UNDEF
    return _publish_errinfo_now()


def _restore_errinfo(prev):
    if prev != value.Q_UNDEF:
        boot.swap_errinfo(prev)


@always_inline
def _invoke(recv, mid, args, argc, a0, a1, a2, public_only, kw):
    """Ruby policy for an ordinary host send, independent of argument storage.

    None means the caller supplied scalar words. A keyword hash is already
    packed and must never be treated as a positional require argument.
    """
    first = value.Q_UNDEF
    if not kw and argc == 1:
        first = a0 if args is None else args[0]
        if mid == REQUIRE or mid == REQUIRE_RELATIVE:
            v = hooks.require.handle(mid, first)
            if v != NOT_HANDLED:
                return v
    if debug.coverage.enabled:
        debug.count_foreign_site(mid, recv, first, 'kw ' if kw else '')
    wait = (not kw and (mid == RACTOR_VALUE or mid == RACTOR_TAKE)
            and boot.ractor_p(recv))
    native_wait = wait and boot.native_ractors_p()
    blocking = wait and not native_wait
    prev = _publish_errinfo(mid)
    try:
        if args is None:
            return boot.funcalln(recv, rid(mid), a0, a1, a2, argc, mid,
                                 public_only, blocking, kw)
        return boot.funcallv(recv, rid(mid), args, mid, public_only, blocking, kw)
    finally:
        _restore_errinfo(prev)
        if native_wait:
            boot.native_ractors_poll(recv)


@dont_look_inside
def call(recv, mid, args, public_only=False):
    return _invoke(recv, mid, args, len(args), 0, 0, 0, public_only, False)


@dont_look_inside
def calln(recv, mid, a0, a1, a2, argc, public_only=False):
    return _invoke(recv, mid, None, argc, a0, a1, a2, public_only, False)


@dont_look_inside
def call_kw_words(recv, mid, a0, a1, a2, argc, public_only):
    assert argc > 0
    return _invoke(recv, mid, None, argc, a0, a1, a2, public_only, True)


@dont_look_inside
def call_kw(recv, mid, args, public_only=False):
    return _invoke(recv, mid, args, len(args), 0, 0, 0, public_only, True)


def has_send_policy(mid):
    """_invoke does more than dispatch for mid: a require hook, a Ractor
    wait or a borrowed $!, so a send of it never skips _invoke."""
    return (mid == REQUIRE or mid == REQUIRE_RELATIVE or mid == RAISE
            or mid == RACTOR_VALUE or mid == RACTOR_TAKE)


def callee_mode(explicit, kw):
    """The host entry's flags: an explicit receiver refuses private."""
    return boot.callee_flags(explicit, kw)


# The host entries dispatch.callees binds. mode is callee_mode's.
@always_inline
def call_entry_words(recv, klass, mid, cme, a0, a1, a2, argc, mode):
    # The name's host ID folds in the trace (the Target pinned it), so the
    # residual call is the status protocol and the shim, one RPython frame.
    return _call_entry_words(recv, const_rid(mid), klass, cme, a0, a1, a2,
                             argc, mid, mode)


@dont_look_inside
def _call_entry_words(recv, r, klass, cme, a0, a1, a2, argc, mid, mode):
    if debug.coverage.enabled:
        debug.count_foreign_site(mid, recv, a0 if argc == 1 else value.Q_UNDEF,
                                 'direct ')
    return boot.call_entryn(recv, r, klass, cme, a0, a1, a2, argc, mid, mode)


@dont_look_inside
def call_entry_vector(recv, klass, mid, cme, args, mode):
    if debug.coverage.enabled:
        debug.count_foreign_site(mid, recv, value.Q_UNDEF, 'direct ')
    return boot.call_entryv(recv, rid(mid), klass, cme, args, mid, mode)


@dont_look_inside
def call1(recv, mid, arg):
    debug.count_foreign_site(mid, recv, arg)
    return boot.funcalln(recv, rid(mid), arg, 0, 0, 1, mid)


@dont_look_inside
def call0(recv, mid):
    debug.count_foreign_site(mid, recv, value.Q_UNDEF, '0 ')
    return boot.funcalln(recv, rid(mid), 0, 0, 0, 0, mid)


@dont_look_inside
def call2(recv, mid, a, b):
    debug.count_foreign_site(mid, recv, value.Q_UNDEF, '2 ')
    return boot.funcalln(recv, rid(mid), a, b, 0, 2, mid)


@dont_look_inside
def call_super(m, recv, mid, args, kw=False, proc=0):
    debug.count_foreign_site(mid, recv, value.Q_UNDEF, 'super ')
    return boot.call_super_method(m, recv, args, mid, kw, proc)


@dont_look_inside
def call_super_entry(target, recv, mid, args, kw=False, proc=0):
    """super onto the entry dispatch.super_callee resolved; Qundef when
    the host found it stale, having done nothing."""
    debug.count_foreign_site(mid, recv, value.Q_UNDEF, 'super direct ')
    return boot.call_super_entry(recv, rid(mid), target.key, target.handle,
                                 args, mid, kw, proc)


@dont_look_inside
def call_super_lent(target, m, recv, mid, args, kw, handle):
    """super onto a host method with the block lent as a handle Proc
    (host_entry.org): target's entry when fresh, else through m."""
    debug.count_foreign_site(mid, recv, value.Q_UNDEF, 'super lent ')
    klass = 0
    cme = 0
    if target is not None:
        klass = target.key
        cme = target.handle
    return boot.call_super_lent(recv, rid(mid), klass, cme, m, args, mid, kw,
                                handle)


@dont_look_inside
def call_with_proc(recv, mid, args, proc, kw=False):
    debug.count_foreign_site(mid, recv, value.Q_UNDEF, 'proc ')
    return boot.call_with_proc(recv, rid(mid), args, proc, mid, kw)


@dont_look_inside
def call_with_block(recv, mid, args, handle, native, native_cref, kw=False,
                    klass=0, cme=0):
    """klass and cme: a send entry the shim may enter, or 0 for rb_call."""
    debug.count_foreign_site(mid, recv, value.Q_UNDEF,
                             'blk direct ' if cme != 0 else 'blk ')
    if mid == NEW and boot.ractor_class_p(recv):
        threading.activate()
    return boot.call_with_block(recv, rid(mid), args, handle, native,
                                native_cref, mid, kw, klass, cme)


@dont_look_inside
def hash_new(capa):
    return boot.hash_new(capa)


@dont_look_inside
def hash_aset(h, key, val):
    return boot.hash_aset(h, key, val)


@dont_look_inside
def keyword_error(kind, keys):
    return boot.keyword_error(kind, keys)


@dont_look_inside
def hash_resurrect(h):
    return boot.hash_resurrect(h)


@dont_look_inside
def hash_size(h):
    return boot.hash_size(h)


@dont_look_inside
def hash_lookup(h, key):
    """Qundef when the key is absent."""
    return boot.hash_lookup(h, key)


@dont_look_inside
def hash_delete(h, key):
    boot.hash_delete(h, key)


@dont_look_inside
def hash_keys(h):
    return boot.hash_keys(h)


@dont_look_inside
def to_hash_type(v):
    return boot.to_hash_type(v)


@dont_look_inside
def splat_array(ary, flag):
    return boot.splat_array(ary, 1 if flag else 0)


@dont_look_inside
def concat_array(ary1, ary2, to):
    return boot.concat_array(ary1, ary2, to)


@dont_look_inside
def range_new(low, high, excl):
    return boot.range_new(low, high, excl)


@dont_look_inside
def gvar_get(mid):
    stack = errinfos.stack
    if len(stack) == 0:
        return boot.gvar_get(symbols.name_of(mid))
    if mid == ERRINFO:
        return stack[len(stack) - 1]
    # An alias of $! reads ec->errinfo through CRuby's own getter.
    prev = _publish_errinfo_now()
    try:
        return boot.gvar_get(symbols.name_of(mid))
    finally:
        _restore_errinfo(prev)


@dont_look_inside
def gvar_set(mid, v):
    boot.gvar_set(symbols.name_of(mid), v)


@dont_look_inside
def swap_errinfo(v):
    return boot.swap_errinfo(v)


@dont_look_inside
def to_bignum(n):
    return boot.int2inum(n)


@dont_look_inside
def to_heap_float(d):
    return boot.float_new(d)


def is_string(v):
    return value.is_string(v)


@elidable
def const_rid(mid):
    """rid for a mid the trace already knows: folds to a constant."""
    return rid(mid)


@dont_look_inside
def _gc_start():
    if stress.every > 1:
        stress.countdown -= 1
        if stress.countdown > 0:
            return
        stress.countdown = stress.every
    if stress.compact:
        # GC.compact through the host: a full mark, then every unpinned
        # object may move, so a stale copy held by RPyYARV is found here.
        gc_mod = boot.const_get(value.core_class(value.C_OBJECT),
                                boot.intern('GC'))
        boot.funcallv(gc_mod, rid(COMPACT), [], COMPACT)
    else:
        boot.gc_start()


def gc_stress_point():
    """RPYYARV_GC_STRESS=1: a full GC at every dispatch; =compact: GC.compact.
    RPYYARV_GC_STRESS_EVERY=n spaces them out to one in n dispatches."""
    if stress.flag:
        _gc_start()
