from rpyyarv import boot
from rpyyarv import debug
from rpyyarv import host_crossing
from rpyyarv.error import errinfos
from rpyyarv import symbols
from rpyyarv import threading
from rpyyarv import value
from rpyyarv.rlib import always_inline, dont_look_inside, elidable, isconstant, we_are_jitted


class _State(object):
    def __init__(self):
        self.rids = []
        self.mids = {}
        self.syms = []


state = _State()


class _Stress(object):
    _immutable_fields_ = ['flag?']

    def __init__(self):
        self.flag = False
        self.compact = False
        self.purge = False
        self.every = 1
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

NOT_HANDLED = -1


class RequireHook(object):
    def handle(self, mid, arg):
        return NOT_HANDLED

    def from_cruby(self, arg):
        return value.Q_NIL


class _Relative(object):
    def __init__(self):
        self.path = ''


relative = _Relative()


class _Hooks(object):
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
    table = state.syms if as_symbol else state.rids
    if mid < len(table):
        v = table[mid]
        if v != 0:
            return v
    raise KeyError


def ensure_rid(mid):
    if we_are_jitted() and isconstant(mid):
        try:
            _pinned_name(mid, False)
            return
        except KeyError:
            pass
    rid(mid)


def sym_value(mid):
    if we_are_jitted() and isconstant(mid):
        try:
            return _pinned_name(mid, True)
        except KeyError:
            pass
    return _resolve_symbol(mid)


@dont_look_inside
def _resolve_symbol(mid):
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
    return state.mids.get(r, NO_MID)


def intern_rid(r):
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
    stack = errinfos.stack
    if len(stack) == 0:
        return value.Q_UNDEF
    return boot.swap_errinfo(stack[len(stack) - 1])


def _publish_errinfo(mid):
    if mid != RAISE:
        return value.Q_UNDEF
    return _publish_errinfo_now()


def _restore_errinfo(prev):
    if prev != value.Q_UNDEF:
        boot.swap_errinfo(prev)


@always_inline
def _invoke(recv, mid, args, argc, a0, a1, a2, public_only, kw):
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
    return (mid == REQUIRE or mid == REQUIRE_RELATIVE or mid == RAISE
            or mid == RACTOR_VALUE or mid == RACTOR_TAKE)


def callee_mode(explicit, kw):
    return boot.callee_flags(explicit, kw)


_cross_entry = host_crossing.make_crossing(
    boot.cross_entry3, boot.cross_fault, value.Q_UNDEF, boot.open_crossing,
    boot.close_crossing)


_cross_code = host_crossing.make_crossing(
    boot.cross_code3, boot.cross_fault, value.Q_UNDEF, boot.open_crossing,
    boot.close_crossing)


_cross_block = host_crossing.make_crossing(
    boot.cross_block3, boot.cross_fault, value.Q_UNDEF, boot.open_crossing,
    boot.close_crossing)


def call_block_entry(recv, mid, klass, cme, args, kw, handle):
    debug.count_foreign_site(mid, recv, value.Q_UNDEF, 'blk direct ')
    argc = len(args)
    a0 = args[0] if argc > 0 else 0
    a1 = args[1] if argc > 1 else 0
    a2 = args[2] if argc > 2 else 0
    mode = callee_mode(False, kw) | (argc << 8)
    return _cross_block(mid, recv, klass, cme, mode, a0, a1, a2, handle)


@always_inline
def call_entry_words(recv, klass, mid, cme, a0, a1, a2, argc, mode):
    if debug.coverage.enabled:
        _count_entry_words(recv, mid, a0, argc)
    return _cross_entry(mid, recv, klass, cme, mode | (argc << 8), a0, a1, a2)


@always_inline
def call_entry_code(recv, klass, mid, cme, code, a0, a1, a2, argc, mode):
    if debug.coverage.enabled:
        _count_entry_words(recv, mid, a0, argc)
    return _cross_code(mid, recv, klass, cme, code, mode | (argc << 8), a0,
                       a1, a2)


@dont_look_inside
def _count_entry_words(recv, mid, a0, argc):
    debug.count_foreign_site(mid, recv, a0 if argc == 1 else value.Q_UNDEF,
                             'direct ')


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
    debug.count_foreign_site(mid, recv, value.Q_UNDEF, 'super direct ')
    return boot.call_super_entry(recv, rid(mid), target.key, target.handle,
                                 args, mid, kw, proc)


@dont_look_inside
def call_super_lent(target, m, recv, mid, args, kw, handle):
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
    return rid(mid)


@dont_look_inside
def _gc_start():
    if stress.every > 1:
        stress.countdown -= 1
        if stress.countdown > 0:
            return
        stress.countdown = stress.every
    if stress.compact:
        gc_mod = boot.const_get(value.core_class(value.C_OBJECT),
                                boot.intern('GC'))
        boot.funcallv(gc_mod, rid(COMPACT), [], COMPACT)
    else:
        boot.gc_start()


def gc_stress_point():
    if stress.flag:
        _gc_start()
