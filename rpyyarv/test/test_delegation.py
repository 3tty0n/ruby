"""--delegate, with CRuby replaced by a Python stand-in.

test_boot_ctypes.py drives the C side of a delegated call on a real CRuby.
"""

import pytest

from rpyyarv import delegation
from rpyyarv import loader
from rpyyarv import symbols
from rpyyarv.error import UnsupportedOperation
from rpyyarv.iseq import W_ISeq
from rpyyarv.objects import klass
from rpyyarv.objects.array import W_Array
from rpyyarv.objects.float import W_Float
from rpyyarv.objects.string import ENC_BINARY, ENC_UTF8, W_String
from rpyyarv.objects.symbol import W_Symbol, newsymbol
from rpyyarv.objects.transparent import (W_Bignum, W_Fixnum, W_Integer,
                                         w_false, w_nil, w_true)
from rpyyarv.rlib import rbigint

MAIN = 0x7f00


def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)


class Sym(str):
    pass


class Str(object):
    def __init__(self, text, enc='UTF-8', frozen=True):
        self.text, self.enc, self.frozen = text, enc, frozen

    def __eq__(self, other):
        return (isinstance(other, Str) and
                (self.text, self.enc, self.frozen) ==
                (other.text, other.enc, other.frozen))

    def __repr__(self):
        return 'Str(%r, %r, %r)' % (self.text, self.enc, self.frozen)


class RbError(object):
    """A CRuby exception object."""

    def __init__(self, name, token=-1):
        self.name, self.token = name, token


class RbRaise(Exception):
    """A CRuby exception in flight through the fake's Python frames."""

    def __init__(self, exc):
        Exception.__init__(self, exc.name)
        self.exc = exc


class Proxy(object):
    """An RPyYARV::Proxy."""

    def __init__(self, handle):
        self.handle = handle


class FakeCRuby(object):
    """Runs a delegated call in Python and records what crossed. A heap
    VALUE lives in self.heap; one made for an argument is freed as soon as
    its slot is reused, as CRuby's GC could."""

    def __init__(self):
        self.calls = []
        self.methods = {'fib': fib, 'echo': lambda *args: args[0]}
        self.names = {}
        self.result = None
        self.heap = {}
        self.allocated = 0
        self.slots = {}
        self.held = []
        self.constants = {}
        self.error = None
        self.dropped = []
        self.argv = {}

    def new(self, obj):
        for v, other in self.heap.items():
            if other is obj and isinstance(obj, (list, dict, Proxy)):
                return v
        v = 0x10000 + 8 * self.allocated
        self.allocated += 1
        self.heap[v] = obj
        return v

    def pin(self, slot, v):
        if slot in self.slots:
            del self.heap[self.slots[slot]]
        self.slots[slot] = v
        return v

    def encode(self, obj):
        if obj is None:
            return delegation.QNIL
        if obj is True:
            return delegation.QTRUE
        if obj is False:
            return delegation.QFALSE
        if obj == 'main':
            return MAIN
        if isinstance(obj, int) and not isinstance(obj, bool) and \
                delegation.FIXNUM_MIN <= obj <= delegation.FIXNUM_MAX:
            return (obj << 1) | 1
        if isinstance(obj, Sym):
            return 2 * self.intern_id(obj) + 0x0c00
        return self.new(obj)

    def decode(self, v):
        if v & 1:
            return v >> 1
        if v >= 0x0c00 and v < 0x10000 and v != MAIN:
            return Sym(self.name_of((v - 0x0c00) // 2))
        if v in self.heap:
            return self.heap[v]
        return {delegation.QNIL: None, delegation.QTRUE: True,
                delegation.QFALSE: False, MAIN: 'main'}[v]

    def intern_id(self, name):
        return self.names.setdefault(name, 2 * len(self.names) + 0x100)

    def name_of(self, ident):
        return [n for n, i in self.names.items() if i == ident][0]

    def call(self, recv, ident, argc, a0, a1, a2, block=None):
        return self.call_values(recv, ident, [a0, a1, a2][:argc], block)

    def call_values(self, recv, ident, values, block=None):
        name = self.name_of(ident)
        args = [self.decode(a) for a in values]
        if block is not None:
            args.append(block)
        w_recv = self.decode(recv)
        self.calls.append((name, w_recv, args))
        if self.result is not None:
            if self.result == delegation.QUNDEF:
                self.error = RbError('ZeroDivisionError')
            return self.result
        try:
            return self.encode(self.dispatch(name, w_recv, args))
        except RbRaise as e:
            self.error = e.exc
            return delegation.QUNDEF

    def dispatch(self, name, w_recv, args):
        if w_recv == 'main' or name in self.methods:
            return self.methods[name](*args)
        if hasattr(w_recv, 'rb_' + name):
            return getattr(w_recv, 'rb_' + name)(*args)
        if callable(w_recv) and name == 'call':
            return w_recv(*args)
        return getattr(self, 'list_' + name)(w_recv, *args)

    def delegation_exception(self):
        return self.encode(self.error)

    def error_token(self):
        return self.error.token

    def call_with_block(self, recv, ident, argc, a0, a1, a2, block):
        return self.call(recv, ident, argc, a0, a1, a2,
                         self.python_block(block))

    def python_block(self, block):
        """A CRuby block is a Python callable; an RPyYARV one calls back."""
        blk = self.decode(block)
        if isinstance(blk, Proxy):
            proxy = blk
            blk = lambda *args: self.send(proxy, 'call', *args)
        return blk

    def set_arg(self, i, v):
        self.argv[i] = v

    def callv(self, recv, ident, argc, block):
        values = [self.argv[i] for i in range(argc)]
        if block == delegation.QNIL:
            return self.call_values(recv, ident, values)
        return self.call_values(recv, ident, values, self.python_block(block))

    def const_get(self, cbase, ident):
        if cbase != delegation.QNIL:
            scope = self.decode(cbase)
            return self.encode(getattr(scope, 'const_' + self.name_of(ident)))
        return self.encode(self.constants[self.name_of(ident)])

    def list_each(self, items, blk):
        for x in items:
            blk(x)
        return items

    def list_size(self, items):
        return len(items)

    def list_push(self, items, x):
        items.append(x)
        return items

    def list_first(self, items):
        return items[0]

    def send(self, proxy, name, *args, **kw):
        """CRuby calling name on an RPyYARV::Proxy, with block= a Python
        callable as a CRuby block."""
        block = kw.get('block')
        status, v = delegation.callback(
            proxy.handle, self.intern_id(name), len(args),
            [self.encode(a) for a in args],
            delegation.QNIL if block is None else self.new(block))
        if status == delegation.CALLBACK_NO_METHOD:
            raise NameError(name)
        if status == delegation.CALLBACK_RAISE:
            raise RbRaise(self.decode(v))
        if status == delegation.CALLBACK_ERROR:
            raise RbRaise(RbError(delegation.state.callback_error,
                                  self.decode(v) if v & 1 else -1))
        return self.decode(v)

    def responds(self, proxy, name):
        """respond_to_missing? on an RPyYARV::Proxy."""
        status, v = delegation.callback(proxy.handle, self.intern_id(name),
                                        -1, [], delegation.QNIL)
        assert status == delegation.CALLBACK_OK
        return self.decode(v)

    def hold(self, v):
        self.held.append(v)
        return len(self.held) - 1

    def held_value(self, i):
        return self.held[i]

    def release(self, i):
        self.held[i] = None

    def proxy_arg(self, slot, handle, klass):
        return self.pin(slot, self.new(Proxy(handle)))

    def proxy_class_new(self):
        return self.new(object())

    def proxy_handle(self, v):
        return self.heap[v].handle

    def dropped_pop(self):
        return self.dropped.pop() if self.dropped else -1

    def float_arg(self, slot, x):
        return self.pin(slot, self.new(x))

    def integer_arg(self, slot, decimal):
        n = int(decimal)
        if delegation.FIXNUM_MIN <= n <= delegation.FIXNUM_MAX:
            return (n << 1) | 1
        return self.pin(slot, self.new(n))

    def string_arg(self, slot, text, binary, frozen):
        return self.pin(slot, self.new(Str(text, 'BINARY' if binary
                                           else 'UTF-8', bool(frozen))))

    def id2sym(self, ident):
        return 2 * ident + 0x0c00

    def value_kind(self, v):
        obj = self.decode(v)
        if isinstance(obj, float):
            return delegation.KIND_FLOAT
        if isinstance(obj, int):
            return delegation.KIND_BIGNUM
        if isinstance(obj, Sym):
            return delegation.KIND_SYMBOL
        if isinstance(obj, Proxy):
            return delegation.KIND_PROXY
        if isinstance(obj, Str):
            kind = {'UTF-8': delegation.KIND_STRING_UTF8,
                    'US-ASCII': delegation.KIND_STRING_UTF8,
                    'BINARY': delegation.KIND_STRING_BINARY}.get(
                        obj.enc, delegation.KIND_STRING_OTHER)
            return kind if obj.frozen else kind | delegation.KIND_UNFROZEN
        return 0

    def float_value(self, v):
        return self.heap[v]

    def integer_str(self, v):
        return str(self.heap[v])

    def string_value(self, v):
        return self.heap[v].text

    def symbol_name(self, v):
        return str(self.decode(v))

    def id2sym_name(self, ident):
        return self.name_of(ident)

    def encoding_name(self, v):
        return self.heap[v].enc


class EveryISeq(object):
    """As if CRuby had evaluated the test program too."""

    def __contains__(self, w_iseq):
        return True


@pytest.fixture
def cruby(monkeypatch):
    fake = FakeCRuby()
    monkeypatch.setattr(delegation.state, 'mids', {})
    monkeypatch.setattr(delegation.state, 'ids', {})
    monkeypatch.setattr(delegation.state, 'syms', {})
    monkeypatch.setattr(delegation.state, 'main', MAIN)
    monkeypatch.setattr(delegation.state, 'cruby_iseqs', EveryISeq())
    monkeypatch.setattr(delegation, 'call_cruby', fake.call)
    monkeypatch.setattr(delegation, 'intern_id', fake.intern_id)
    for name in ['float_arg', 'integer_arg', 'string_arg', 'id2sym',
                 'value_kind', 'float_value', 'integer_str', 'string_value',
                 'symbol_name', 'encoding_name', 'hold', 'release',
                 'proxy_arg', 'proxy_class_new', 'proxy_handle',
                 'dropped_pop',
                 'call_with_block', 'const_get', 'delegation_exception',
                 'error_token', 'set_arg', 'callv']:
        monkeypatch.setattr(delegation, name, getattr(fake, name))
    monkeypatch.setattr(delegation, 'held', fake.held_value)
    monkeypatch.setattr(delegation.state, 'handles_w', [])
    monkeypatch.setattr(delegation.state, 'free_handles', [])
    monkeypatch.setattr(delegation.state, 'proxy_classes', {})
    monkeypatch.setattr(delegation.state, 'mids_by_id', {})
    monkeypatch.setattr(delegation.state, 'callbacks', False)
    monkeypatch.setattr(delegation.state, 'direct', False)
    monkeypatch.setattr(delegation.state, 'pending', {})
    monkeypatch.setattr(delegation, 'error_message',
                        lambda: '#<ZeroDivisionError: divided by 0>')
    return fake


FIB = '''
def fib(n)
  n < 2 ? n : fib(n - 1) + fib(n - 2)
end
'''


def test_a_delegated_call_leaves_once_and_recursion_stays_on_cruby(
        cruby, ruby_program):
    delegation.configure('fib')
    assert ruby_program(FIB + 'puts fib(20)') == '6765\n'
    assert cruby.calls == [('fib', 'main', [20])]


def test_an_rpyyarv_self_calls_a_delegated_method_on_main(
        cruby, ruby_program, monkeypatch):
    monkeypatch.setattr(delegation, 'owns', lambda iseq: False)
    delegation.configure('fib')
    source = FIB + 'class Runner\n  def run = fib(10)\nend\nputs Runner.new.run'
    assert ruby_program(source) == '55\n'
    assert cruby.calls == [('fib', 'main', [10])]


def test_methods_not_named_stay_in_rpyyarv(cruby, ruby_program):
    delegation.configure('fib')
    source = FIB + 'def twice(x) = x * 2\nputs twice(fib(10))'
    assert ruby_program(source) == '110\n'
    assert cruby.calls == [('fib', 'main', [10])]


def test_send_delegates_too(cruby, ruby_program):
    delegation.configure('fib')
    assert ruby_program(FIB + 'puts send(:fib, 12)') == '144\n'
    assert cruby.calls == [('fib', 'main', [12])]


def test_without_delegate_nothing_crosses(cruby, ruby_program):
    assert ruby_program(FIB + 'puts fib(10)') == '55\n'
    assert cruby.calls == []


@pytest.mark.parametrize('w_value, expected', [
    (w_nil, None), (w_true, True), (w_false, False), (W_Fixnum(0), 0),
    (W_Fixnum(-1), -1),
    (W_Fixnum(delegation.FIXNUM_MAX), delegation.FIXNUM_MAX),
    (W_Fixnum(delegation.FIXNUM_MIN), delegation.FIXNUM_MIN),
    (W_Fixnum(delegation.FIXNUM_MAX + 1), delegation.FIXNUM_MAX + 1),
    (W_Fixnum(delegation.FIXNUM_MIN - 1), delegation.FIXNUM_MIN - 1),
    (W_Bignum(rbigint.fromlong(2 ** 70)), 2 ** 70),
    (W_Float(1.5), 1.5), (W_Float(-0.0), -0.0), (W_Float(1e300), 1e300),
    (newsymbol(symbols.intern('a')), Sym('a')),
    (W_String('x', frozen=True), Str('x')),
    (W_String('\xff', ENC_BINARY, frozen=True), Str('\xff', 'BINARY'))])
def test_immutable_values_cross_by_value(cruby, w_value, expected):
    mid = symbols.intern('fib')
    v = delegation.to_value(mid, w_value, 0)
    assert cruby.decode(v) == expected
    w_back = delegation.from_value(mid, v)
    if expected is None or expected is True or expected is False:
        assert w_back is w_value
    elif isinstance(w_value, W_Symbol):
        assert w_back is w_value
    elif isinstance(w_value, W_String):
        assert (w_back.str_w(), w_back.encoding, w_back.frozen) == (
            w_value.str_w(), w_value.encoding, True)
    elif isinstance(w_value, W_Float):
        assert repr(w_back.floatval) == repr(expected)
    else:
        assert w_back.to_s_str() == str(expected)


def test_a_us_ascii_result_reads_as_utf8(cruby):
    w_back = delegation.from_value(symbols.intern('fib'),
                                   cruby.new(Str('ab', 'US-ASCII')))
    assert (w_back.str_w(), w_back.encoding, w_back.frozen) == (
        'ab', ENC_UTF8, True)


def test_a_bignum_result_inside_a_word_is_a_fixnum_again(cruby):
    w_back = delegation.from_value(symbols.intern('fib'),
                                   cruby.new(delegation.FIXNUM_MAX + 1))
    assert isinstance(w_back, W_Integer) and not isinstance(w_back, W_Bignum)
    assert w_back.int_w() == delegation.FIXNUM_MAX + 1


@pytest.mark.parametrize('w_value', [
    W_String('x'), klass.w_object_class])
def test_unfrozen_strings_and_classes_are_refused(cruby, w_value):
    with pytest.raises(UnsupportedOperation) as info:
        delegation.to_value(symbols.intern('fib'), w_value, 0)
    assert info.value.msg.startswith("a delegated call to 'fib' cannot pass")
    assert not delegation.state.callbacks


def test_an_unfrozen_string_result_is_copied_unfrozen(cruby):
    w_back = delegation.from_value(symbols.intern('fib'),
                                   cruby.new(Str('x', frozen=False)))
    assert (w_back.str_w(), w_back.frozen) == ('x', False)


def test_a_string_in_another_encoding_is_refused(cruby):
    with pytest.raises(UnsupportedOperation) as info:
        delegation.from_value(symbols.intern('fib'),
                              cruby.new(Str('x', 'Shift_JIS')))
    assert info.value.msg == ("the delegated call to 'fib' returned a String "
                              "in Shift_JIS; only UTF-8, US-ASCII and binary "
                              "Strings cross yet")


def test_every_argument_is_alive_when_the_call_starts(cruby, ruby_program):
    delegation.configure('three')
    cruby.methods['three'] = lambda a, b, c: a + b + c
    source = 'def three(a, b, c) = a + b + c\nputs three(1.5, 2.5, 3.0)'
    assert ruby_program(source) == '7.0\n'
    assert cruby.calls == [('three', 'main', [1.5, 2.5, 3.0])]


def test_floats_and_symbols_cross_a_program(cruby, ruby_program):
    delegation.configure('echo')
    source = ('# frozen_string_literal: true\ndef echo(x) = x\n'
              'puts echo(0.1)\nputs echo(:sym)\nputs echo(2 ** 80)\n'
              'puts echo("s")')
    assert ruby_program(source) == '0.1\nsym\n%d\ns\n' % 2 ** 80
    assert [args for _, _, args in cruby.calls] == [
        [0.1], [Sym('sym')], [2 ** 80], [Str('s')]]


def test_the_cruby_symbol_is_made_once(cruby, ruby_program):
    delegation.configure('echo')
    made = []
    original = cruby.id2sym
    cruby_id2sym = lambda ident: made.append(ident) or original(ident)
    delegation.id2sym = cruby_id2sym
    ruby_program('def echo(x) = x\necho(:a)\necho(:a)')
    assert len(made) == 1


def expect_refusal(ruby_program, source, msg):
    with pytest.raises(UnsupportedOperation) as info:
        ruby_program(source)
    assert info.value.msg == msg


def test_an_unfrozen_string_argument_is_refused(cruby, ruby_program):
    delegation.configure('fib')
    expect_refusal(ruby_program, FIB + 'fib("a" + "")',
                   "a delegated call to 'fib' cannot pass the unfrozen String "
                   "\"a\"; only frozen Strings cross yet")
    assert cruby.calls == []


def test_more_than_three_arguments_cross_through_the_argv_slots(
        cruby, ruby_program):
    delegation.configure('five')
    cruby.methods['five'] = lambda a, b, c, d, e: a + b + c + d + e
    source = ('def five(a, b, c, d, e) = a + b + c + d + e\n'
              'puts five(1.5, 2.5, 3.0, 4, 2 ** 70)')
    assert ruby_program(source) == '%r\n' % (11.0 + 2 ** 70)
    assert cruby.calls == [('five', 'main', [1.5, 2.5, 3.0, 4, 2 ** 70])]


def test_a_block_crosses_with_more_than_three_arguments(cruby, ruby_program):
    delegation.configure('four')
    cruby.methods['four'] = lambda a, b, c, d, blk: blk(a + b + c + d)
    source = ('def four(a, b, c, d) = yield(a + b + c + d)\n'
              'puts four(1, 2, 3, 4) { |x| x * 10 }')
    assert ruby_program(source) == '100\n'


def test_more_than_128_arguments_are_refused(cruby, ruby_program):
    delegation.configure('many')
    cruby.methods['many'] = lambda *xs: len(xs)
    call = 'many(%s)' % ', '.join(['1'] * 128)
    assert ruby_program('def many(*xs) = xs.size\nputs ' + call) == '128\n'
    expect_refusal(ruby_program, 'def many(*xs) = xs.size\n' +
                   call.replace('(', '(1, '),
                   "a delegated call to 'many' passes 129 arguments; at most "
                   "128 can cross yet")


def test_a_result_that_cannot_cross_is_refused(cruby, ruby_program):
    delegation.configure('fib')
    cruby.result = cruby.new(Str('x', 'Shift_JIS'))
    expect_refusal(ruby_program, FIB + 'fib(3)',
                   "the delegated call to 'fib' returned a String in "
                   "Shift_JIS; only UTF-8, US-ASCII and binary Strings cross "
                   "yet")


def test_an_exception_on_cruby_stops_the_program(cruby, ruby_program):
    delegation.configure('fib')
    cruby.result = delegation.QUNDEF
    expect_refusal(ruby_program, FIB + 'fib(3)',
                   "the delegated call to 'fib' raised #<ZeroDivisionError: "
                   "divided by 0> on CRuby")


def test_the_cruby_id_is_interned_once(cruby, ruby_program):
    delegation.configure('fib')
    ruby_program(FIB + 'fib(3)\nfib(4)')
    assert len(cruby.calls) == 2
    assert list(cruby.names) == ['fib']


@pytest.mark.parametrize('source, what', [
    ('$x = 1', 'a global variable'),
    ('def f = $x', 'a global variable'),
    ('def f = @x', 'an instance variable'),
    ('def f\n  [1].each { @x = 1 }\nend', 'an instance variable'),
])
def test_files_cruby_evaluates_must_not_hold_state(compile_source, source,
                                                    what):
    w_iseq = loader.load_dump(compile_source(source))
    with pytest.raises(UnsupportedOperation) as info:
        delegation.check_stateless(w_iseq, 'lib.rb')
    assert info.value.msg == ('lib.rb uses %s, which --delegate cannot '
                              'share with CRuby' % what)


def test_class_bodies_and_constants_may_hold_state(compile_source):
    w_iseq = loader.load_dump(compile_source(
        'LIMIT = 10\nclass C\n  @@n = 0\n  def initialize = @x = $y\n'
        '  def get = instance_variable_get(:@x)\nend\nmodule M\nend'),
        cruby_classes=True)
    delegation.check_stateless(w_iseq, 'lib.rb')


def test_files_cruby_evaluates_must_not_call_into_state(compile_source):
    w_iseq = loader.load_dump(compile_source('def f(o) = o.instance_eval(1)'))
    with pytest.raises(UnsupportedOperation) as info:
        delegation.check_stateless(w_iseq, 'lib.rb')
    assert info.value.msg == ('lib.rb calls instance_eval, which --delegate '
                              'cannot share with CRuby')


def test_methods_over_their_arguments_may_be_evaluated_twice(compile_source):
    w_iseq = loader.load_dump(compile_source(
        FIB + 'def tak(x, y, z)\n  y < x ? tak(tak(x - 1, y, z), '
        'tak(y - 1, z, x), tak(z - 1, x, y)) : z\nend'))
    delegation.check_stateless(w_iseq, 'lib.rb')


def test_a_method_from_a_file_cruby_evaluates_is_delegated(compile_source,
                                                           monkeypatch):
    monkeypatch.setattr(delegation.state, 'mids', {})
    monkeypatch.setattr(delegation.state, 'cruby_iseqs', {})
    delegation.configure('fib')
    w_iseq = loader.load_dump(compile_source(FIB))
    delegation.check_stateless(w_iseq, 'lib.rb')
    w_fib, = [w for w in w_iseq.consts if isinstance(w, W_ISeq)]
    assert delegation.runs_on_cruby(symbols.intern('fib'), w_fib)


def test_a_method_cruby_did_not_evaluate_is_refused(cruby, ruby_program,
                                                    monkeypatch):
    # CRuby has a rand of its own, which would run instead and return 0
    monkeypatch.setattr(delegation.state, 'cruby_iseqs', {})
    delegation.configure('rand')
    with pytest.raises(UnsupportedOperation) as info:
        ruby_program('def rand(n)\n  n\nend\nputs rand(1)')
    assert info.value.msg.startswith(
        "'rand' is named by --delegate but defined in ")
    assert info.value.msg.endswith(
        ", which CRuby does not evaluate; define it in a file loaded with "
        "require_relative")
    assert cruby.calls == []


class FakeYJIT(object):
    """--delegate-direct's view of CRuby: entries it compiles and drops."""

    def __init__(self, cruby):
        self.cruby = cruby
        self.compiled = []
        self.current = {}
        self.stale = False
        self.give = None

    def compile(self, recv, ident, argc, a0, a1, a2):
        name = self.cruby.name_of(ident)
        self.compiled.append(name)
        if self.give is not None:
            return self.give
        self.current[name] = 0x1000 + 0x10 * len(self.compiled)
        return self.current[name]

    def run(self, address, recv, ident, argc, a0, a1, a2):
        self.stale = address != self.current[self.cruby.name_of(ident)]
        if self.stale:
            return delegation.QUNDEF
        if argc > delegation.MAX_ARGS:
            return self.cruby.callv(recv, ident, argc, delegation.QNIL)
        return self.cruby.call(recv, ident, argc, a0, a1, a2)


@pytest.fixture
def yjit(cruby, monkeypatch):
    fake = FakeYJIT(cruby)
    monkeypatch.setattr(delegation.state, 'direct', True)
    monkeypatch.setattr(delegation.state, 'entries', {})
    monkeypatch.setattr(delegation, 'direct_compile', fake.compile)
    monkeypatch.setattr(delegation, 'direct_run', fake.run)
    monkeypatch.setattr(delegation, 'direct_stale', lambda: fake.stale)
    return fake


def test_direct_compiles_once_and_runs_the_registered_entry(yjit,
                                                            ruby_program):
    delegation.configure_direct('fib')
    assert ruby_program(FIB + 'puts fib(10)\nputs fib(12)') == '55\n144\n'
    assert yjit.compiled == ['fib']
    assert yjit.cruby.calls == [('fib', 'main', [10]), ('fib', 'main', [12])]


def test_direct_registers_again_when_cruby_drops_the_entry(yjit,
                                                           ruby_program):
    delegation.configure_direct('fib')
    source = FIB + 'puts fib(10)\nfib(1)\nputs fib(12)'
    original = yjit.run
    dropped = []

    def drop_after_two(address, *rest):
        if len(yjit.cruby.calls) == 2 and not dropped:
            dropped.append(yjit.current['fib'])
            yjit.current['fib'] = 0x9990
        return original(address, *rest)

    delegation.direct_run = drop_after_two
    assert ruby_program(source) == '55\n144\n'
    assert yjit.compiled == ['fib', 'fib']
    assert len(yjit.cruby.calls) == 3


def test_direct_runs_more_than_three_arguments_from_the_argv_slots(
        yjit, ruby_program):
    delegation.configure_direct('four')
    yjit.cruby.methods['four'] = lambda a, b, c, d: a * b * c * d
    source = 'def four(a, b, c, d) = a * b * c * d\nputs four(1.5, 2, 3, 4)'
    assert ruby_program(source) == '36.0\n'
    assert yjit.compiled == ['four']
    assert yjit.cruby.calls == [('four', 'main', [1.5, 2, 3, 4])]


@pytest.mark.parametrize('give, msg', [
    (0, "YJIT gave no entry for 'fib'; --delegate-direct needs --yjit"),
    (1, "compiling 'fib' for --delegate-direct raised #<ZeroDivisionError: "
        "divided by 0> on CRuby"),
    (2, "--delegate-direct cannot run 'fib': CRuby's method is not defined "
        "in Ruby or forwards its arguments with (...)"),
])
def test_direct_without_an_entry_stops(yjit, ruby_program, give, msg):
    delegation.configure_direct('fib')
    yjit.give = give
    expect_refusal(ruby_program, FIB + 'fib(3)', msg)
    assert yjit.cruby.calls == []


def test_a_cruby_object_crosses_as_a_proxy_that_sends_back(cruby,
                                                           ruby_program):
    delegation.configure('make')
    items = []
    cruby.methods['make'] = lambda: items
    source = ('def make = []\n'
              'a = make\na.push(1)\na.push(2.5)\nputs a.size\n'
              'puts a.first')
    assert ruby_program(source) == '2\n1\n'
    assert items == [1, 2.5]
    assert [c[0] for c in cruby.calls] == ['make', 'push', 'push', 'size',
                                          'first']
    assert not delegation.state.callbacks


def test_a_cruby_proxy_goes_back_as_the_same_object(cruby, ruby_program):
    delegation.configure('make,size_of')
    items = [1, 2, 3]
    cruby.methods['make'] = lambda: items
    cruby.methods['size_of'] = lambda xs: len(xs) if xs is items else -1
    source = 'def make = []\ndef size_of(a) = 0\nputs size_of(make)'
    assert ruby_program(source) == '3\n'


def test_a_cruby_proxy_frees_its_place_when_collected(cruby, monkeypatch):
    w_proxy = delegation.from_value(symbols.intern('make'), cruby.new([1]))
    assert cruby.held[w_proxy.index] is not None
    dead = [w_proxy]
    monkeypatch.setattr(delegation.cruby_proxies, 'next_dead',
                        lambda: dead.pop() if dead else None)
    delegation.cruby_proxies.finalizer_trigger()
    assert cruby.held == [None]


def test_an_rpyyarv_object_crosses_as_a_proxy_cruby_calls_back(
        cruby, ruby_program):
    delegation.configure('grow')
    seen = []

    def grow(proxy):
        seen.append(cruby.send(proxy, 'length'))
        cruby.send(proxy, 'push', 4.5)
        seen.append(cruby.responds(proxy, 'push'))
        return proxy

    cruby.methods['grow'] = grow
    source = ('def grow(a) = a\n'
              'a = [1, 2]\nb = grow(a)\nputs a.length\nputs a[2]\n'
              'puts a.equal?(b)')
    assert ruby_program(source) == '3\n4.5\ntrue\n'
    assert seen == [2, True]
    assert delegation.state.callbacks


def test_a_missing_method_in_a_callback_is_a_no_method(cruby, ruby_program):
    delegation.configure('poke')

    def poke(proxy):
        assert cruby.responds(proxy, 'nope') is False
        with pytest.raises(NameError):
            cruby.send(proxy, 'nope')
        return 1

    cruby.methods['poke'] = poke
    assert ruby_program('def poke(a) = a\nputs poke([])') == '1\n'


def test_an_error_in_a_callback_does_not_escape_into_c(cruby, ruby_program):
    delegation.configure('poke')

    def poke(proxy):
        with pytest.raises(RbRaise) as info:
            cruby.send(proxy, '[]', Str('x'))
        return Str(info.value.exc.name)

    cruby.methods['poke'] = poke
    out = ruby_program('def poke(a) = a\nputs poke([])')
    assert out == 'not an integer\n'


def test_a_callback_result_string_is_copied_unfrozen(cruby, ruby_program):
    delegation.configure('show')
    cruby.methods['show'] = lambda proxy: cruby.send(proxy, 'join', Str(','))
    out = ruby_program('def show(a) = a\nputs show([1, 2])')
    assert out == '1,2\n'


def test_handles_cruby_dropped_are_reused(cruby):
    mid = symbols.intern('f')
    first = W_Array([])
    v = delegation.to_value(mid, first, 0)
    assert delegation.state.handles_w == [first]
    cruby.dropped.append(cruby.proxy_handle(v))
    second = W_Array([])
    delegation.to_value(mid, second, 0)
    assert delegation.state.handles_w == [second]


def test_an_rpyyarv_block_crosses_as_a_proc_that_calls_back(cruby,
                                                            ruby_program):
    delegation.configure('twice')
    cruby.methods['twice'] = lambda blk: blk(1) + blk(2)
    source = 'def twice = yield(1) + yield(2)\nputs twice { |x| x * 10 }'
    assert ruby_program(source) == '30\n'


def test_a_block_goes_to_a_method_of_a_cruby_object(cruby, ruby_program):
    delegation.configure('make')
    cruby.methods['make'] = lambda: [1, 2, 3]
    source = 'def make = []\ns = 0\nmake.each { |x| s += x }\nputs s'
    assert ruby_program(source) == '6\n'


def test_a_cruby_block_runs_in_rpyyarv_and_calls_back(cruby, ruby_program):
    delegation.configure('doubled')
    cruby.methods['doubled'] = lambda proxy: cruby.send(
        proxy, 'map', block=lambda x: x * 2)
    source = 'def doubled(a) = a\nputs doubled([1, 2]).inspect'
    assert ruby_program(source) == '[2, 4]\n'


def test_proc_of_a_cruby_block_is_the_block_s_proc(cruby, ruby_program,
                                                   monkeypatch):
    monkeypatch.setattr(delegation, 'owns', lambda w_iseq: False)
    delegation.configure('drive')
    cruby.methods['drive'] = lambda proxy: cruby.send(
        proxy, 'm', block=lambda x: x * 7)
    source = ('def drive(o) = o\nclass R\n  def m(&b) = proc(&b).call(3)\n'
              'end\nputs drive(R.new)')
    assert ruby_program(source) == '21\n'


def test_a_cruby_block_given_back_to_cruby_is_its_own_proc(
        cruby, ruby_program, monkeypatch):
    monkeypatch.setattr(delegation, 'owns', lambda w_iseq: False)
    delegation.configure('forward,make')
    procs = []

    def forward(proxy):
        blk = lambda x: x + 1
        procs.append(blk)
        return cruby.send(proxy, 'run', block=blk)

    def make():
        return [5]

    cruby.methods['forward'] = forward
    cruby.methods['make'] = make
    seen = []
    cruby.list_each = lambda items, blk: seen.append(blk) or items
    source = ('def forward(o) = o\ndef make = []\n'
              'class Runner\n  def run(&b) = make.each(&b)\nend\n'
              'forward(Runner.new)')
    ruby_program(source)
    assert seen == procs


def test_a_block_under_direct_takes_the_call_with_block(cruby, ruby_program,
                                                        monkeypatch):
    delegation.configure_direct('twice')
    monkeypatch.setattr(delegation.state, 'entries', {})
    monkeypatch.setattr(delegation, 'direct_compile', lambda *a: 1 / 0)
    cruby.methods['twice'] = lambda blk: blk(1) + blk(2)
    source = 'def twice = yield(1) + yield(2)\nputs twice { |x| x }'
    assert ruby_program(source) == '3\n'


class Counter(object):
    """A class CRuby defined, with its instances' state on CRuby."""

    @classmethod
    def rb_new(cls):
        return cls()

    def __init__(self):
        self.n = 0

    def rb_add(self, k):
        self.n += k
        return self

    def rb_total(self):
        return self.n


COUNTER = 'class Counter\n  def initialize = @n = 0\nend\n'


def test_a_class_cruby_evaluates_is_a_proxy_of_cruby_s(cruby, ruby_program):
    delegation.configure('nothing')
    cruby.constants['Counter'] = Counter
    source = COUNTER + 'c = Counter.new\nc.add(2)\nc.add(3)\nputs c.total'
    assert ruby_program(source) == '5\n'
    assert [c[0] for c in cruby.calls] == ['new', 'add', 'add', 'total']


def test_a_constant_cruby_evaluates_takes_cruby_s_value(cruby, ruby_program):
    delegation.configure('nothing')
    cruby.constants['LIMIT'] = 7
    assert ruby_program('LIMIT = 3\nputs LIMIT') == '7\n'


def test_a_constant_under_a_cruby_class_is_read_from_cruby(cruby,
                                                           ruby_program):
    delegation.configure('nothing')
    cruby.constants['Counter'] = Counter
    Counter.const_LIMIT = 9
    try:
        assert ruby_program(COUNTER + 'puts Counter::LIMIT') == '9\n'
    finally:
        del Counter.const_LIMIT


def test_reopening_a_class_rpyyarv_defines_is_refused(cruby, ruby_program):
    delegation.configure('nothing')
    cruby.constants['Integer'] = Counter
    expect_refusal(ruby_program, 'class Integer\nend',
                   'a file CRuby evaluates reopens Integer, which RPyYARV '
                   'defines too')


def test_a_cruby_object_goes_to_a_delegated_method(cruby, ruby_program):
    delegation.configure('total_of')
    cruby.constants['Counter'] = Counter
    cruby.methods['total_of'] = lambda c: c.rb_total() * 10
    source = (COUNTER + 'def total_of(c) = 0\n'
              'c = Counter.new.add(4)\nputs total_of(c)')
    assert ruby_program(source) == '40\n'


def test_classes_stay_rpyyarv_s_without_delegate(cruby, ruby_program):
    assert ruby_program('class K\n  def v = 1\nend\nputs K.new.v') == '1\n'
    assert cruby.calls == []


def test_a_cruby_exception_goes_through_rpyyarv_back_to_cruby_unchanged(
        cruby, ruby_program, monkeypatch):
    monkeypatch.setattr(delegation, 'owns', lambda w_iseq: False)
    delegation.configure('outer,boom')
    boom = RbError('KeyError')
    caught = []

    def raise_boom():
        raise RbRaise(boom)

    def outer(proxy):
        try:
            cruby.send(proxy, 'go')
        except RbRaise as e:
            caught.append(e.exc)
        return 1

    cruby.methods['boom'] = raise_boom
    cruby.methods['outer'] = outer
    source = ('def boom = 0\ndef outer(o) = 0\n'
              'class G\n  def go = boom + 1\nend\nputs outer(G.new)')
    assert ruby_program(source) == '1\n'
    assert caught == [boom]


def test_an_rpyyarv_error_through_cruby_comes_back_as_itself(cruby,
                                                             ruby_program):
    delegation.configure('apply')
    cruby.methods['apply'] = lambda proxy: cruby.send(proxy, '[]', Str('x'))
    with pytest.raises(UnsupportedOperation) as info:
        ruby_program('def apply(o) = 0\napply([])')
    assert not isinstance(info.value, delegation.CRubyError)
    assert info.value.msg == 'not an integer'
    assert delegation.state.pending == {}


def test_break_from_a_block_cruby_yields_to_leaves_the_call(cruby,
                                                            ruby_program):
    delegation.configure('twice')
    cruby.methods['twice'] = lambda blk: blk(1) + blk(2)
    source = ('def twice = yield(1) + yield(2)\n'
              'puts twice { |x| break 99 if x == 2; x }')
    assert ruby_program(source) == '99\n'
    assert delegation.state.pending == {}


def test_a_cruby_exception_reaching_the_top_stops_with_its_message(
        cruby, ruby_program):
    delegation.configure('boom')

    def boom():
        raise RbRaise(RbError('ArgumentError'))

    cruby.methods['boom'] = boom
    with pytest.raises(delegation.CRubyError) as info:
        ruby_program('def boom = 0\nboom')
    assert info.value.w_exc is not None


RESCUING = 'def guarded(o)\n  o.run\nrescue KeyError\n  0\nend\n'


def test_a_method_rpyyarv_cannot_load_is_left_to_cruby(compile_source,
                                                         monkeypatch):
    monkeypatch.setattr(delegation.state, 'mids', {})
    monkeypatch.setattr(delegation.state, 'cruby_iseqs', {})
    w_iseq = loader.load_dump(compile_source(RESCUING), cruby_classes=True)
    delegation.check_stateless(w_iseq, 'lib.rb')
    w_body, = [w for w in w_iseq.consts if isinstance(w, W_ISeq)]
    assert w_body.code == []
    delegation.configure('guarded')
    assert delegation.runs_on_cruby(symbols.intern('guarded'), w_body)


def test_a_method_rpyyarv_cannot_load_must_be_delegated(compile_source,
                                                        monkeypatch):
    monkeypatch.setattr(delegation.state, 'mids', {})
    delegation.configure('other')
    w_iseq = loader.load_dump(compile_source(RESCUING), cruby_classes=True)
    w_body, = [w for w in w_iseq.consts if isinstance(w, W_ISeq)]
    with pytest.raises(UnsupportedOperation) as info:
        delegation.runs_on_cruby(symbols.intern('guarded'), w_body)
    assert info.value.msg.startswith("'guarded' runs only on CRuby (")
    assert info.value.msg.endswith('); name it with --delegate')
