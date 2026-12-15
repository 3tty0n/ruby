"""ctypes check of the same boot_shim.c that boot.py drives through rffi.

Runs only when `make link` has built the shim. rpyyarv_boot() starts an
embedded CRuby that cannot be torn down and restarted, so this module boots
exactly once, for one test.
"""

import ctypes
import os

import pytest

from rpyyarv import to_a_layout

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)

VALUE = ctypes.c_size_t
INTP = ctypes.POINTER(ctypes.c_int)

SIGNATURES = {
    "rpyyarv_boot": ([ctypes.c_int, ctypes.POINTER(ctypes.c_char_p), INTP],
                     ctypes.c_void_p),
    "rpyyarv_cleanup": ([ctypes.c_int], ctypes.c_int),
    "rpyyarv_iseqw_new": ([ctypes.c_void_p], VALUE),
    "rpyyarv_call0": ([VALUE, ctypes.c_char_p, INTP], VALUE),
    "rpyyarv_require": ([ctypes.c_char_p], ctypes.c_int),
    "rpyyarv_cstr": ([VALUE], ctypes.c_char_p),
    "rpyyarv_inspect_cstr": ([VALUE], ctypes.c_char_p),
    "rpyyarv_ary_len": ([VALUE], ctypes.c_long),
    "rpyyarv_ary_entry": ([VALUE, ctypes.c_long], VALUE),
    "rpyyarv_is_array": ([VALUE], ctypes.c_int),
    "rpyyarv_is_symbol": ([VALUE], ctypes.c_int),
    "rpyyarv_is_fixnum": ([VALUE], ctypes.c_int),
    "rpyyarv_is_float": ([VALUE], ctypes.c_int),
    "rpyyarv_is_string": ([VALUE], ctypes.c_int),
    "rpyyarv_is_hash": ([VALUE], ctypes.c_int),
    "rpyyarv_is_nil": ([VALUE], ctypes.c_int),
    "rpyyarv_is_true": ([VALUE], ctypes.c_int),
    "rpyyarv_is_false": ([VALUE], ctypes.c_int),
    "rpyyarv_num2long": ([VALUE], ctypes.c_long),
    "rpyyarv_num2dbl": ([VALUE], ctypes.c_double),
    "rpyyarv_hash_aref": ([VALUE, ctypes.c_char_p], VALUE),
    "rpyyarv_sym_cstr": ([VALUE], ctypes.c_char_p),
    "rpyyarv_compile_file": ([ctypes.c_char_p, INTP], VALUE),
    "rpyyarv_delegation_init": ([VALUE, VALUE, VALUE, VALUE], VALUE),
    "rpyyarv_intern": ([ctypes.c_char_p], VALUE),
    "rpyyarv_call": ([VALUE, VALUE, ctypes.c_int, VALUE, VALUE, VALUE],
                     VALUE),
    "rpyyarv_delegation_error": ([], ctypes.c_char_p),
    "rpyyarv_const_get": ([VALUE, VALUE], VALUE),
    "rpyyarv_delegation_exception": ([], VALUE),
    "rpyyarv_error_token": ([], ctypes.c_long),
    "rpyyarv_call_with_block": ([VALUE, VALUE, ctypes.c_int, VALUE, VALUE,
                                 VALUE, VALUE], VALUE),
    "rpyyarv_argv": ([], ctypes.POINTER(VALUE)),
    "rpyyarv_callv": ([VALUE, VALUE, ctypes.c_int, ctypes.POINTER(VALUE),
                       VALUE], VALUE),
    "rpyyarv_direct_compile": ([VALUE, VALUE, ctypes.c_int, VALUE, VALUE,
                                VALUE], VALUE),
    "rpyyarv_direct_run": ([VALUE, VALUE, VALUE, ctypes.c_int, VALUE, VALUE,
                            VALUE], VALUE),
    "rpyyarv_direct_stale": ([], ctypes.c_int),
    "rpyyarv_direct_compilev": ([VALUE, VALUE, ctypes.c_int,
                                 ctypes.POINTER(VALUE)], VALUE),
    "rpyyarv_direct_runv": ([VALUE, VALUE, VALUE, ctypes.c_int,
                             ctypes.POINTER(VALUE)], VALUE),
    "rpyyarv_float_arg": ([ctypes.c_int, ctypes.c_double], VALUE),
    "rpyyarv_integer_arg": ([ctypes.c_int, ctypes.c_char_p], VALUE),
    "rpyyarv_string_arg": ([ctypes.c_int, ctypes.c_char_p, ctypes.c_long,
                            ctypes.c_int, ctypes.c_int], VALUE),
    "rpyyarv_id2sym": ([VALUE], VALUE),
    "rpyyarv_value_kind": ([VALUE], ctypes.c_int),
    "rpyyarv_float_value": ([VALUE], ctypes.c_double),
    "rpyyarv_integer_cstr": ([VALUE], ctypes.c_char_p),
    "rpyyarv_string_len": ([VALUE], ctypes.c_long),
    "rpyyarv_string_ptr": ([VALUE], ctypes.c_void_p),
    "rpyyarv_encoding_name": ([VALUE], ctypes.c_char_p),
    "rpyyarv_hold": ([VALUE], ctypes.c_long),
    "rpyyarv_held": ([ctypes.c_long], VALUE),
    "rpyyarv_release": ([ctypes.c_long], None),
    "rpyyarv_proxy_arg": ([ctypes.c_int, ctypes.c_long, VALUE], VALUE),
    "rpyyarv_proxy_class_new": ([], VALUE),
    "rpyyarv_proxy_handle": ([VALUE], ctypes.c_long),
    "rpyyarv_dropped_pop": ([], ctypes.c_long),
    "rpyyarv_set_callback": ([ctypes.c_void_p], None),
    "rpyyarv_set_callback_error": ([ctypes.c_char_p], None),
}


def load_shim():
    for ext in ("dylib", "so"):
        path = os.path.join(PROJ, "librpyyarv_boot." + ext)
        if os.path.exists(path):
            lib = ctypes.CDLL(path)
            for name, (argtypes, restype) in SIGNATURES.items():
                try:
                    fn = getattr(lib, name)
                except AttributeError:
                    pytest.skip("%s has no %s; rerun `make link`"
                                % (os.path.basename(path), name))
                fn.argtypes = argtypes
                fn.restype = restype
            return lib
    pytest.skip("librpyyarv_boot not built; run `make link` first")


def sym(lib, v):
    return lib.rpyyarv_sym_cstr(v).decode()


def kind_of(lib, v):
    if lib.rpyyarv_is_fixnum(v):
        return to_a_layout.K_INTEGER
    if lib.rpyyarv_is_string(v):
        return to_a_layout.K_STRING
    if lib.rpyyarv_is_symbol(v):
        return to_a_layout.K_SYMBOL
    if lib.rpyyarv_is_array(v):
        return to_a_layout.K_ARRAY
    if lib.rpyyarv_is_hash(v):
        return to_a_layout.K_HASH
    return "?"


def check_layout(lib, ary, what):
    """The table bootiseq.py trusts, against a real iseq."""
    n = lib.rpyyarv_ary_len(ary)
    assert n == to_a_layout.LENGTH, \
        "%s: to_a has %d elements, expected %d" % (what, n, to_a_layout.LENGTH)
    for index, kind in to_a_layout.EXPECTED:
        found = kind_of(lib, lib.rpyyarv_ary_entry(ary, index))
        assert found == kind, \
            "%s: to_a[%d] holds %s, expected %s" % (what, index, found, kind)
    magic = lib.rpyyarv_cstr(
        lib.rpyyarv_ary_entry(ary, to_a_layout.I_MAGIC)).decode()
    assert magic == to_a_layout.MAGIC, "%s: to_a[0] is %r" % (what, magic)


def insns_of(lib, ary):
    found = {}
    body = lib.rpyyarv_ary_entry(ary, to_a_layout.I_BODY)
    for i in range(lib.rpyyarv_ary_len(body)):
        e = lib.rpyyarv_ary_entry(body, i)
        if lib.rpyyarv_is_array(e):
            found[sym(lib, lib.rpyyarv_ary_entry(e, 0))] = e
    return found


def params_of(lib, call0, ary):
    """(lead_num, extra keys) exactly as bootiseq._extra_params computes it."""
    params = lib.rpyyarv_ary_entry(ary, to_a_layout.I_PARAMS)
    lead = lib.rpyyarv_hash_aref(params, b"lead_num")
    keys = call0(params, "keys")
    names = []
    for i in range(lib.rpyyarv_ary_len(keys)):
        name = sym(lib, lib.rpyyarv_ary_entry(keys, i))
        if name != "lead_num":
            names.append(name)
    return (0 if lib.rpyyarv_is_nil(lead) else lib.rpyyarv_num2long(lead),
            ",".join(names))


def dumped_params(path):
    rows = []
    with open(path) as f:
        for line in f:
            fields = line.rstrip("\n").split("\t")
            if fields[0] == "params":
                rows.append((int(fields[1]), fields[2] if len(fields) > 2
                             else ""))
    return rows


def check_frontend_helpers(lib, call0, ary, script):
    """The shim calls bootiseq.py makes, exercised without RPython."""
    check_layout(lib, ary, "<main>")
    misc = lib.rpyyarv_ary_entry(ary, to_a_layout.I_MISC)
    stack_max = lib.rpyyarv_hash_aref(misc, b"stack_max")
    assert lib.rpyyarv_num2long(stack_max) > 0, "misc[:stack_max]"
    # fib.rb has no Float literal, so make one
    flo = call0(stack_max, "to_f")
    assert lib.rpyyarv_is_float(flo) and not lib.rpyyarv_is_float(stack_max)
    assert lib.rpyyarv_num2dbl(flo) == float(lib.rpyyarv_num2long(stack_max))
    assert lib.rpyyarv_is_nil(lib.rpyyarv_hash_aref(misc, b"nope"))
    # ruby_options yields ISEQ_TYPE_MAIN where compile_file yields :top
    assert sym(lib, lib.rpyyarv_ary_entry(ary, to_a_layout.I_TYPE)) \
        in ("top", "main")

    seen = insns_of(lib, ary)
    assert "definemethod" in seen, "definemethod in <main>"
    assert sym(lib, lib.rpyyarv_ary_entry(seen["definemethod"], 1)) == "fib"

    nested = lib.rpyyarv_ary_entry(seen["definemethod"], 2)
    check_layout(lib, nested, "fib")

    cd = lib.rpyyarv_ary_entry(seen["opt_send_without_block"], 1)
    assert lib.rpyyarv_is_hash(cd), "call data is a Hash"
    assert sym(lib, lib.rpyyarv_hash_aref(cd, b"mid")) in ("fib", "puts")
    assert lib.rpyyarv_num2long(lib.rpyyarv_hash_aref(cd, b"orig_argc")) == 1
    assert lib.rpyyarv_is_nil(lib.rpyyarv_hash_aref(cd, b"kw_arg"))

    lit = lib.rpyyarv_ary_entry(seen["putobject"], 1)
    assert lib.rpyyarv_is_string(lit) or lib.rpyyarv_is_fixnum(lit) \
        or lib.rpyyarv_is_array(lit)

    try:
        check_layout(lib, lib.rpyyarv_ary_entry(ary, to_a_layout.I_BODY),
                     "body")
    except AssertionError:
        pass
    else:
        raise AssertionError("check_layout accepted a non-iseq array")

    # Both front ends must judge simple-params the same way.
    dump = os.path.splitext(script)[0] + ".iseq"
    if os.path.exists(dump):
        booted = [params_of(lib, call0, ary), params_of(lib, call0, nested)]
        assert booted == dumped_params(dump), \
            "params disagree: booted %r, dumped %r" % (booted,
                                                       dumped_params(dump))


@pytest.fixture(scope='module')
def booted():
    """(lib, call0, iseq_to_a, script) for the <main> ISeq of fib.rb."""
    script = os.path.join(HERE, 'fib.rb')
    lib = load_shim()
    args = [b"rpyyarv", script.encode()]
    argv_arr = (ctypes.c_char_p * (len(args) + 1))(*(args + [None]))
    status = ctypes.c_int(0)

    node = lib.rpyyarv_boot(len(args), argv_arr, ctypes.byref(status))
    assert node, "no executable node (status=%d)" % status.value

    iseqw = lib.rpyyarv_iseqw_new(node)
    state = ctypes.c_int(0)

    def call0(recv, mid):
        v = lib.rpyyarv_call0(recv, mid.encode(), ctypes.byref(state))
        assert not state.value, "Ruby exception in %s" % mid
        return v

    yield lib, call0, call0(iseqw, "to_a"), script
    lib.rpyyarv_cleanup(0)


def test_boot_intercepts_the_main_iseq(booted):
    lib, _, ary, _ = booted
    assert lib.rpyyarv_is_array(ary)
    # ruby_options yields ISEQ_TYPE_MAIN where compile_file yields :top
    assert sym(lib, lib.rpyyarv_ary_entry(ary, to_a_layout.I_TYPE)) \
        in ("top", "main")


def test_front_end_helpers(booted):
    """The shim calls bootiseq.py makes, exercised without RPython."""
    lib, call0, ary, script = booted
    check_frontend_helpers(lib, call0, ary, script)


def test_compile_file_gives_a_top_iseq_at_the_real_path(booted, tmpdir):
    lib, call0, _, script = booted
    state = ctypes.c_int(0)
    iseqw = lib.rpyyarv_compile_file(script.encode(), ctypes.byref(state))
    assert not state.value
    ary = call0(iseqw, "to_a")
    assert sym(lib, lib.rpyyarv_ary_entry(ary, to_a_layout.I_TYPE)) == "top"
    path = lib.rpyyarv_cstr(call0(iseqw, "absolute_path")).decode()
    assert path == os.path.realpath(script)

    missing = str(tmpdir.join("missing.rb"))
    lib.rpyyarv_compile_file(missing.encode(), ctypes.byref(state))
    assert state.value
    bad = tmpdir.join("bad.rb")
    bad.write("def\n")
    lib.rpyyarv_compile_file(str(bad).encode(), ctypes.byref(state))
    assert state.value


def test_a_delegated_call_runs_on_cruby(booted, tmpdir):
    """The C half of --delegate; delegation.py turns VALUEs into words."""
    from rpyyarv import delegation
    lib, call0, _, _ = booted
    words = (delegation.QFALSE, delegation.QNIL, delegation.QTRUE,
             delegation.QUNDEF)
    assert lib.rpyyarv_delegation_init(0, 0, 0, 0) == 0
    main = lib.rpyyarv_delegation_init(*words)
    assert lib.rpyyarv_inspect_cstr(main) == b"main"

    defs = tmpdir.join("defs.rb")
    defs.write("def add3(a, b, c) = a + b + c\n"
               "def boom(x) = 1 / x\n"
               "def stdout_sync = $stdout.sync\n")
    state = ctypes.c_int(0)
    call0(lib.rpyyarv_compile_file(str(defs).encode(), ctypes.byref(state)),
          "eval")

    def fix(n):
        return ((n << 1) | 1) & (2 ** 64 - 1)

    def call(name, *args):
        padded = list(args) + [delegation.QNIL] * (3 - len(args))
        return lib.rpyyarv_call(main, lib.rpyyarv_intern(name.encode()),
                                len(args), *padded)

    assert call("add3", fix(1), fix(2), fix(39)) == fix(42)
    assert call("stdout_sync") == delegation.QTRUE
    assert call("boom", fix(0)) == delegation.QUNDEF
    assert b"ZeroDivisionError" in lib.rpyyarv_delegation_error()
    assert call("add3", fix(-1), fix(0), fix(0)) == fix(-1)


def test_a_registered_yjit_entry_runs_directly(booted, tmpdir):
    """--delegate-direct on a real CRuby: needs the patched vm.c."""
    from rpyyarv import delegation
    lib, call0, _, _ = booted
    main = lib.rpyyarv_delegation_init(
        delegation.QFALSE, delegation.QNIL, delegation.QTRUE,
        delegation.QUNDEF)
    state = ctypes.c_int(0)

    def evaluate(name, source):
        path = tmpdir.join(name)
        path.write(source)
        call0(lib.rpyyarv_compile_file(str(path).encode(),
                                       ctypes.byref(state)), "eval")

    evaluate("direct.rb", "RubyVM::YJIT.enable\n"
                          "def mul3(a, b, c) = a * b * c\n"
                          "def fwd(...) = mul3(...)\n")
    mid = lib.rpyyarv_intern(b"mul3")
    nil = delegation.QNIL

    def fix(n):
        return ((n << 1) | 1) & (2 ** 64 - 1)

    entry = lib.rpyyarv_direct_compile(main, mid, 3, fix(2), fix(3), fix(7))
    assert entry > 1
    assert lib.rpyyarv_direct_compile(main, mid, 3, fix(1), fix(1),
                                      fix(1)) == entry
    assert lib.rpyyarv_direct_run(entry, main, mid, 3, fix(2), fix(3),
                                  fix(7)) == fix(42)
    assert not lib.rpyyarv_direct_stale()

    assert lib.rpyyarv_direct_compile(main, mid, 2, fix(1), fix(1), nil) == 1
    assert b"ArgumentError" in lib.rpyyarv_delegation_error()
    assert lib.rpyyarv_direct_compile(main, lib.rpyyarv_intern(b"fwd"), 3,
                                      fix(2), fix(3), fix(7)) == 2

    evaluate("redefine.rb", "def mul3(a, b, c) = a + b + c\n")
    assert lib.rpyyarv_direct_run(entry, main, mid, 3, fix(2), fix(3),
                                  fix(7)) == delegation.QUNDEF
    assert lib.rpyyarv_direct_stale()
    fresh = lib.rpyyarv_direct_compile(main, mid, 3, fix(2), fix(3), fix(7))
    assert fresh > 1 and fresh != entry
    assert lib.rpyyarv_direct_run(fresh, main, mid, 3, fix(2), fix(3),
                                  fix(7)) == fix(12)


def test_immutable_values_cross_by_value_under_gc_stress(booted, tmpdir):
    """Each argument made on CRuby's heap must survive the GC that making
    the next one may run, and the result the GC that reading it may run."""
    from rpyyarv import delegation
    lib, call0, _, _ = booted
    main = lib.rpyyarv_delegation_init(
        delegation.QFALSE, delegation.QNIL, delegation.QTRUE,
        delegation.QUNDEF)
    defs = tmpdir.join("values.rb")
    defs.write("def stress(on) = GC.stress = on\n"
               "def describe(f, i, s) = "
               "\"#{f} #{i} #{s} #{s.encoding} #{s.frozen?}\".freeze\n"
               "def echo(x) = x\n"
               "def fresh = +'a'\n")
    state = ctypes.c_int(0)
    call0(lib.rpyyarv_compile_file(str(defs).encode(), ctypes.byref(state)),
          "eval")
    nil = delegation.QNIL

    def call(name, *args):
        padded = list(args) + [nil] * (3 - len(args))
        v = lib.rpyyarv_call(main, lib.rpyyarv_intern(name.encode()),
                             len(args), *padded)
        assert v != delegation.QUNDEF, lib.rpyyarv_delegation_error()
        return v

    def text(v):
        return ctypes.string_at(lib.rpyyarv_string_ptr(v),
                                lib.rpyyarv_string_len(v))

    call("stress", delegation.QTRUE)
    try:
        f = lib.rpyyarv_float_arg(0, 1e300)
        i = lib.rpyyarv_integer_arg(1, str(2 ** 70).encode())
        s = lib.rpyyarv_string_arg(2, b"h\xc3\xa9", 3, 0, 1)
        v = call("describe", f, i, s)
        assert lib.rpyyarv_value_kind(v) == delegation.KIND_STRING_UTF8
        assert text(v) == ("1.0e+300 %d h\xc3\xa9 UTF-8 true"
                           % 2 ** 70).encode("latin-1")

        v = call("echo", lib.rpyyarv_float_arg(0, 0.1))
        assert lib.rpyyarv_value_kind(v) == delegation.KIND_FLOAT
        assert lib.rpyyarv_float_value(v) == 0.1
        v = call("echo", lib.rpyyarv_float_arg(0, 1e300))
        assert lib.rpyyarv_float_value(v) == 1e300
        v = call("echo", lib.rpyyarv_integer_arg(0, str(-2 ** 80).encode()))
        assert lib.rpyyarv_value_kind(v) == delegation.KIND_BIGNUM
        assert lib.rpyyarv_integer_cstr(v) == str(-2 ** 80).encode()
        assert lib.rpyyarv_integer_arg(0, b"42") == 85
        v = call("echo", lib.rpyyarv_string_arg(0, b"\xff", 1, 1, 1))
        assert lib.rpyyarv_value_kind(v) == delegation.KIND_STRING_BINARY
        assert text(v) == b"\xff"
        v = call("echo", lib.rpyyarv_id2sym(lib.rpyyarv_intern(b"abc")))
        assert lib.rpyyarv_value_kind(v) == delegation.KIND_SYMBOL
        assert sym(lib, v) == "abc"
        v = call("fresh")
        assert lib.rpyyarv_value_kind(v) == (delegation.KIND_STRING_UTF8 |
                                             delegation.KIND_UNFROZEN)
        assert lib.rpyyarv_value_kind(main) == 0
    finally:
        call("stress", delegation.QFALSE)


CALLBACK = ctypes.CFUNCTYPE(VALUE, ctypes.c_long, VALUE, ctypes.c_int,
                            ctypes.POINTER(VALUE), VALUE, INTP)
# RPYYARV_ARGV_SLOT and RPYYARV_MAX_ARGC (boot_shim.h)
ARGV_SLOT = 5
MAX_ARGC = 128


def test_require_leaves_a_file_cruby_loaded_alone(booted, tmpdir):
    lib, call0, _, _ = booted
    tmpdir.join("a.rb").write("require_relative 'b'\n")
    tmpdir.join("b.rb").write("$rpyyarv_b = ($rpyyarv_b || 0) + 1\n"
                              "def b_count = $rpyyarv_b\n")
    assert lib.rpyyarv_require(str(tmpdir.join("a.rb")).encode()) == 0
    assert lib.rpyyarv_require(str(tmpdir.join("b.rb")).encode()) == 0
    assert lib.rpyyarv_require(b"/nonexistent/rpyyarv.rb") != 0
    main = call0(lib.rpyyarv_compile_file(
        str(tmpdir.join("a.rb")).encode(), ctypes.byref(ctypes.c_int(0))),
        "eval")
    v = lib.rpyyarv_call(main, lib.rpyyarv_intern(b"b_count"), 0, 4, 4, 4)
    assert v == 3


def test_proxies_call_back_and_are_dropped_by_cruby_gc(booted, tmpdir):
    """An RPyYARV::Proxy sends calls to the callback; a CRuby object held
    by index survives GC until released."""
    from rpyyarv import delegation
    lib, call0, _, _ = booted
    main = lib.rpyyarv_delegation_init(
        delegation.QFALSE, delegation.QNIL, delegation.QTRUE,
        delegation.QUNDEF)
    nil = delegation.QNIL
    seen = []
    raised = []

    def fix(n):
        return ((n << 1) | 1) & (2 ** 64 - 1)

    def callback(handle, mid, argc, argv, block, status):
        name = sym(lib, lib.rpyyarv_id2sym(mid))
        args = [argv[i] for i in range(argc)]
        seen.append((handle, name, argc, args))
        if name == "call":
            return fix(sum(a >> 1 for a in args) * 100)
        if name == "with_block":
            v = lib.rpyyarv_call(block, lib.rpyyarv_intern(b"call"), 1,
                                 fix(4), nil, nil)
            return v
        if name == "each_jump":
            v = lib.rpyyarv_call(block, lib.rpyyarv_intern(b"call"), 1,
                                 fix(4), nil, nil)
            if v == delegation.QUNDEF:
                status[0] = delegation.CALLBACK_JUMP
            return v
        if argc < 0:
            return delegation.QTRUE if name == "size" else delegation.QFALSE
        if name == "size":
            return fix(handle * 10)
        if name == "boom":
            lib.rpyyarv_set_callback_error(b"RPyYARV says no")
            status[0] = delegation.CALLBACK_ERROR
            return fix(17)
        if name == "reraise":
            status[0] = delegation.CALLBACK_RAISE
            return raised[0]
        status[0] = delegation.CALLBACK_NO_METHOD
        return nil

    c_callback = CALLBACK(callback)
    lib.rpyyarv_set_callback(ctypes.cast(c_callback, ctypes.c_void_p))
    defs = tmpdir.join("proxies.rb")
    defs.write("def size_of(o) = o.size\n"
               "def plus(o, n) = o.size + n\n"
               "def asks(o) = [Kernel.instance_method(:respond_to?)"
               ".bind_call(o, :size), Kernel.instance_method(:respond_to?)"
               ".bind_call(o, :nope)]\n"
               "def missing(o) = (o.nope; :no) rescue $!.class.name.to_sym\n"
               "def boom(o) = (o.boom; :no) rescue $!.message.to_sym\n"
               "def same(o) = o\n"
               "def make = [1, 2]\n"
               "def gc = GC.start\n"
               "def twice = yield(1) + yield(2)\n"
               "def give(o) = o.with_block { |x| x * 3 }\n"
               "class Box\n  def initialize = @v = 6\n  def v = @v\nend\n"
               "LIMIT = 5\n"
               "def leak(o) = o.boom\n"
               "def mkerr = KeyError.new('k')\n"
               "def catch_it(o) = (o.reraise; :no) rescue $!\n"
               "def first(o) = o.each_jump { |x| return x * 2 }\n"
               "def brk(o) = o.each_jump { |x| break x + 1 }\n"
               "def learned(o) = Kernel.instance_method(:class).bind_call(o)"
               ".instance_methods(false)\n"
               "def resp(o, m) = Kernel.instance_method(:respond_to?)"
               ".bind_call(o, m)\n")
    state = ctypes.c_int(0)
    call0(lib.rpyyarv_compile_file(str(defs).encode(), ctypes.byref(state)),
          "eval")

    def call(name, *args):
        padded = list(args) + [nil] * (3 - len(args))
        v = lib.rpyyarv_call(main, lib.rpyyarv_intern(name.encode()),
                             len(args), *padded)
        assert v != delegation.QUNDEF, lib.rpyyarv_delegation_error()
        return v

    while lib.rpyyarv_dropped_pop() >= 0:
        pass
    assert call("size_of", lib.rpyyarv_proxy_arg(0, 4, 0)) == fix(40)
    assert seen[-1] == (4, "size", 0, [])
    assert call("plus", lib.rpyyarv_proxy_arg(0, 2, 0), fix(1)) == fix(21)
    asks = call("asks", lib.rpyyarv_proxy_arg(0, 3, 0))
    assert [lib.rpyyarv_ary_entry(asks, i) for i in (0, 1)] == [
        delegation.QTRUE, delegation.QFALSE]
    assert sym(lib, call("missing", lib.rpyyarv_proxy_arg(0, 3, 0))) == \
        "NoMethodError"
    assert sym(lib, call("boom", lib.rpyyarv_proxy_arg(0, 3, 0))) == \
        "RPyYARV says no"
    p = lib.rpyyarv_proxy_arg(0, 7, 0)
    back = call("same", p)
    assert back == p and lib.rpyyarv_proxy_handle(back) == 7
    assert lib.rpyyarv_value_kind(back) == delegation.KIND_PROXY
    assert lib.rpyyarv_proxy_handle(main) == -1

    twice = lib.rpyyarv_intern(b"twice")
    v = lib.rpyyarv_call_with_block(main, twice, 0, nil, nil, nil,
                                    lib.rpyyarv_proxy_arg(4, 6, 0))
    assert v == fix(300), lib.rpyyarv_delegation_error()
    assert seen[-1][:3] == (6, "call", 1)
    assert call("give", lib.rpyyarv_proxy_arg(0, 2, 0)) == fix(12)
    assert call("first", lib.rpyyarv_proxy_arg(0, 2, 0)) == fix(8)
    assert call("brk", lib.rpyyarv_proxy_arg(0, 2, 0)) == fix(5)

    box = lib.rpyyarv_const_get(nil, lib.rpyyarv_intern(b"Box"))
    obj = lib.rpyyarv_call(box, lib.rpyyarv_intern(b"new"), 0, nil, nil, nil)
    assert lib.rpyyarv_call(obj, lib.rpyyarv_intern(b"v"), 0, nil, nil,
                            nil) == fix(6)
    assert lib.rpyyarv_const_get(nil, lib.rpyyarv_intern(b"LIMIT")) == fix(5)
    assert lib.rpyyarv_const_get(nil, lib.rpyyarv_intern(b"Nope")) == \
        delegation.QUNDEF
    assert b"NameError" in lib.rpyyarv_delegation_error()

    leak = lib.rpyyarv_call(main, lib.rpyyarv_intern(b"leak"), 1,
                            lib.rpyyarv_proxy_arg(0, 1, 0), nil, nil)
    assert leak == delegation.QUNDEF
    assert lib.rpyyarv_error_token() == 17
    assert b"RPyYARV::Error" in lib.rpyyarv_delegation_error()
    raised.append(lib.rpyyarv_held(lib.rpyyarv_hold(call("mkerr"))))
    assert call("catch_it", lib.rpyyarv_proxy_arg(0, 1, 0)) == raised[0]
    assert lib.rpyyarv_call(main, lib.rpyyarv_intern(b"size_of"), 1, nil,
                            nil, nil) == delegation.QUNDEF
    assert lib.rpyyarv_error_token() == -1
    assert b"NoMethodError" in lib.rpyyarv_inspect_cstr(
        lib.rpyyarv_delegation_exception())

    klass = lib.rpyyarv_hold(lib.rpyyarv_proxy_class_new())
    q = lib.rpyyarv_proxy_arg(0, 5, lib.rpyyarv_held(klass))
    calls = len(seen)
    assert call("size_of", q) == fix(50)
    assert call("size_of", q) == fix(50)
    assert sym(lib, call("missing", q)) == "NoMethodError"
    learned = call("learned", q)
    assert lib.rpyyarv_ary_len(learned) == 1
    assert sym(lib, lib.rpyyarv_ary_entry(learned, 0)) == "size"
    assert call("resp", q, lib.rpyyarv_id2sym(lib.rpyyarv_intern(b"size"))) \
        == delegation.QTRUE
    assert [s[1] for s in seen[calls:]] == ["size", "size", "nope"]

    i = lib.rpyyarv_hold(call("make"))
    lib.rpyyarv_proxy_arg(0, 8, 0)
    for slot in range(4):
        lib.rpyyarv_float_arg(slot, 1e300)
    call("gc")
    call("gc")
    dropped = []
    h = lib.rpyyarv_dropped_pop()
    while h >= 0:
        dropped.append(h)
        h = lib.rpyyarv_dropped_pop()
    assert 8 in dropped
    assert call("size_of", lib.rpyyarv_held(i)) == fix(2)
    a = lib.rpyyarv_held(i)
    lib.rpyyarv_release(i)
    assert lib.rpyyarv_held(i) == a
    assert lib.rpyyarv_hold(fix(5)) == i

def test_many_arguments_cross_through_the_argv_slots(booted, tmpdir):
    """A C method keeps its own argv while a callback reuses the slots."""
    from rpyyarv import delegation
    lib, call0, _, _ = booted
    main = lib.rpyyarv_delegation_init(
        delegation.QFALSE, delegation.QNIL, delegation.QTRUE,
        delegation.QUNDEF)
    nil = delegation.QNIL
    argv = lib.rpyyarv_argv()

    def fix(n):
        return ((n << 1) | 1) & (2 ** 64 - 1)

    def callv(name, n, block=nil):
        v = lib.rpyyarv_callv(main, lib.rpyyarv_intern(name.encode()), n,
                              argv, block)
        assert v != delegation.QUNDEF, lib.rpyyarv_delegation_error()
        return v

    def text(v):
        return ctypes.string_at(lib.rpyyarv_string_ptr(v),
                                lib.rpyyarv_string_len(v))

    def to_s(handle, mid, argc, args, block, status):
        for i in range(8):
            argv[i] = fix(-1)
        return lib.rpyyarv_string_arg(0, b"p%d" % handle, 2, 0, 1)

    c_callback = CALLBACK(to_s)
    lib.rpyyarv_set_callback(ctypes.cast(c_callback, ctypes.c_void_p))
    defs = tmpdir.join("many.rb")
    defs.write("def stress(on) = GC.stress = on\n"
               "def six(a, b, c, d, e, f) = "
               "[a, b, c, d, e, f].map(&:inspect).join(' ').freeze\n"
               "def total(*xs) = xs.sum\n")
    state = ctypes.c_int(0)
    call0(lib.rpyyarv_compile_file(str(defs).encode(), ctypes.byref(state)),
          "eval")

    lib.rpyyarv_call(main, lib.rpyyarv_intern(b"stress"), 1,
                     delegation.QTRUE, nil, nil)
    try:
        argv[0] = fix(1)
        lib.rpyyarv_float_arg(ARGV_SLOT + 1, 1e300)
        lib.rpyyarv_integer_arg(ARGV_SLOT + 2, str(2 ** 70).encode())
        lib.rpyyarv_string_arg(ARGV_SLOT + 3, b"h\xc3\xa9", 3, 0, 1)
        argv[4] = nil
        lib.rpyyarv_float_arg(ARGV_SLOT + 5, 2.5)
        assert text(callv("six", 6)) == (
            b'1 1.0e+300 ' + str(2 ** 70).encode() + b' "h\xc3\xa9" nil 2.5')
    finally:
        lib.rpyyarv_call(main, lib.rpyyarv_intern(b"stress"), 1,
                         delegation.QFALSE, nil, nil)

    for i in range(MAX_ARGC):
        argv[i] = fix(i)
    total = sum(range(MAX_ARGC))
    assert callv("total", MAX_ARGC) == fix(total)

    klass = lib.rpyyarv_hold(lib.rpyyarv_proxy_class_new())
    argv[0] = lib.rpyyarv_string_arg(ARGV_SLOT, b"%s %s %s %s", 11, 0, 1)
    for i in range(1, 5):
        lib.rpyyarv_proxy_arg(ARGV_SLOT + i, i, lib.rpyyarv_held(klass))
    assert text(callv("format", 5)) == b"p1 p2 p3 p4"


def test_a_yjit_entry_runs_with_argv_that_a_callback_overwrites(booted,
                                                                tmpdir):
    from rpyyarv import delegation
    lib, call0, _, _ = booted
    main = lib.rpyyarv_delegation_init(
        delegation.QFALSE, delegation.QNIL, delegation.QTRUE,
        delegation.QUNDEF)
    argv = lib.rpyyarv_argv()

    def fix(n):
        return ((n << 1) | 1) & (2 ** 64 - 1)

    def to_s(handle, mid, argc, args, block, status):
        for i in range(8):
            argv[i] = fix(-1)
        return lib.rpyyarv_string_arg(0, b"p%d" % handle, 2, 0, 1)

    c_callback = CALLBACK(to_s)
    lib.rpyyarv_set_callback(ctypes.cast(c_callback, ctypes.c_void_p))
    defs = tmpdir.join("directv.rb")
    defs.write("RubyVM::YJIT.enable\n"
               "def show(p, a, b, c) = format('%s %d', p, a + b + c).freeze\n")
    state = ctypes.c_int(0)
    call0(lib.rpyyarv_compile_file(str(defs).encode(), ctypes.byref(state)),
          "eval")
    mid = lib.rpyyarv_intern(b"show")

    klass = lib.rpyyarv_hold(lib.rpyyarv_proxy_class_new())
    lib.rpyyarv_proxy_arg(ARGV_SLOT, 7, lib.rpyyarv_held(klass))
    for i in range(1, 4):
        argv[i] = fix(i)
    entry = lib.rpyyarv_direct_compilev(main, mid, 4, argv)
    assert entry > 1
    v = lib.rpyyarv_direct_runv(entry, main, mid, 4, argv)
    assert v != delegation.QUNDEF, lib.rpyyarv_delegation_error()
    assert ctypes.string_at(lib.rpyyarv_string_ptr(v),
                            lib.rpyyarv_string_len(v)) == b"p7 6"
    assert lib.rpyyarv_direct_compilev(main, mid, 3, argv) == 1
