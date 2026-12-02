"""--delegate, with CRuby replaced by a Python stand-in.

test_boot_ctypes.py drives the C side of a delegated call on a real CRuby.
"""

import pytest

from rpyyarv import delegation
from rpyyarv import loader
from rpyyarv import symbols
from rpyyarv.error import UnsupportedOperation
from rpyyarv.iseq import W_ISeq
from rpyyarv.objects.string import W_String
from rpyyarv.objects.transparent import (W_Bignum, W_Fixnum, w_false, w_nil,
                                         w_true)
from rpyyarv.rlib import rbigint

MAIN = 0x7f00


def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)


def decode(v):
    if v & 1:
        return v >> 1
    return {delegation.QNIL: None, delegation.QTRUE: True,
            delegation.QFALSE: False, MAIN: 'main'}[v]


class FakeCRuby(object):
    """Runs a delegated call in Python and records what crossed."""

    def __init__(self):
        self.calls = []
        self.methods = {'fib': fib}
        self.names = {}
        self.result = None

    def intern_id(self, name):
        return self.names.setdefault(name, 2 * len(self.names) + 0x100)

    def name_of(self, ident):
        return [n for n, i in self.names.items() if i == ident][0]

    def call(self, recv, ident, argc, a0, a1, a2):
        name = self.name_of(ident)
        args = [decode(a) for a in (a0, a1, a2)[:argc]]
        self.calls.append((name, decode(recv), args))
        if self.result is not None:
            return self.result
        return (self.methods[name](*args) << 1) | 1


class EveryISeq(object):
    """As if CRuby had evaluated the test program too."""

    def __contains__(self, w_iseq):
        return True


@pytest.fixture
def cruby(monkeypatch):
    fake = FakeCRuby()
    monkeypatch.setattr(delegation.state, 'mids', {})
    monkeypatch.setattr(delegation.state, 'ids', {})
    monkeypatch.setattr(delegation.state, 'main', MAIN)
    monkeypatch.setattr(delegation.state, 'cruby_iseqs', EveryISeq())
    monkeypatch.setattr(delegation, 'call_cruby', fake.call)
    monkeypatch.setattr(delegation, 'intern_id', fake.intern_id)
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
    (W_Fixnum(-1), -1), (W_Fixnum(delegation.FIXNUM_MAX),
                         delegation.FIXNUM_MAX),
    (W_Fixnum(delegation.FIXNUM_MIN), delegation.FIXNUM_MIN)])
def test_values_cross_unchanged(cruby, w_value, expected):
    mid = symbols.intern('fib')
    v = delegation.to_value(mid, w_value)
    assert decode(v) == expected
    w_back = delegation.from_value(mid, v)
    if expected is None or expected is True or expected is False:
        assert w_back is w_value
    else:
        assert w_back.int_w() == expected


@pytest.mark.parametrize('w_value', [
    W_Fixnum(delegation.FIXNUM_MAX + 1), W_Fixnum(delegation.FIXNUM_MIN - 1),
    W_Bignum(rbigint.fromlong(2 ** 70)), W_String('x')])
def test_other_values_are_refused(cruby, w_value):
    with pytest.raises(UnsupportedOperation) as info:
        delegation.to_value(symbols.intern('fib'), w_value)
    assert info.value.msg.startswith("a delegated call to 'fib' cannot pass")


def expect_refusal(ruby_program, source, msg):
    with pytest.raises(UnsupportedOperation) as info:
        ruby_program(source)
    assert info.value.msg == msg


def test_a_string_argument_is_refused(cruby, ruby_program):
    delegation.configure('fib')
    expect_refusal(ruby_program, FIB + 'fib("a")',
                   "a delegated call to 'fib' cannot pass \"a\"; only "
                   "Fixnums, nil, true, false and main cross yet")
    assert cruby.calls == []


def test_a_block_is_refused(cruby, ruby_program):
    delegation.configure('fib')
    expect_refusal(ruby_program, FIB + 'fib(3) { 1 }',
                   "a delegated call to 'fib' cannot pass a block yet")


def test_more_than_three_arguments_are_refused(cruby, ruby_program):
    delegation.configure('four')
    expect_refusal(ruby_program, 'def four(a, b, c, d) = a\nfour(1, 2, 3, 4)',
                   "a delegated call to 'four' passes 4 arguments; at most 3 "
                   "can cross yet")


def test_a_result_that_cannot_cross_is_refused(cruby, ruby_program):
    delegation.configure('fib')
    cruby.result = 0x5550
    expect_refusal(ruby_program, FIB + 'fib(3)',
                   "the delegated call to 'fib' returned a value other than a "
                   "Fixnum, nil, true or false, which cannot cross yet")


def test_an_exception_on_cruby_stops_the_program(cruby, ruby_program):
    delegation.configure('fib')
    cruby.result = delegation.QUNDEF
    expect_refusal(ruby_program, FIB + 'fib(3)',
                   "the delegated call to 'fib' raised #<ZeroDivisionError: "
                   "divided by 0> on CRuby; exceptions do not cross yet")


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
    ('class C; end', 'a class definition'),
    ('LIMIT = 10', 'a constant definition'),
])
def test_files_cruby_evaluates_must_not_hold_state(compile_source, source,
                                                    what):
    w_iseq = loader.load_dump(compile_source(source))
    with pytest.raises(UnsupportedOperation) as info:
        delegation.check_stateless(w_iseq, 'lib.rb')
    assert info.value.msg == ('lib.rb uses %s, which --delegate cannot '
                              'share with CRuby' % what)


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
