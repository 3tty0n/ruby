"""Running methods chosen with --delegate on the embedded CRuby.

A call to such a method leaves RPyYARV: CRuby runs it, and YJIT compiles it
once it is hot. CRuby only knows methods it has evaluated itself, so while
delegation is on, every file loaded with require_relative is evaluated by
CRuby too, and a method named with --delegate must be defined in one of
them. The two runtimes share no state, so such a file may not touch
globals, instance or class variables, or define classes or constants, and
only immutable values cross a call, copied: Integers, Floats, Symbols,
frozen UTF-8 or binary Strings, nil, true, false and main.
The check is static, so a method reached by a name computed at run time,
as with send(name), escapes it.
"""

from rpyyarv import insns
from rpyyarv import optable
from rpyyarv import symbols
from rpyyarv.error import RPyYarvError, UnsupportedOperation
from rpyyarv.iseq import W_CallInfo, W_ISeq
from rpyyarv.objects.float import W_Float
from rpyyarv.objects.main import W_Main
from rpyyarv.objects.string import ENC_BINARY, ENC_UTF8, W_String
from rpyyarv.objects.symbol import W_Symbol, newsymbol
from rpyyarv.objects.transparent import (W_Bignum, W_Integer, newbig, newint,
                                         w_false, w_nil, w_true)
from rpyyarv.rlib import elidable, rbigint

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

# What rpyyarv_value_kind() says a VALUE is (boot_shim.h)
KIND_FLOAT = 1
KIND_BIGNUM = 2
KIND_SYMBOL = 3
KIND_STRING_UTF8 = 4
KIND_STRING_BINARY = 5
KIND_STRING_OTHER = 6
KIND_STRING_MUTABLE = 7

STATEFUL = {
    insns.GETGLOBAL: 'a global variable',
    insns.SETGLOBAL: 'a global variable',
    insns.GETINSTANCEVARIABLE: 'an instance variable',
    insns.SETINSTANCEVARIABLE: 'an instance variable',
    insns.GETCLASSVARIABLE: 'a class variable',
    insns.SETCLASSVARIABLE: 'a class variable',
    insns.SETCONSTANT: 'a constant definition',
    insns.DEFINECLASS: 'a class definition',
}

STATEFUL_CALLS = dict.fromkeys([
    'instance_variable_get', 'instance_variable_set', 'class_variable_get',
    'class_variable_set', 'const_get', 'const_set', 'define_method',
    'remove_method', 'undef_method', 'eval', 'instance_eval', 'class_eval',
    'module_eval', 'binding', 'srand'], True)


class State(object):
    _immutable_fields_ = ['main?', 'direct?']

    def __init__(self):
        self.mids = {}
        self.ids = {}
        self.syms = {}
        self.main = 0
        self.direct = False
        self.entries = {}
        self.cruby_iseqs = {}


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


def check_stateless(w_iseq, path):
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


def call(mid, w_recv, args_w, w_block):
    if w_block is not None:
        raise UnsupportedOperation("a delegated call to '%s' cannot pass a "
                                   "block yet" % symbols.name_of(mid))
    argc = len(args_w)
    if argc > MAX_ARGS:
        raise UnsupportedOperation(
            "a delegated call to '%s' passes %d arguments; at most %d can "
            "cross yet" % (symbols.name_of(mid), argc, MAX_ARGS))
    a0 = to_value(mid, args_w[0], 0) if argc > 0 else QNIL
    a1 = to_value(mid, args_w[1], 1) if argc > 1 else QNIL
    a2 = to_value(mid, args_w[2], 2) if argc > 2 else QNIL
    recv = to_value(mid, w_recv, RECV_SLOT)
    if state.direct:
        v = call_direct(mid, recv, argc, a0, a1, a2)
    else:
        v = call_cruby(recv, cruby_id(mid), argc, a0, a1, a2)
    if v == QUNDEF:
        raise UnsupportedOperation(
            "the delegated call to '%s' raised %s on CRuby; exceptions do "
            "not cross yet" % (symbols.name_of(mid), error_message()))
    return from_value(mid, v)


def to_value(mid, w_value, slot):
    """The VALUE for w_value; one made on CRuby's heap stays in slot until
    the slot's next use."""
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
        if not w_value.frozen:
            raise UnsupportedOperation(
                "a delegated call to '%s' cannot pass the unfrozen String "
                "%s; only frozen Strings cross yet"
                % (symbols.name_of(mid), w_value.repr()))
        return string_arg(slot, w_value.str_w(),
                          int(w_value.encoding == ENC_BINARY))
    elif isinstance(w_value, W_Main):
        return state.main
    raise UnsupportedOperation(
        "a delegated call to '%s' cannot pass %s; only Integers, Floats, "
        "Symbols, frozen Strings, nil, true, false and main cross yet"
        % (symbols.name_of(mid), w_value.repr()))


def from_value(mid, v):
    """Copies v, which CRuby keeps alive until the next delegated call."""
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
    if kind == KIND_STRING_UTF8:
        return W_String(string_value(v), ENC_UTF8, frozen=True)
    if kind == KIND_STRING_BINARY:
        return W_String(string_value(v), ENC_BINARY, frozen=True)
    if kind == KIND_STRING_OTHER:
        raise UnsupportedOperation(
            "the delegated call to '%s' returned a String in %s; only UTF-8, "
            "US-ASCII and binary Strings cross yet"
            % (symbols.name_of(mid), encoding_name(v)))
    if kind == KIND_STRING_MUTABLE:
        raise UnsupportedOperation(
            "the delegated call to '%s' returned an unfrozen String; only "
            "frozen Strings cross yet" % symbols.name_of(mid))
    raise UnsupportedOperation(
        "the delegated call to '%s' returned a mutable object, which cannot "
        "cross yet" % symbols.name_of(mid))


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
    return boot.delegate_call(recv, ident, argc, a0, a1, a2)


def intern_id(name):
    from rpyyarv import boot
    return boot.intern_id(name)


def error_message():
    from rpyyarv import boot
    return boot.delegation_error()


def direct_compile(recv, ident, argc, a0, a1, a2):
    from rpyyarv import boot
    return boot.direct_compile(recv, ident, argc, a0, a1, a2)


def direct_run(address, recv, ident, argc, a0, a1, a2):
    from rpyyarv import boot
    return boot.direct_run(address, recv, ident, argc, a0, a1, a2)


def direct_stale():
    from rpyyarv import boot
    return boot.direct_stale()


def float_arg(slot, x):
    from rpyyarv import boot
    return boot.float_arg(slot, x)


def integer_arg(slot, decimal):
    from rpyyarv import boot
    return boot.integer_arg(slot, decimal)


def string_arg(slot, s, binary):
    from rpyyarv import boot
    return boot.string_arg(slot, s, binary)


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
