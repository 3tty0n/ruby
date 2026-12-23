from rpyyarv import boot
from rpyyarv import dispatch
from rpyyarv import gcroots
from rpyyarv import rubycall
from rpyyarv import value
from rpyyarv.error import RPyYarvError, RubyException
from rpyyarv.frame import Frame
from rpyyarv.rlib import dont_look_inside

from rpyyarv.interp.consts_ids import COMPILE, INSTANCE_EVAL, LOCAL_VARIABLE_SET
from rpyyarv.interp.cref import _cref_of, _push_cref
from rpyyarv.interp.args import _declare_locals, _slot_named


@dont_look_inside
def _eval_rpy(frame, recv, source, file_v, line_v):
    if value.is_immediate(source) or not boot.is_string(source):
        return value.Q_UNDEF
    name = boot.str_of(source)
    if name.startswith('def self.run'):
        from rpyyarv import bootiseq
        from rpyyarv import loader
        from rpyyarv import prelude
        w_iseq = loader.load_strict(bootiseq.load(prelude._compile(name)))
        return execute(w_iseq, Frame(w_iseq, recv, frame.cref, frame.entry))
    if len(name) == 0:
        return value.Q_UNDEF
    if name[0] < 'A' or name[0] > 'Z' or not _is_word(name):
        if name.find('return') < 0 \
                and len(_eval_local_names(frame, name)) == 0:
            return value.Q_UNDEF
        if file_v == value.Q_NIL:
            file_v = boot.str_new('(eval at %s:%d)' % (
                frame.w_iseq.path, frame.w_iseq.line_for(frame.pc)))
        return _eval_with_locals(frame, recv, _cref_of(frame), source, file_v,
                                 line_v)
    return _const_lexical(_cref_of(frame), rubycall.intern(name))


def _is_word(name):
    i = 1
    while i < len(name):
        c = name[i]
        if not ((c >= 'A' and c <= 'Z') or (c >= 'a' and c <= 'z')
                or (c >= '0' and c <= '9') or c == '_'):
            return False
        i += 1
    return True


@dont_look_inside
def _eval_receiver(recv):
    if dispatch.is_known_class(recv) or dispatch.is_known_module(recv):
        return True
    if value.is_immediate(recv):
        return False
    kind = value.heap_type(recv)
    if kind != value.T_CLASS and kind != value.T_MODULE:
        return False
    dispatch.adopt(recv)
    return True


def _module_eval_rpy(frame, recv, source, file_v, line_v):
    if value.is_immediate(source) or not boot.is_string(source):
        return value.Q_UNDEF
    return _eval_with_locals(frame, recv, _push_cref(_cref_of(frame), recv),
                             source, file_v, line_v)


def _eval_with_locals(frame, recv, cref, source, file_v, line_v):
    text = boot.str_of(source)
    line = value.fix2int(line_v) if value.is_fixnum(line_v) else 1
    names = _eval_local_names(frame, text)
    declared = ''
    if len(names) > 0:
        declared = _declare_locals(names)
        line -= 1
    mark = gcroots.consts_mark()
    w_body = None
    gcroots.hold(file_v)
    try:
        w_iseq = None
        if text.find('return') >= 0:
            w_iseq = _load_block(source, declared, file_v, line)
            w_body = w_iseq.iseqs[0]
            if not w_body.has_return_throw:
                gcroots.consts_rollback(mark)
                w_iseq = None
                w_body = None
        if w_iseq is None:
            w_iseq = _load_compiled(_compile_eval(
                boot.str_wrapped(declared, source, ''), file_v, line))
    except RubyException:
        gcroots.consts_rollback(mark)
        return value.Q_UNDEF
    except RPyYarvError:
        gcroots.consts_rollback(mark)
        return value.Q_UNDEF
    finally:
        gcroots.release(file_v)
    callee = Frame(w_iseq, recv, cref, frame.entry)
    callee.defining_frame = frame
    _copy_eval_locals(frame, callee, w_iseq, False)
    try:
        if w_body is None:
            return execute(w_iseq, callee)
        body = Frame(w_body, recv, cref, frame.entry)
        body.defining_frame = callee
        return execute(w_body, body)
    finally:
        _copy_eval_locals(frame, callee, w_iseq, True)


def _load_compiled(iseqw):
    from rpyyarv import bootiseq
    from rpyyarv import loader
    gcroots.hold(iseqw)
    try:
        return loader.load_strict(bootiseq.load(iseqw))
    finally:
        gcroots.release(iseqw)


def _load_block(source, declared, file_v, line):
    verbose = boot.gvar_get('$VERBOSE')
    boot.gvar_set('$VERBOSE', value.Q_NIL)
    try:
        _compile_eval(boot.str_wrapped(declared, source, ''), file_v, line)
        iseqw = _compile_eval(
            boot.str_wrapped(declared + '->(){\n', source, '\n}'), file_v,
            line - 1)
    finally:
        boot.gvar_set('$VERBOSE', verbose)
    return _load_compiled(iseqw)


@dont_look_inside
def _compile_eval(source, file_v, line):
    rubyvm = boot.const_get(value.core_class(value.C_OBJECT),
                            boot.intern('RubyVM'))
    iseq_class = boot.const_get(rubyvm, boot.intern('InstructionSequence'))
    gcroots.hold(source)
    try:
        return boot.funcallv(iseq_class, boot.intern('compile'),
                             [source, file_v, file_v, value.int2fix(line)],
                             COMPILE)
    finally:
        gcroots.release(source)


@dont_look_inside
def _binding_rpy(frame):
    src = boot.str_new('binding')
    gcroots.hold(src)
    try:
        b = rubycall.call1(frame.self_val, INSTANCE_EVAL, src)
    finally:
        gcroots.release(src)
    if value.is_immediate(b):
        return value.Q_UNDEF
    gcroots.hold(b)
    try:
        f = frame
        n = 0
        seen = {}
        while f is not None and n < MAX_SCOPES:
            names = f.w_iseq.local_names
            i = 0
            while i < len(names):
                name = names[i]
                if _is_local_name(name) and name not in seen:
                    seen[name] = True
                    rubycall.call2(b, LOCAL_VARIABLE_SET,
                                   rubycall.sym_value(rubycall.intern(name)),
                                   f.local_get(i))
                i += 1
            f = f.defining_frame
            n += 1
    finally:
        gcroots.release(b)
    return b


def _is_local_name(name):
    if len(name) == 0 or name == 'it':
        return False
    c = name[0]
    if not ((c >= 'a' and c <= 'z') or c == '_'):
        return False
    i = 1
    while i < len(name):
        c = name[i]
        if not ((c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z')
                or (c >= '0' and c <= '9') or c == '_'):
            return False
        i += 1
    return not (len(name) == 2 and name[0] == '_'
                and name[1] >= '0' and name[1] <= '9')


def _eval_local_names(frame, text):
    names = []
    seen = {}
    f = frame
    n = 0
    while f is not None and n < MAX_SCOPES:
        for name in f.w_iseq.local_names:
            if _is_local_name(name) and name not in seen \
                    and text.find(name) >= 0:
                seen[name] = True
                names.append(name)
        f = f.defining_frame
        n += 1
    return names


def _copy_eval_locals(frame, callee, w_iseq, back):
    f = frame
    n = 0
    seen = {}
    while f is not None and n < MAX_SCOPES:
        names = f.w_iseq.local_names
        i = 0
        while i < len(names):
            name = names[i]
            if _is_local_name(name) and name not in seen:
                seen[name] = True
                at = _slot_named(w_iseq, name)
                if at >= 0:
                    if back:
                        f.local_set(i, callee.local_get(at))
                    else:
                        callee.local_set(at, f.local_get(i))
            i += 1
        f = f.defining_frame
        n += 1


from rpyyarv.interp.throws import MAX_SCOPES
from rpyyarv.interp.consts import _const_lexical
from rpyyarv.interp.execute import execute
