from __future__ import absolute_import

from rpython.rlib.objectmodel import not_rpython
from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.rlib import dont_look_inside


_NUMBERS = {
    'int': ('int', rffi.INT),
    'uint': ('unsigned int', rffi.UINT),
    'long': ('long', rffi.LONG),
    'double': ('double', rffi.DOUBLE),
}
_POINTERS = {
    'str': ('const char *', rffi.CCHARP),
    'ptr': ('const void *', rffi.VOIDP),
}
_ANSWERS = {'void': -1, 'bool': -1}


_COPY = """\
    %(value)s %(name)s[n%(name)s + 1];
    for (int i = 0; i < n%(name)s; i++) %(name)s[i] = %(name)s_at[i];
"""
_BODY = """\
static inline %(plain)s
%(impl)s(%(params)s)
{
    %(body)s
}

"""
_DIRECT = """\
%(c_ret)s
%(exported)s(%(exported_params)s)
{
%(before)s    %(return)s%(impl)s(%(args)s);
}
"""
_DRAINED = """\
%(c_ret)s
%(exported)s(%(exported_params)s)
{
%(before)s    %(drain)s
    %(result)s%(impl)s(%(args)s);
    %(drain)s
%(answer)s}
"""
_CAUGHT = """\
struct %(impl)s_args {
%(fields)s};

static %(value)s
%(impl)s_body(%(value)s argp)
{
    struct %(impl)s_args *p = (struct %(impl)s_args *)argp;
    %(keep)s%(impl)s(%(packed)s);
    return 0;
}

%(c_ret)s
%(exported)s(%(exported_params)s)
{
%(before)s    struct %(impl)s_args _args = {%(initial)s};
    int _state = 0;
    %(drain)s
    %(catch)s(%(impl)s_body, (%(value)s)&_args, &_state);
%(report)s}
"""


def _named(ctype, name):
    return ctype + name if ctype.endswith('*') else '%s %s' % (ctype, name)


class HostStubs(object):
    @not_rpython
    def __init__(self, extern, prefix, value, words, failed, labels, protect,
                 swallow, drain, open_call, close_call, limit, refuse,
                 take_vector, give_vector, fail):
        self.extern = extern
        self.prefix = prefix
        self.value, VALUE = value
        self.VALUE = VALUE
        self.vector = value[0] + 'S'
        self.c_types = dict(_NUMBERS, **_POINTERS)
        self.c_types['flag'] = _NUMBERS['int']
        for word in (self.value,) + words:
            self.c_types[word] = (word, VALUE)
        self.c_failed, failed_word = failed
        self.answers = dict(_ANSWERS)
        self.answers[self.value] = failed_word
        self.labels = labels
        self.protect = protect
        self.swallow = swallow
        self.drain = drain
        self.names = {
            'rffi': rffi, 'lltype': lltype, '_open': open_call,
            '_close': close_call, '_take': take_vector,
            '_give': give_vector, '_VALUE': VALUE,
            '_fail': fail, '_limit': limit, '_refuse': refuse}
        self.definitions = []

    def _params(self, sig):
        return [tuple(part.split()) for part in sig.split(',') if part]

    def _c_params(self, params):
        out = []
        for kind, name in params:
            if kind == self.vector:
                out.append(('int', 'n' + name, rffi.INT))
                out.append(('const %s *' % self.value, name,
                            rffi.CArrayPtr(self.VALUE)))
            elif kind not in self.labels:
                c_type, T = self.c_types[kind]
                out.append((c_type, name, T))
        return out

    def _result(self, ret, protected):
        if ret == 'bool' or (ret == 'void' and protected):
            return _NUMBERS['int']
        if ret == 'void':
            return 'void', lltype.Void
        return self.c_types[ret]

    def _body(self, ret, body):
        if ';' in body:
            return body.strip()
        if ret == 'void':
            return '%s;' % body
        return 'return %s;' % ('(%s) ? 1 : 0' % body if ret == 'bool'
                               else body)

    @not_rpython
    def _define(self, name, params, ret, body, before, otherwise, protected,
                reenters):
        c_params = self._c_params(params)
        vectors = [n for k, n in params if k == self.vector]
        plain = self._result(ret, False)[0]
        kept = '' if ret == 'void' else _named(plain, 'result')
        fields = [_named(t, n) for t, n, _ in c_params]
        exported = [_named(t, n + '_at' if n in vectors else n)
                    for t, n, _ in c_params]
        c_ret = self._result(ret, protected)[0]
        text = {
            'value': self.value, 'plain': plain, 'c_ret': c_ret,
            'impl': '%sgen_%s' % (self.prefix, name),
            'exported': self.prefix + name, 'drain': self.drain,
            'params': ', '.join(fields) or 'void',
            'exported_params': ', '.join(exported) or 'void',
            'args': ', '.join(n for _, n, _ in c_params),
            'initial': ', '.join([n for _, n, _ in c_params] + ['0']),
            'packed': ', '.join('p->' + n for _, n, _ in c_params),
            'fields': ''.join('    %s;\n' % f
                              for f in fields + [kept or 'char unused']),
            'body': self._body(ret, body),
            'before': ''.join(_COPY % {'value': self.value, 'name': n}
                              for n in vectors)
            + ('    %s\n' % before.strip() if before else ''),
            'keep': 'p->result = ' if kept else '',
            'result': _named(plain, '_result = ') if kept else '',
            'return': 'return ' if kept else '',
            'answer': '    return _result;\n' if kept else '',
            'catch': self.protect if protected else self.swallow,
            'failed': otherwise if not protected else (
                self.c_failed if ret == self.value else '-1'),
            'passed': '_args.result' if kept else '0'}
        text['report'] = '' if c_ret == 'void' else (
            '    return _state ? %(failed)s : %(passed)s;\n' % text)
        if protected or otherwise is not None:
            template = _CAUGHT
        else:
            template = _DRAINED if reenters else _DIRECT
        self.definitions.append((_BODY + template) % text)

    @not_rpython
    def _caller(self, name, params, ret, fn, label, fail_arg, checked,
                caught):
        ns = dict(self.names, _fn=fn, _label=label or name)
        lines, args, after = [], [], []
        ind = '    '
        text = '_label'
        for kind, n in params:
            if kind in self.labels:
                ns['_name'] = self.labels[kind]
            if n == fail_arg:
                text = '_name(%s)' % n if kind in self.labels else n
        for kind, n in params:
            if kind in self.labels:
                continue
            if kind == self.vector:
                lines += ['    if len(%s) > _limit:' % n,
                          '        _refuse(%s)' % text,
                          '    v_%s = _take(len(%s))' % (n, n),
                          '    for i in range(len(%s)):' % n,
                          '        v_%s[i] = rffi.cast(_VALUE, %s[i])'
                          % (n, n)]
                after.append('    _give(v_%s)' % n)
                args += ['rffi.cast(rffi.INT, len(%s))' % n, 'v_%s' % n]
                continue
            if kind == 'str':
                args.append('c_%s' % n)
                continue
            ns['_T_' + n] = self.c_types[kind][1]
            args.append('rffi.cast(_T_%s, %s)' % (
                n, '1 if %s else 0' % n if kind == 'flag' else n))
        if caught:
            lines.append('    depth = _open()')
            after.insert(0, '    _close(depth)')
        for kind, n in params:
            if kind == 'str':
                lines.append('%swith rffi.scoped_str2charp(%s) as c_%s:'
                             % (ind, n, n))
                ind += '    '
        lines.append('%sres = _fn(%s)' % (ind, ', '.join(args)))
        lines += after
        if checked:
            lines += ['    if rffi.cast(lltype.Signed, res) == %d:'
                      % self.answers[ret], '        _fail(%s)' % text]
        if ret == 'str':
            lines.append("    return rffi.charp2str(res) if res else ''")
        elif ret != 'void':
            lines.append('    return rffi.cast(lltype.Signed, res)'
                         + (' != 0' if ret == 'bool' else ''))
        exec('def %s(%s):\n%s\n' % (name, ', '.join(n for _, n in params),
                                    '\n'.join(lines)), ns)
        caller = ns[name]
        if any(kind == self.vector for kind, _ in params):
            return dont_look_inside(caller)
        return caller

    @not_rpython
    def __call__(self, name, sig, ret, body=None, protect=None, fail_arg=None,
                 otherwise=None, catches=False, before=None, raw=False,
                 reenters=True, gc=True, raises=True):
        params = self._params(sig)
        checked = protect is not None or fail_arg is not None
        caught = checked or otherwise is not None
        assert not caught or (reenters and not raw), name
        assert not (checked and otherwise is not None), name
        assert not checked or ret in self.answers, name
        assert not catches or (checked and ret == self.value), name
        assert fail_arg is None or fail_arg in [n for _, n in params], name
        protected = checked and not catches
        if body is None:
            assert not caught and before is None, name
        else:
            self._define(name, params, ret, body, before, otherwise,
                         protected, reenters)
        fn = self.extern(
            name if body is None else self.prefix + name,
            [T for _, _, T in self._c_params(params)],
            self._result(ret, protected)[1], reenters=reenters, gc=gc,
            raises=raises and not caught)
        if raw:
            return fn
        return self._caller(name, params, ret, fn, protect, fail_arg, checked,
                            caught)


def _c_name(T, names, mutable=False):
    if isinstance(T, lltype.Ptr) and isinstance(T.TO, lltype.FuncType):
        return '%s (*)(%s)' % (
            _c_name(T.TO.RESULT, names, True),
            ', '.join(_c_name(A, names, True) for A in T.TO.ARGS) or 'void')
    name = names[T]
    if mutable and name.startswith('const '):
        return name[len('const '):]
    return name


@not_rpython
def prototype(name, args, result, names):
    c_result = _c_name(result, names, result == rffi.VOIDP)
    return '%s(%s);' % (_named(c_result, name),
                        ', '.join(_c_name(A, names) for A in args) or 'void')


def c_names(value, VALUE):
    names = {lltype.Void: 'void', VALUE: value, rffi.INTP: 'int *',
             rffi.CArrayPtr(VALUE): 'const %s *' % value,
             rffi.CCHARPP: 'char **', rffi.VOIDPP: 'void **'}
    for table in (_NUMBERS, _POINTERS):
        for c_name, T in table.values():
            names[T] = c_name
    return names
