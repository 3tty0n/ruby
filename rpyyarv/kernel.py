"""Builtin methods, installed on Object."""

import os

from rpyyarv import optable
from rpyyarv import symbols
from rpyyarv.error import UnsupportedOperation
from rpyyarv.methods import W_CFunc, W_FrameFunc
from rpyyarv.objects import string as stringlib
from rpyyarv.objects.file import dirname_of, path_string
from rpyyarv.objects.float import W_Float
from rpyyarv.objects.klass import BOP_EQ
from rpyyarv.objects.string import W_String
from rpyyarv.objects.instance import W_Object
from rpyyarv.objects.symbol import W_Symbol, newsymbol
from rpyyarv.objects.transparent import (W_Fixnum, W_Integer, newbool, newint,
                                         w_false, w_nil, w_true)
from rpyyarv.rlib import (JitDriver, assert_str0, now_ns, rabspath, rjoin,
                          str_to_fixnum)


def write(s):
    os.write(1, s)


TO_ARY = symbols.intern('to_ary')
_putting_w = []


def _puts(w_arg):
    from rpyyarv import interp
    from rpyyarv.objects.array import W_Array
    if isinstance(w_arg, W_Array):
        if w_arg in _putting_w:
            write('[...]\n')
            return
        _putting_w.append(w_arg)
        try:
            for w_item in w_arg.items():
                _puts(w_item)
        finally:
            _putting_w.pop()
        return
    if w_arg.lookup_class().find_method(TO_ARY) is not None:
        raise UnsupportedOperation('puts of %s, which has to_ary, is not '
                                   'supported yet' % w_arg.repr())
    s = interp.to_s_string(w_arg).str_w()
    if not s.endswith('\n'):   # CRuby adds a newline only if missing
        s += '\n'
    write(s)


class W_Puts(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        if len(args_w) == 0:
            write('\n')
        for w_arg in args_w:
            _puts(w_arg)
        return w_nil


class W_Print(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        from rpyyarv import interp
        if len(args_w) == 0:
            raise UnsupportedOperation(
                'print without arguments (it prints $_) is not supported yet')
        for w_arg in args_w:
            write(interp.to_s_string(w_arg).str_w())
        return w_nil


INSPECT = symbols.intern('inspect')


class W_P(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        from rpyyarv import interp
        from rpyyarv.objects.array import W_Array
        for w_arg in args_w:
            w_str = interp.send(w_arg, INSPECT, [])
            if not isinstance(w_str, W_String):
                raise UnsupportedOperation('inspect of %s returned no String'
                                           % w_arg.repr())
            write(w_str.str_w() + '\n')
        if len(args_w) == 0:
            return w_nil
        if len(args_w) == 1:
            return args_w[0]
        return W_Array(args_w[:])


class W_Printf(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        if len(args_w) == 0:
            return w_nil
        w_fmt = args_w[0]
        if not isinstance(w_fmt, W_String):
            raise UnsupportedOperation('printf to %s is not supported yet'
                                       % w_fmt.getclass().name)
        write(stringlib.sprintf(w_fmt, args_w[1:]).str_w())
        return w_nil


class W_ObjectClass(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        return w_recv.ruby_class()


NIL_TO_S = W_String('', frozen=True)
TRUE_TO_S = W_String('true', frozen=True)
FALSE_TO_S = W_String('false', frozen=True)


class W_ToS(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        if isinstance(w_recv, W_String):
            return w_recv
        if w_recv is w_nil:
            return NIL_TO_S
        if w_recv is w_true:
            return TRUE_TO_S
        if w_recv is w_false:
            return FALSE_TO_S
        return W_String(w_recv.to_s_str())

class W_BenchNowNs(W_CFunc):
    """Monotonic clock in integer nanoseconds, for the benchmark harness."""
    def call(self, w_recv, args_w, w_block):
        return newint(now_ns())

FIXNUM_MIN = -(1 << 62)
FIXNUM_MAX = (1 << 62) - 1


class W_Equal(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        w_other = args_w[0]
        if w_recv is w_other:
            return w_true
        if isinstance(w_recv, W_Fixnum) and isinstance(w_other, W_Fixnum):
            value = w_recv.int_w()
            if value == w_other.int_w():
                if FIXNUM_MIN <= value <= FIXNUM_MAX:
                    return w_true
                raise UnsupportedOperation(
                    '%s of %d, a Bignum in CRuby, is not supported yet'
                    % (symbols.name_of(self.mid), value))
        elif isinstance(w_recv, W_Float) and isinstance(w_other, W_Float):
            if w_recv.floatval == w_other.floatval:
                raise UnsupportedOperation(
                    '%s of two Floats is not supported yet'
                    % symbols.name_of(self.mid))
        elif isinstance(w_recv, W_String) and isinstance(w_other, W_String):
            if (w_recv.frozen and w_other.frozen
                    and w_recv.str_w() == w_other.str_w()):
                raise UnsupportedOperation(
                    '%s of two frozen Strings is not supported yet'
                    % symbols.name_of(self.mid))
        return w_false


class W_NotEqual(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        from rpyyarv import interp
        return newbool(not interp.send(w_recv, EQ, args_w).is_true())


class W_CaseEqual(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        return newbool(equal(w_recv, args_w[0]))


class W_CaseEqualNotYet(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        raise UnsupportedOperation('%s#=== is not supported yet'
                                   % w_recv.getclass().name)


class W_Not(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        return newbool(not w_recv.is_true())


EQ = symbols.intern('==')
EQQ = symbols.intern('===')
INITIALIZE_COPY = symbols.intern('initialize_copy')
CLONE = symbols.intern('clone')


class W_Dup(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        from rpyyarv import helpers
        from rpyyarv import interp
        from rpyyarv.objects import hash as hashlib
        from rpyyarv.objects.array import W_Array
        from rpyyarv.objects.instance import W_Object
        if (helpers.is_number(w_recv) or isinstance(w_recv, W_Symbol)
                or w_recv is w_nil or w_recv is w_true or w_recv is w_false):
            return w_recv
        if isinstance(w_recv, W_Array):
            w_copy = W_Array(w_recv.items()[:])
        elif isinstance(w_recv, hashlib.W_Hash):
            w_copy = hashlib.copy(w_recv)
        elif isinstance(w_recv, W_String):
            w_copy = w_recv.copy()
            if self.mid == CLONE:
                w_copy.frozen = w_recv.frozen
        elif isinstance(w_recv, W_Object):
            w_copy = W_Object(w_recv.w_class)
            w_copy.ivar_map = w_recv.ivar_map
            w_copy.storage_w = w_recv.storage_w[:]
        else:
            raise UnsupportedOperation('%s of %s is not supported yet'
                                       % (symbols.name_of(self.mid),
                                          w_recv.repr()))
        w_init = w_copy.getclass().find_method(INITIALIZE_COPY)
        if w_init is not None:
            interp.call_method(w_init, w_copy, [w_recv], None)
        return w_copy


def equal(w_a, w_b):
    from rpyyarv import helpers
    from rpyyarv import interp
    if w_a is w_b:
        return True
    if helpers.numeric_fast(w_a, w_b, BOP_EQ):
        return helpers.w_eq(w_a, w_b).is_true()
    return interp.send(w_a, EQ, [w_b]).is_true()


def install_to_s(w_class):
    to_s_id = symbols.intern('to_s')
    w_class.add_method(to_s_id, W_ToS(to_s_id, 0))


class W_Inspect(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        return W_String(w_recv.repr())


def install_inspect(w_class):
    mid = symbols.intern('inspect')
    w_class.add_method(mid, W_Inspect(mid, 0))


def install_identity_eq(w_class):
    w_class.add_method(EQ, W_Equal(EQ, 1))


def install_case_equal(w_class, cls=W_CaseEqual):
    w_class.add_method(EQQ, cls(EQQ, 1))


METHOD_MISSING = symbols.intern('method_missing')


class W_MethodMissing(W_CFunc):
    _immutable_fields_ = ['w_target']

    def __init__(self, mid, w_target):
        W_CFunc.__init__(self, mid, -1)
        self.w_target = w_target

    def call(self, w_recv, args_w, w_block):
        from rpyyarv import interp
        return interp.call_method(self.w_target, w_recv,
                                  [newsymbol(self.mid)] + args_w, w_block)


def method_missing(w_recv, w_class, mid):
    w_target = w_class.find_method(METHOD_MISSING)
    if w_target is None:
        raise w_recv.no_method_error(mid)
    if not isinstance(w_recv, W_Object):
        raise UnsupportedOperation('method_missing on %s is not supported yet'
                                   % w_recv.repr())
    # Lacking a method CRuby's Object has is RPyYARV's gap, not a miss
    name = symbols.name_of(mid)
    if name in optable.CRUBY_OBJECT_METHODS:
        raise UnsupportedOperation('Object#%s is not supported yet' % name)
    return W_MethodMissing(mid, w_target)


class W_Send(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        from rpyyarv import interp
        if len(args_w) == 0:
            raise UnsupportedOperation('no method name given')
        w_name = args_w[0]
        if isinstance(w_name, W_Symbol):
            mid = w_name.mid
        elif isinstance(w_name, W_String):
            mid = symbols.intern(w_name.str_w())
        else:
            raise UnsupportedOperation('%s is not a symbol nor a string'
                                       % w_name.repr())
        return interp.call_method(w_recv.lookup_method(mid), w_recv,
                                  args_w[1:], w_block)


def _loop_location(w_iseq):
    return 'loop { %s }' % w_iseq.name


loop_driver = JitDriver(name='loop', greens=['w_iseq'], reds='auto',
                        get_printable_location=_loop_location)


class W_Loop(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        from rpyyarv import interp
        if w_block is None:
            raise UnsupportedOperation(
                "loop without a block (an Enumerator) is not supported yet")
        w_iseq = w_block.w_iseq
        while True:
            loop_driver.jit_merge_point(w_iseq=w_iseq)
            interp.call_block(w_block, [])


class W_KernelInteger(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        if len(args_w) != 1:
            raise UnsupportedOperation(
                'Integer() with a base or options is not supported yet')
        w_arg = args_w[0]
        if isinstance(w_arg, W_String):
            status, value = str_to_fixnum(w_arg.str_w())
            if status == 0:
                raise UnsupportedOperation('invalid value for Integer(): %s'
                                           % w_arg.repr())
            if status == 2:
                raise UnsupportedOperation(
                    'Integer() of %s needs a Bignum, which is not supported '
                    'yet' % w_arg.repr())
            return newint(value)
        if not isinstance(w_arg, W_Integer):
            raise UnsupportedOperation('Integer() of %s is not supported yet'
                                       % w_arg.getclass().name)
        return w_arg


loaded_features = {}


def load_file(path):
    raise UnsupportedOperation('require_relative is not supported yet')


class W_BlockGiven(W_FrameFunc):
    def call_from(self, frame, iseq, args_w):
        from rpyyarv import interp
        return newbool(interp.method_frame(frame).w_block is not None)


class W_RequireRelative(W_FrameFunc):
    def call_from(self, frame, iseq, args_w):
        base = iseq.path
        w_feature = args_w[0]
        if base == '':
            raise UnsupportedOperation('cannot infer basepath')
        feature = path_string(w_feature)
        assert_str0(feature)
        return require_path(rabspath(rjoin(dirname_of(base), feature)))


def require_path(path):
    from rpyyarv import interp
    from rpyyarv.frame import Frame
    if path.endswith('.so') or path.endswith('.o'):
        raise UnsupportedOperation(
            'requiring an extension library is not supported')
    key = path if path.endswith('.rb') else path + '.rb'
    if key in loaded_features:
        return w_false
    try:
        os.stat(key)
    except OSError:
        raise UnsupportedOperation('cannot load such file -- %s' % path)
    loaded_features[key] = True
    w_iseq = load_file(key)
    top = Frame(w_iseq)
    try:
        interp.execute(w_iseq, top)
    except interp.BlockReturn as e:
        if e.home is not top:
            raise
    return w_true


class W_Require(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        feature = path_string(args_w[0])
        assert_str0(feature)
        if not (feature.startswith('/') or feature.startswith('./') or
                feature.startswith('../')):
            raise UnsupportedOperation(
                'require of %s searches $LOAD_PATH, which is not supported '
                'yet' % feature)
        return require_path(rabspath(feature))


def install(w_class):
    puts_id = symbols.intern('puts')
    w_class.add_method(puts_id, W_Puts(puts_id, -1, True))  # Kernel#puts is private
    print_id = symbols.intern('print')
    w_class.add_method(print_id, W_Print(print_id, -1, True))
    p_id = symbols.intern('p')
    w_class.add_method(p_id, W_P(p_id, -1, True))
    printf_id = symbols.intern('printf')
    w_class.add_method(printf_id, W_Printf(printf_id, -1, True))
    to_s_id = symbols.intern('to_s')
    w_class.add_method(to_s_id, W_ToS(to_s_id, 0))
    integer_id = symbols.intern('Integer')
    w_class.add_method(integer_id, W_KernelInteger(integer_id, -1, True))
    loop_id = symbols.intern('loop')
    w_class.add_method(loop_id, W_Loop(loop_id, 0, True))
    given_id = symbols.intern('block_given?')
    w_class.add_method(given_id, W_BlockGiven(given_id, 0, True))
    mid = symbols.intern('require')
    w_class.add_method(mid, W_Require(mid, 1, True))
    require_id = symbols.intern('require_relative')
    w_class.add_method(require_id, W_RequireRelative(require_id, 1, True))
    now_id = symbols.intern('bench_now_ns')
    w_class.add_method(now_id, W_BenchNowNs(now_id, 0))
    for name, cls, arity in [('==', W_Equal, 1), ('!=', W_NotEqual, 1),
                             ('!', W_Not, 0), ('dup', W_Dup, 0),
                             ('clone', W_Dup, 0), ('send', W_Send, -1),
                             ('__send__', W_Send, -1),
                             ('equal?', W_Equal, 1),
                             ('class', W_ObjectClass, 0)]:
        mid = symbols.intern(name)
        w_class.add_method(mid, cls(mid, arity))
