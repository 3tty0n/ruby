"""Running methods chosen with --delegate on the embedded CRuby.

A call to such a method leaves RPyYARV: CRuby runs it, and YJIT compiles it
once it is hot. CRuby only knows methods it has evaluated itself, so while
delegation is on, every file loaded with require_relative is evaluated by
CRuby too, and a method named with --delegate must be defined in one of
them. Classes and constants such a file defines are CRuby's, seen here as
proxies; outside its class bodies, which run on both sides, it may not
touch globals, instance or class variables.
Immutable values cross a call by copy: Integers, Floats, Symbols, frozen
UTF-8 or binary Strings, nil, true, false and main; a String a call returns
is copied even when unfrozen. Any other object crosses as a proxy that
sends every call back to the runtime owning it: a W_CRubyProxy here, an
RPyYARV::Proxy on CRuby. A block crosses the same way, as its Proc, and
a block from CRuby is a W_CRubyBlock here. Each side keeps the objects the other holds alive
until the proxy is collected, so a cycle through both sides leaks.
The check is static, so a method reached by a name computed at run time,
as with send(name), escapes it.
"""

from rpyyarv import insns
from rpyyarv import optable
from rpyyarv import symbols
from rpyyarv.error import RPyYarvError, UnsupportedOperation
from rpyyarv.iseq import W_Block, W_CallInfo, W_CRubyOnlyISeq, W_ISeq
from rpyyarv.methods import W_CFunc, W_Method
from rpyyarv.objects.base import W_Root
from rpyyarv.objects.klass import W_Class, w_object_class
from rpyyarv.objects.float import W_Float
from rpyyarv.objects.main import W_Main
from rpyyarv.objects.proc import block_proc
from rpyyarv.objects.string import ENC_BINARY, ENC_UTF8, W_String
from rpyyarv.objects.symbol import W_Symbol, newsymbol
from rpyyarv.objects.transparent import (W_Bignum, W_Integer, newbig, newint,
                                         w_false, w_nil, w_true)
from rpyyarv.rlib import (FinalizerQueue, StackOverflow, elidable, rbigint,
                          unroll_safe)

# Special constants of a 64-bit CRuby with flonums (special_consts.h),
# checked against the running libruby by init()
QFALSE = 0x00
QNIL = 0x04
QTRUE = 0x14
QUNDEF = 0x24
FIXNUM_MAX = (1 << 62) - 1
FIXNUM_MIN = -(1 << 62)
MAX_ARGS = 3
RECV_SLOT = 3
BLOCK_SLOT = 4
# RPYYARV_ARGV_SLOT and RPYYARV_MAX_ARGC (boot_shim.h)
ARGV_SLOT = 5
MAX_ARGC = 128

# What rpyyarv_value_kind() says a VALUE is (boot_shim.h)
KIND_FLOAT = 1
KIND_BIGNUM = 2
KIND_SYMBOL = 3
KIND_STRING_UTF8 = 4
KIND_STRING_BINARY = 5
KIND_STRING_OTHER = 6
KIND_PROXY = 7
KIND_UNFROZEN = 0x10

# A callback's status (boot_shim.h)
CALLBACK_OK = 0
CALLBACK_NO_METHOD = 1
CALLBACK_ERROR = 2
CALLBACK_RAISE = 3
CALLBACK_JUMP = 4

# Outside a class body, where both runtimes would run them
STATEFUL = {
    insns.GETGLOBAL: 'a global variable',
    insns.SETGLOBAL: 'a global variable',
    insns.GETINSTANCEVARIABLE: 'an instance variable',
    insns.SETINSTANCEVARIABLE: 'an instance variable',
    insns.GETCLASSVARIABLE: 'a class variable',
    insns.SETCLASSVARIABLE: 'a class variable',
}

STATEFUL_CALLS = dict.fromkeys([
    'instance_variable_get', 'instance_variable_set', 'class_variable_get',
    'class_variable_set', 'const_get', 'const_set', 'define_method',
    'remove_method', 'undef_method', 'eval', 'instance_eval', 'class_eval',
    'module_eval', 'binding', 'srand'], True)


class State(object):
    _immutable_fields_ = ['main?', 'direct?', 'callbacks?']

    def __init__(self):
        self.mids = {}
        self.ids = {}
        self.syms = {}
        self.main = 0
        self.direct = False
        self.entries = {}
        self.cruby_iseqs = {}
        self.mids_by_id = {}
        # RPyYARV objects that CRuby holds through an RPyYARV::Proxy
        self.handles_w = []
        self.free_handles = []
        # Set by the first RPyYARV::Proxy: from then on CRuby may call back
        self.callbacks = False
        self.callback_error = ''
        # RPyYARV's errors out in CRuby as RPyYARV::Error, by @token
        self.pending = {}
        self.next_token = 0
        # Calls out to CRuby and back in, for --debug summary
        self.calls_out = 0
        self.calls_in = 0
        self.proxy_classes = {}


class Entry(object):
    """The YJIT entry registered for one method under --delegate-direct;
    0 until the first call compiles it."""
    _immutable_fields_ = ['address?']

    def __init__(self):
        self.address = 0


state = State()


def configure(text):
    for name in text.split(','):
        if name == '':
            raise RPyYarvError(
                '--delegate takes method names separated by commas')
        state.mids[symbols.intern(name)] = True


def configure_direct(text):
    configure(text)
    state.direct = True


def enabled():
    return len(state.mids) > 0


def is_delegated(mid):
    return mid in state.mids


def runs_on_cruby(mid, w_iseq):
    if not is_delegated(mid):
        if isinstance(w_iseq, W_CRubyOnlyISeq):
            raise UnsupportedOperation(
                "'%s' runs only on CRuby (%s); name it with --delegate"
                % (symbols.name_of(mid), w_iseq.reason))
        return False
    if w_iseq not in state.cruby_iseqs:
        raise UnsupportedOperation(
            "'%s' is named by --delegate but defined in %s, which CRuby does "
            "not evaluate; define it in a file loaded with require_relative"
            % (symbols.name_of(mid), w_iseq.path))
    return True


def init():
    from rpyyarv import boot
    main = boot.delegation_init(QFALSE, QNIL, QTRUE, QUNDEF)
    if main == 0:
        raise RPyYarvError('--delegate needs a 64-bit CRuby with flonums')
    state.main = main
    boot.install_callback()


def check_stateless(w_iseq, path):
    """The file runs on both sides but for its class bodies, which only
    CRuby runs and the loader left empty here."""
    pending = [w_iseq]
    while len(pending) > 0:
        w_current = pending.pop()
        state.cruby_iseqs[w_current] = True
        code = w_current.code
        pc = 0
        while pc < len(code):
            op = code[pc]
            if op in STATEFUL:
                raise UnsupportedOperation(
                    '%s uses %s, which --delegate cannot share with CRuby'
                    % (path, STATEFUL[op]))
            if op == insns.SEND or op == insns.OPT_SEND_WITHOUT_BLOCK:
                w_ci = w_current.consts[code[pc + 1]]
                assert isinstance(w_ci, W_CallInfo)
                name = symbols.name_of(w_ci.mid)
                if name in STATEFUL_CALLS:
                    raise UnsupportedOperation(
                        '%s calls %s, which --delegate cannot share with '
                        'CRuby' % (path, name))
            pc += 1 + optable.NUM_OPERANDS[op]
        for w_const in w_current.consts:
            if isinstance(w_const, W_ISeq):
                pending.append(w_const)


def summary():
    return '== %d call(s) out to CRuby, %d back in\n' % (state.calls_out,
                                                         state.calls_in)


def owns(w_iseq):
    """Whether w_iseq is of a file CRuby evaluates, whose classes and
    constants are CRuby's."""
    return enabled() and w_iseq in state.cruby_iseqs


def define_class(w_cbase, mid):
    """`class mid` in a file CRuby evaluates: CRuby has run the body, and
    the constant here becomes a proxy of CRuby's class."""
    w_class = cruby_constant(w_cbase, mid)
    if isinstance(w_cbase, W_Class):
        w_old = w_cbase.find_const(mid)
        if w_old is not None and not isinstance(w_old, W_CRubyProxy):
            raise UnsupportedOperation(
                "a file CRuby evaluates reopens %s, which RPyYARV defines "
                "too" % symbols.name_of(mid))
        w_cbase.set_const(mid, w_class)


def cruby_constant(w_cbase, mid):
    if w_cbase is w_object_class:
        cbase = QNIL
    elif isinstance(w_cbase, W_CRubyProxy):
        cbase = held(w_cbase.index)
    else:
        raise UnsupportedOperation(
            "constant %s under %s, in a file CRuby evaluates, is not "
            "supported" % (symbols.name_of(mid), w_cbase.repr()))
    v = const_get(cbase, cruby_id(mid))
    if v == QUNDEF:
        raise UnsupportedOperation("reading %s from CRuby raised %s"
                                   % (symbols.name_of(mid), error_message()))
    return from_value(mid, v)


def call(mid, w_recv, args_w, w_block):
    return cross(mid, w_recv, args_w, w_block, state.direct)


def cross(mid, w_recv, args_w, w_block, direct):
    state.calls_out += 1
    argc = len(args_w)
    if argc > MAX_ARGS:
        return cross_argv(mid, w_recv, args_w, w_block, direct)
    a0 = to_value(mid, args_w[0], 0) if argc > 0 else QNIL
    a1 = to_value(mid, args_w[1], 1) if argc > 1 else QNIL
    a2 = to_value(mid, args_w[2], 2) if argc > 2 else QNIL
    recv = receiver(mid, w_recv)
    if w_block is not None:
        # YJIT's entries run without a block, so this takes rb_funcall's way
        v = call_with_block(recv, cruby_id(mid), argc, a0, a1, a2,
                            block_value(mid, w_block))
    elif direct:
        v = call_direct(mid, recv, argc, a0, a1, a2)
    else:
        v = call_cruby(recv, cruby_id(mid), argc, a0, a1, a2)
    if v == QUNDEF:
        raise_from_cruby(mid)
    return from_value(mid, v)


@unroll_safe
def cross_argv(mid, w_recv, args_w, w_block, direct):
    argc = len(args_w)
    if argc > MAX_ARGC:
        raise UnsupportedOperation(
            "a delegated call to '%s' passes %d arguments; at most %d can "
            "cross yet" % (symbols.name_of(mid), argc, MAX_ARGC))
    for i in range(argc):
        set_arg(i, to_value(mid, args_w[i], ARGV_SLOT + i))
    recv = receiver(mid, w_recv)
    if w_block is not None:
        v = callv(recv, cruby_id(mid), argc, block_value(mid, w_block))
    elif direct:
        v = call_direct(mid, recv, argc, QNIL, QNIL, QNIL)
    else:
        v = callv(recv, cruby_id(mid), argc, QNIL)
    if v == QUNDEF:
        raise_from_cruby(mid)
    return from_value(mid, v)


def receiver(mid, w_recv):
    if by_proxy(w_recv):
        # a BasicObject proxy cannot reach Object's methods; main runs them
        return state.main
    return to_value(mid, w_recv, RECV_SLOT)


class CRubyError(UnsupportedOperation):
    """A CRuby exception on its way through RPyYARV, which cannot rescue it
    yet, back to CRuby or to the top."""

    def __init__(self, msg, w_exc):
        UnsupportedOperation.__init__(self, msg)
        assert isinstance(w_exc, W_CRubyProxy)
        self.w_exc = w_exc


class CRubyJump(UnsupportedOperation):
    """A break, return or throw on CRuby that passes through RPyYARV to a
    CRuby frame below it."""


def raise_from_cruby(mid):
    token = error_token()
    if token >= 0 and token in state.pending:
        raise state.pending.pop(token)
    v = delegation_exception()
    if v == QNIL:
        raise CRubyJump("the delegated call to '%s' made a non-local jump "
                        "on CRuby" % symbols.name_of(mid))
    w_exc = from_value(mid, v)
    raise CRubyError("the delegated call to '%s' raised %s on CRuby"
                     % (symbols.name_of(mid), error_message()), w_exc)


def by_proxy(w_value):
    return not (isinstance(w_value, W_Integer) or w_value is w_nil or
                w_value is w_true or w_value is w_false or
                isinstance(w_value, W_Float) or
                isinstance(w_value, W_Symbol) or
                isinstance(w_value, W_String) or
                isinstance(w_value, W_Main) or
                isinstance(w_value, W_CRubyProxy) or
                isinstance(w_value, W_Class) or isinstance(w_value, W_Method))


def to_value(mid, w_value, slot, result=False):
    """The VALUE for w_value; one made on CRuby's heap stays in slot until
    the slot's next use. A result, unlike an argument, may be an unfrozen
    String, copied."""
    if isinstance(w_value, W_Integer):
        if not isinstance(w_value, W_Bignum):
            n = w_value.int_w()
            if FIXNUM_MIN <= n <= FIXNUM_MAX:
                return (n << 1) | 1
        return integer_arg(slot, w_value.to_s_str())
    elif w_value is w_nil:
        return QNIL
    elif w_value is w_true:
        return QTRUE
    elif w_value is w_false:
        return QFALSE
    elif isinstance(w_value, W_Float):
        return float_arg(slot, w_value.floatval)
    elif isinstance(w_value, W_Symbol):
        return cruby_sym(w_value.mid)
    elif isinstance(w_value, W_String):
        if not w_value.frozen and not result:
            raise UnsupportedOperation(
                "a delegated call to '%s' cannot pass the unfrozen String "
                "%s; only frozen Strings cross yet"
                % (symbols.name_of(mid), w_value.repr()))
        return string_arg(slot, w_value.str_w(),
                          int(w_value.encoding == ENC_BINARY),
                          int(w_value.frozen))
    elif isinstance(w_value, W_Main):
        return state.main
    elif isinstance(w_value, W_CRubyProxy):
        return held(w_value.index)
    elif isinstance(w_value, W_Class) or isinstance(w_value, W_Method):
        raise UnsupportedOperation(
            "a delegated call to '%s' cannot pass %s; classes and methods "
            "do not cross" % (symbols.name_of(mid), w_value.repr()))
    if not state.callbacks:
        state.callbacks = True
    return proxy_arg(slot, new_handle(w_value),
                     proxy_class_of(w_value.lookup_class()))


def proxy_class_of(w_class):
    """The held CRuby subclass of RPyYARV::Proxy for w_class's objects."""
    index = state.proxy_classes.get(w_class, -1)
    if index < 0:
        index = hold(proxy_class_new())
        state.proxy_classes[w_class] = index
    return held(index)


def from_value(mid, v):
    """An immutable v copied, an RPyYARV::Proxy's object, or a proxy of any
    other CRuby object. CRuby keeps v alive until the next delegated call."""
    if v & 1:
        return newint(v >> 1)
    if v == QNIL:
        return w_nil
    if v == QTRUE:
        return w_true
    if v == QFALSE:
        return w_false
    kind = value_kind(v)
    if kind == KIND_FLOAT:
        return W_Float(float_value(v))
    if kind == KIND_BIGNUM:
        return newbig(rbigint.fromdecimalstr(integer_str(v)))
    if kind == KIND_SYMBOL:
        return newsymbol(symbols.intern(symbol_name(v)))
    if kind == KIND_PROXY:
        w_value = state.handles_w[proxy_handle(v)]
        assert w_value is not None
        return w_value
    frozen = kind & KIND_UNFROZEN == 0
    kind &= ~KIND_UNFROZEN
    if kind == KIND_STRING_UTF8:
        return W_String(string_value(v), ENC_UTF8, frozen)
    if kind == KIND_STRING_BINARY:
        return W_String(string_value(v), ENC_BINARY, frozen)
    if kind == KIND_STRING_OTHER:
        raise UnsupportedOperation(
            "the delegated call to '%s' returned a String in %s; only UTF-8, "
            "US-ASCII and binary Strings cross yet"
            % (symbols.name_of(mid), encoding_name(v)))
    w_proxy = W_CRubyProxy(hold(v))
    cruby_proxies.register_finalizer(w_proxy)
    return w_proxy


def block_value(mid, w_block):
    """A CRuby block's own Proc, or a proxy of an RPyYARV block's Proc."""
    if isinstance(w_block, W_CRubyBlock):
        return held(w_block.w_proc_proxy.index)
    return to_value(mid, block_proc(w_block), BLOCK_SLOT)


def call_cruby_block(w_block, args_w):
    assert isinstance(w_block, W_CRubyBlock)
    return cross(CALL, w_block.w_proc_proxy, args_w, None, False)


def new_handle(w_value):
    h = dropped_pop()
    while h >= 0:
        state.handles_w[h] = None
        state.free_handles.append(h)
        h = dropped_pop()
    if len(state.free_handles) > 0:
        h = state.free_handles.pop()
        state.handles_w[h] = w_value
        return h
    state.handles_w.append(w_value)
    return len(state.handles_w) - 1


def callback(handle, ident, argc, args, block):
    """CRuby's call of ident on the RPyYARV::Proxy of handle, as (status,
    VALUE); argc -1 asks whether the object has the method, and block is
    nil or the call's block as a CRuby Proc. Nothing may raise past here
    into C."""
    state.calls_in += 1
    try:
        w_recv = state.handles_w[handle]
        assert w_recv is not None
        mid = mid_of(ident)
        w_method = w_recv.lookup_class().find_method(mid)
        if argc < 0:
            return CALLBACK_OK, QTRUE if w_method is not None else QFALSE
        if w_method is None:
            return CALLBACK_NO_METHOD, QNIL
        args_w = [from_value(mid, v) for v in args]
        w_block = None
        if block != QNIL:
            w_proc = from_value(mid, block)
            assert isinstance(w_proc, W_CRubyProxy)
            w_block = W_CRubyBlock(w_proc)
        from rpyyarv import interp
        w_result = interp.call_method(w_method, w_recv, args_w, w_block)
        return CALLBACK_OK, to_value(mid, w_result, 0, result=True)
    except CRubyJump:
        return CALLBACK_JUMP, QNIL
    except CRubyError as e:
        return CALLBACK_RAISE, held(e.w_exc.index)
    except RPyYarvError as e:
        # break and return from a block are among these, and come back
        state.callback_error = e.msg
        token = state.next_token
        state.next_token += 1
        # ponytail: an error CRuby rescues stays here; a cap if that grows
        state.pending[token] = e
        return CALLBACK_ERROR, (token << 1) | 1
    except StackOverflow:
        state.callback_error = 'stack level too deep in RPyYARV'
    return CALLBACK_ERROR, QNIL


def mid_of(ident):
    mid = state.mids_by_id.get(ident, -1)
    if mid == -1:
        mid = symbols.intern(symbol_name(id2sym(ident)))
        state.mids_by_id[ident] = mid
    return mid


class W_CRubyProxy(W_Root):
    """A CRuby object, sent every call; index is its place in the shim's
    held Array, freed with this proxy."""
    _immutable_fields_ = ['index']

    def __init__(self, index):
        self.index = index

    def getclass(self):
        return w_cruby_object_class

    def lookup_method(self, mid):
        return cruby_send(mid)

    def repr(self):
        return '#<CRuby object>'


class W_CRubyBlock(W_Block):
    """A block given on CRuby, called through its Proc; it has no ISeq."""
    _immutable_fields_ = ['w_proc_proxy']

    def __init__(self, w_proc_proxy):
        W_Block.__init__(self, None, None, None)
        self.w_proc_proxy = w_proc_proxy

    def repr(self):
        return '<CRuby block>'


CALL = symbols.intern('call')


class W_CRubySend(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        return cross(self.mid, w_recv, args_w, w_block, False)


w_cruby_object_class = W_Class('CRubyObject', w_object_class)
_sends = {}


@elidable
def cruby_send(mid):
    w_send = _sends.get(mid, None)
    if w_send is None:
        w_send = W_CRubySend(mid, -1)
        _sends[mid] = w_send
    return w_send


class CRubyProxies(FinalizerQueue):
    Class = W_CRubyProxy

    def finalizer_trigger(self):
        while True:
            w_proxy = self.next_dead()
            if w_proxy is None:
                break
            release(w_proxy.index)


cruby_proxies = CRubyProxies()


@elidable
def cruby_id(mid):
    ident = state.ids.get(mid, 0)
    if ident == 0:
        ident = intern_id(symbols.name_of(mid))
        state.ids[mid] = ident
    return ident


def call_direct(mid, recv, argc, a0, a1, a2):
    """Runs the registered YJIT entry itself instead of rb_funcallv, and
    registers a fresh one when CRuby has dropped it."""
    ident = cruby_id(mid)
    entry = entry_of(mid)
    address = entry.address
    if address == 0:
        address = register(mid, entry, recv, ident, argc, a0, a1, a2)
    v = direct_run(address, recv, ident, argc, a0, a1, a2)
    if v == QUNDEF and direct_stale():
        address = register(mid, entry, recv, ident, argc, a0, a1, a2)
        v = direct_run(address, recv, ident, argc, a0, a1, a2)
        if v == QUNDEF and direct_stale():
            raise UnsupportedOperation(
                "the YJIT entry of '%s' was dropped right after it was "
                "compiled" % symbols.name_of(mid))
    return v


def register(mid, entry, recv, ident, argc, a0, a1, a2):
    address = direct_compile(recv, ident, argc, a0, a1, a2)
    if address == 1:
        raise UnsupportedOperation(
            "compiling '%s' for --delegate-direct raised %s on CRuby"
            % (symbols.name_of(mid), error_message()))
    if address == 2:
        raise UnsupportedOperation(
            "--delegate-direct cannot run '%s': CRuby's method is not "
            "defined in Ruby or forwards its arguments with (...)"
            % symbols.name_of(mid))
    if address == 0:
        raise UnsupportedOperation(
            "YJIT gave no entry for '%s'; --delegate-direct needs --yjit"
            % symbols.name_of(mid))
    entry.address = address
    return address


@elidable
def entry_of(mid):
    entry = state.entries.get(mid, None)
    if entry is None:
        entry = Entry()
        state.entries[mid] = entry
    return entry


@elidable
def cruby_sym(mid):
    sym = state.syms.get(mid, 0)
    if sym == 0:
        sym = id2sym(cruby_id(mid))
        state.syms[mid] = sym
    return sym


def call_cruby(recv, ident, argc, a0, a1, a2):
    from rpyyarv import boot
    return boot.delegate_call(recv, ident, argc, a0, a1, a2,
                              state.callbacks)


def set_arg(i, v):
    from rpyyarv import boot
    boot.set_arg(i, v)


def callv(recv, ident, argc, block):
    from rpyyarv import boot
    return boot.callv(recv, ident, argc, block,
                      state.callbacks or block != QNIL)


def intern_id(name):
    from rpyyarv import boot
    return boot.intern_id(name)


def error_message():
    from rpyyarv import boot
    return boot.delegation_error()


def direct_compile(recv, ident, argc, a0, a1, a2):
    from rpyyarv import boot
    if argc > MAX_ARGS:
        return boot.direct_compilev(recv, ident, argc)
    return boot.direct_compile(recv, ident, argc, a0, a1, a2)


def direct_run(address, recv, ident, argc, a0, a1, a2):
    from rpyyarv import boot
    if argc > MAX_ARGS:
        return boot.direct_runv(address, recv, ident, argc, state.callbacks)
    return boot.direct_run(address, recv, ident, argc, a0, a1, a2,
                           state.callbacks)


def direct_stale():
    from rpyyarv import boot
    return boot.direct_stale()


def float_arg(slot, x):
    from rpyyarv import boot
    return boot.float_arg(slot, x)


def integer_arg(slot, decimal):
    from rpyyarv import boot
    return boot.integer_arg(slot, decimal)


def string_arg(slot, s, binary, frozen):
    from rpyyarv import boot
    return boot.string_arg(slot, s, binary, frozen)


def id2sym(ident):
    from rpyyarv import boot
    return boot.id2sym(ident)


def value_kind(v):
    from rpyyarv import boot
    return boot.value_kind(v)


def float_value(v):
    from rpyyarv import boot
    return boot.float_value(v)


def integer_str(v):
    from rpyyarv import boot
    return boot.integer_str(v)


def string_value(v):
    from rpyyarv import boot
    return boot.string_value(v)


def symbol_name(v):
    from rpyyarv import boot
    return boot.symbol_name(v)


def encoding_name(v):
    from rpyyarv import boot
    return boot.encoding_name(v)


def hold(v):
    from rpyyarv import boot
    return boot.hold(v)


def held(index):
    from rpyyarv import boot
    return boot.held(index)


def release(index):
    from rpyyarv import boot
    boot.release(index)


def proxy_arg(slot, handle, klass):
    from rpyyarv import boot
    return boot.proxy_arg(slot, handle, klass)


def proxy_class_new():
    from rpyyarv import boot
    return boot.proxy_class_new()


def proxy_handle(v):
    from rpyyarv import boot
    return boot.proxy_handle(v)


def dropped_pop():
    from rpyyarv import boot
    return boot.dropped_pop()


def call_with_block(recv, ident, argc, a0, a1, a2, block):
    from rpyyarv import boot
    return boot.call_with_block(recv, ident, argc, a0, a1, a2, block)


def const_get(cbase, ident):
    from rpyyarv import boot
    return boot.const_get(cbase, ident)


def delegation_exception():
    from rpyyarv import boot
    return boot.delegation_exception()


def error_token():
    from rpyyarv import boot
    return boot.error_token()
