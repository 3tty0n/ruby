from __future__ import absolute_import
import os

from rpython.rtyper.lltypesystem import lltype, rffi
from rpython.rlib.objectmodel import not_rpython

from rpyyarv.boot import _core
from rpyyarv.boot._core import _ext, VALUE, _HERE
from rpyyarv.value import FAILED


_ARGS = {
    'VALUE': ('uintptr_t', 'VALUE', VALUE),
    'ID': ('uintptr_t', 'ID', VALUE),
    'int': ('int', 'int', rffi.INT),
    'uint': ('unsigned int', 'unsigned int', rffi.UINT),
    'long': ('long', 'long', rffi.LONG),
    'double': ('double', 'double', rffi.DOUBLE),
    'str': ('const char *', 'const char *', rffi.CCHARP),
}
_RETS = {
    'VALUE': ('uintptr_t', 'VALUE', VALUE),
    'bool': ('int', 'int', rffi.INT),
    'int': ('int', 'int', rffi.INT),
    'long': ('long', 'long', rffi.LONG),
    'cstr': ('const char *', 'const char *', rffi.CCHARP),
    'void': ('void', 'void', lltype.Void),
}

_GUARDED = {
    'VALUE': ('return %s;', '(uintptr_t)r', 'RPYYARV_FAILED', FAILED),
    'bool': ('return %s ? Qtrue : Qfalse;', 'r == Qtrue', '-1', -1),
    'void': ('%s; return Qnil;', '((void)r, 0)', '-1', -1),
}

_c_defs = []
_c_protos = []


def _params(sig):
    out = []
    for part in sig.split(','):
        part = part.strip()
        if part:
            kind, name = part.split()
            assert kind in _ARGS, kind
            out.append((kind, name))
    return out


def _impl_body(ret, body):
    if ';' in body:
        return body.strip()
    if ret == 'void':
        return '%s;' % body
    if ret == 'bool':
        return 'return (%s) ? 1 : 0;' % body
    return 'return %s;' % body


@not_rpython
def _emit_c(name, params, ret, body, protect, reenters=False):
    c_ret, impl_ret, _ = _RETS[ret]
    impl = 'rpyyarv_gen_%s' % name
    typed = ', '.join('%s %s' % (_ARGS[k][1], n) for k, n in params)
    _c_defs.append('static inline %s\n%s(%s)\n{\n    %s\n}\n' % (
        impl_ret, impl, typed or 'void', _impl_body(ret, body)))
    exported = ['%s %s' % (_ARGS[k][0], n) for k, n in params]
    casts = ', '.join('(%s)%s' % (_ARGS[k][1], n) for k, n in params)
    if protect is None:
        proto = '%s rpyyarv_%s(%s)' % (c_ret, name, ', '.join(exported) or
                                       'void')
        call = '%s(%s)' % (impl, casts)
        if ret == 'void':
            stmt = '%s;' % call
        elif ret == 'VALUE':
            stmt = 'return (uintptr_t)%s;' % call
        else:
            stmt = 'return %s;' % call
        if reenters:
            if ret == 'void':
                body_s = ('rpyyarv_maybe_flush_classes_gone();\n    '
                          '%s\n    rpyyarv_maybe_flush_classes_gone();' % stmt)
            else:
                res_decl = '%s _r = %s;' % (c_ret, call if ret != 'VALUE' else '(uintptr_t)' + call)
                body_s = ('rpyyarv_maybe_flush_classes_gone();\n    '
                          '%s\n    rpyyarv_maybe_flush_classes_gone();\n    '
                          'return _r;' % res_decl)
        else:
            body_s = stmt
        _c_defs.append('%s\n{\n    %s\n}\n' % (proto, body_s))
    else:
        assert ret in _GUARDED, 'a protected shim cannot return ' + ret
        box, unbox, failed, _ = _GUARDED[ret]
        if ret == 'void':
            c_ret = 'int'
        proto = '%s rpyyarv_%s(%s)' % (c_ret, name,
                                       ', '.join(exported) or 'void')
        fields = ''.join('    %s %s;\n' % (_ARGS[k][1], n) for k, n in params)
        unpack = ', '.join('p->%s' % n for k, n in params)
        result = box % ('%s(%s)' % (impl, unpack))
        _c_defs.append(
            'struct %s_args {\n%s    char unused;\n};\n\n'
            'static VALUE\n%s_body(VALUE argp)\n{\n'
            '    struct %s_args *p = (struct %s_args *)argp;\n    %s\n}\n'
            % (impl, fields, impl, impl, impl, result))
        init = ''.join('    a.%s = (%s)%s;\n' % (n, _ARGS[k][1], n)
                       for k, n in params)
        _c_defs.append('%s\n{\n    struct %s_args a;\n%s'
                       '    int state = 0;\n'
                       '    rpyyarv_maybe_flush_classes_gone();\n'
                       '    VALUE r = rpyyarv_protect_guest(%s_body, '
                       '(VALUE)&a, &state);\n'
                       '    return state ? %s : %s;\n}\n'
                       % (proto, impl, init, impl, failed, unbox))
    _c_protos.append(proto + ';')


@not_rpython
def _make_caller(name, params, ret, fn, protect, fail_arg):
    names = [n for k, n in params]
    lines = ['def %s(%s):' % (name, ', '.join(names))]
    ind = '    '
    if protect is not None:
        lines.append(ind + 'depth = _open_crossing()')
    args = []
    for k, n in params:
        if k == 'str':
            lines.append(ind + 'with rffi.scoped_str2charp(%s) as c_%s:' %
                         (n, n))
            ind += '    '
            args.append('c_%s' % n)
        else:
            args.append('rffi.cast(_T_%s, %s)' % (n, n))
    lines.append(ind + 'res = _fn(%s)' % ', '.join(args))
    ind = '    '
    if protect is not None:
        label = fail_arg if fail_arg is not None else repr(protect)
        lines.append(ind + '_close_crossing(depth)')
        lines.append(ind + 'if rffi.cast(lltype.Signed, res) == %d:'
                     % _GUARDED[ret][3])
        lines.append(ind + '    _failed(%s)' % label)
    if ret == 'VALUE' or ret in ('int', 'long'):
        lines.append(ind + 'return rffi.cast(lltype.Signed, res)')
    elif ret == 'bool':
        lines.append(ind + 'return rffi.cast(lltype.Signed, res) != 0')
    elif ret == 'cstr':
        lines.append(ind + "return rffi.charp2str(res) if res else ''")
    ns = {'rffi': rffi, 'lltype': lltype, '_fn': fn,
          '_open_crossing': _core.open_crossing,
          '_close_crossing': _core.close_crossing, '_failed': _core._failed}
    for k, n in params:
        ns['_T_%s' % n] = _ARGS[k][2]
    exec('\n'.join(lines) + '\n', ns)
    return ns[name]


@not_rpython
def shim(name, sig, ret, body, protect=None, fail_arg=None, raw=False,
         reenters=True, gc=True, marks=None, releasegil=False, raises=True):
    assert protect is None or (reenters and not raw), name
    params = _params(sig)
    _emit_c(name, params, ret, body, protect, reenters=reenters)
    ll_args = [_ARGS[k][2] for k, n in params]
    ll_ret = _RETS[ret][2]
    if protect is not None:
        raises = False
        if ret == 'void':
            ll_ret = rffi.INT
    fn = _ext('rpyyarv_' + name, ll_args, ll_ret, reenters=reenters,
              marks=marks, releasegil=releasegil, gc=gc, raises=raises)
    if raw:
        return fn
    return _make_caller(name, params, ret, fn, protect, fail_arg)


def _write_if_changed(path, text):
    if os.path.exists(path):
        with open(path) as f:
            if f.read() == text:
                return
    with open(path, 'w') as f:
        f.write(text)


@not_rpython
def flush():
    head = '/* GENERATED from shim() in boot/ -- DO NOT EDIT. */\n'
    _write_if_changed(os.path.join(_HERE, 'boot_gen.h'),
                      head + '\n'.join(_c_protos) + '\n')
    _write_if_changed(os.path.join(_HERE, 'boot_gen.inc'),
                      head + '\n'.join(_c_defs))
