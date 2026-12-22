from __future__ import absolute_import
import os

from rpython.rtyper.lltypesystem import lltype, rffi
from rpython.rlib.objectmodel import not_rpython

from rpyyarv.boot import _core
from rpyyarv.boot._core import _ext, VALUE, INTP, _HERE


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
        assert ret in ('VALUE', 'void'), 'protected shims return VALUE/void'
        proto = '%s rpyyarv_%s(%s)' % (c_ret, name,
                                       ', '.join(exported + ['int *state']))
        fields = ''.join('    %s %s;\n' % (_ARGS[k][1], n) for k, n in params)
        unpack = ', '.join('p->%s' % n for k, n in params)
        result = ('%s(%s); return Qnil;' if ret == 'void'
                  else 'return %s(%s);') % (impl, unpack)
        _c_defs.append(
            'struct %s_args {\n%s    char unused;\n};\n\n'
            'static VALUE\n%s_body(VALUE argp)\n{\n'
            '    struct %s_args *p = (struct %s_args *)argp;\n    %s\n}\n'
            % (impl, fields, impl, impl, impl, result))
        init = ''.join('    a.%s = (%s)%s;\n' % (n, _ARGS[k][1], n)
                       for k, n in params)
        flush_s = '    rpyyarv_maybe_flush_classes_gone();\n' if reenters else ''
        tail = (flush_s
                + '    rpyyarv_protect_cached(%s_body, (VALUE)&a, state);\n' % impl
                + flush_s
                if ret == 'void' else
                flush_s
                + '    VALUE r = rpyyarv_protect_cached(%s_body, (VALUE)&a, state);\n' % impl
                + flush_s
                + '    return *state ? (uintptr_t)Qnil : (uintptr_t)r;\n')
        _c_defs.append('%s\n{\n    struct %s_args a;\n%s    *state = 0;\n%s}\n'
                       % (proto, impl, init, tail))
    _c_protos.append(proto + ';')


@not_rpython
def _make_caller(name, params, ret, fn, protect, fail_arg):
    names = [n for k, n in params]
    lines = ['def %s(%s):' % (name, ', '.join(names))]
    ind = '    '
    if protect is not None:
        lines.append(ind + 'state = _enter_status()')
    args = []
    for k, n in params:
        if k == 'str':
            lines.append(ind + 'with rffi.scoped_str2charp(%s) as c_%s:' %
                         (n, n))
            ind += '    '
            args.append('c_%s' % n)
        else:
            args.append('rffi.cast(_T_%s, %s)' % (n, n))
    if protect is not None:
        args.append('state')
    lines.append(ind + 'res = _fn(%s)' % ', '.join(args))
    ind = '    '
    if protect is not None:
        label = fail_arg if fail_arg is not None else repr(protect)
        lines.append(ind + 'if _leave_status(state):')
        lines.append(ind + '    _failed(%s)' % label)
    if ret == 'VALUE' or ret in ('int', 'long'):
        lines.append(ind + 'return rffi.cast(lltype.Signed, res)')
    elif ret == 'bool':
        lines.append(ind + 'return rffi.cast(lltype.Signed, res) != 0')
    elif ret == 'cstr':
        lines.append(ind + "return rffi.charp2str(res) if res else ''")
    ns = {'rffi': rffi, 'lltype': lltype, '_fn': fn,
          '_enter_status': _core._enter_status,
          '_leave_status': _core._leave_status, '_failed': _core._failed}
    for k, n in params:
        ns['_T_%s' % n] = _ARGS[k][2]
    exec('\n'.join(lines) + '\n', ns)
    return ns[name]


@not_rpython
def shim(name, sig, ret, body, protect=None, fail_arg=None, raw=False,
         reenters=True, gc=True, marks=None, releasegil=False):
    assert protect is None or reenters, 'a protected call re-enters Ruby'
    params = _params(sig)
    _emit_c(name, params, ret, body, protect, reenters=reenters)
    ll_args = [_ARGS[k][2] for k, n in params]
    if protect is not None:
        ll_args.append(INTP)
    fn = _ext('rpyyarv_' + name, ll_args, _RETS[ret][2], reenters=reenters,
              marks=marks, releasegil=releasegil, gc=gc)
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
