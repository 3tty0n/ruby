import collections
import re

CALLEE = re.compile(r'(@"?[\w.$-]+"?|%[\w.$-]+)\(')
FUNCTION = re.compile(r'(@"?[\w.$-]+"?)')
CALLS = ('call', 'tail', 'musttail', 'notail')
CASTS = ('inttoptr', 'ptrtoint', 'bitcast', 'freeze', 'addrspacecast')
SETJMP = ('@llvm.eh.sjlj.setjmp', '@_setjmp', '@setjmp')
SIZES = {'ptr': 8, 'i64': 8, 'double': 8, 'i32': 4, 'float': 4, 'i16': 2,
         'i8': 1, 'i1': 1}


def base_name(name):
    return re.sub(r'\.\d+$', '', name)


def split_top(text):
    parts, depth, current, quoted = [], 0, '', False
    for ch in text:
        if ch == '"':
            quoted = not quoted
        if not quoted:
            if ch in '([{<':
                depth += 1
            elif ch in ')]}>':
                depth -= 1
            elif ch == ',' and depth == 0:
                parts.append(current.strip())
                current = ''
                continue
        current += ch
    if current.strip():
        parts.append(current.strip())
    return parts


def closing(text, start):
    depth, quoted = 0, False
    for i in range(start, len(text)):
        ch = text[i]
        if ch == '"':
            quoted = not quoted
        if quoted:
            continue
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 0:
                return i
    return len(text)


def operand(text):
    m = FUNCTION.search(text)
    if m:
        return 'expr:' + text if 'getelementptr' in text else m.group(1)
    words = text.split()
    return words[-1] if words else ''


def split_type(text):
    text = text.strip()
    if text[0] in '[{<':
        depth = 0
        for i, ch in enumerate(text):
            if ch in '[{<(':
                depth += 1
            elif ch in ']}>)':
                depth -= 1
                if depth == 0:
                    return text[:i + 1], text[i + 1:].strip()
    kind, _, rest = text.partition(' ')
    return kind, rest


def _tbaa(text):
    m = re.search(r'!tbaa !(\d+)', text)
    return int(m.group(1)) if m else None


def _unqualified(text, op):
    return re.match(r'%s (?:atomic )?(?:volatile )?(.*)' % op, text).group(1)


Call = collections.namedtuple('Call', 'callee args sig')
Store = collections.namedtuple('Store', 'kind value place tbaa')


class Function(object):
    def __init__(self, name, sig, params):
        self.name = name
        self.sig = sig
        self.params = params
        self.defs = {}
        self.calls = []
        self.stores = []
        self.setjmp = False


class Module(object):
    def __init__(self, path):
        self.functions = {}
        self.types = {}
        self.meta = {}
        self.globals = {}
        self.declared = set()
        self._tags = {}
        self._sizes = {}
        with open(path) as lines:
            self._read(lines)

    def _read(self, lines):
        current = None
        for line in lines:
            if current is not None:
                if line.startswith('}'):
                    current = None
                else:
                    self._instruction(current, line.strip())
            elif line.startswith('define '):
                current = self._define(line)
            elif line.startswith('declare '):
                self.declared.add(CALLEE.search(line).group(1)[1:])
            elif line.startswith('%'):
                m = re.match(r'(%\S+|%"[^"]*") = type (.*)', line)
                if m:
                    self.types[m.group(1)] = m.group(2)
            elif line.startswith('!'):
                m = re.match(r'!(\d+) = (?:distinct )?!\{(.*)\}', line)
                if m:
                    self.meta[int(m.group(1))] = m.group(2)
            elif line.startswith('@'):
                m = re.match(r'@("?[\w.$-]+"?) = .*?\b(?:global|constant) '
                             r'(.*)', line)
                if m and 'ptr @' in m.group(2):
                    self.globals[m.group(1)] = m.group(2)

    def _define(self, line):
        m = CALLEE.search(line)
        kinds, params = [], []
        for p in split_top(line[m.end():closing(line, m.end() - 1)]):
            words = p.split()
            kinds.append(words[0])
            if p != '...':
                params.append(words[-1] if words[-1].startswith('%')
                              else None)
        result = line[:m.start()].split()[-1]
        f = Function(m.group(1)[1:], (result, tuple(kinds)), params)
        self.functions[f.name] = f
        return f

    def _instruction(self, f, text):
        if not text or text[0] == ';':
            return
        name = None
        m = re.match(r'(%[\w.$-]+) = (.*)', text)
        if m:
            name, text = m.groups()
        op = text.split(' ', 1)[0]
        if op in CALLS:
            self._call(f, name, text)
        elif op == 'store':
            value, place = split_top(_unqualified(text, op))[:2]
            f.stores.append(Store(value.split()[0], operand(value),
                                  operand(place), _tbaa(text)))
        elif name is not None:
            f.defs[name] = self._definition(op, text)

    def _call(self, f, name, text):
        m = CALLEE.search(text)
        if not m or ' asm ' in text.split('(')[0]:
            if name:
                f.defs[name] = ('asm',)
            return
        args = split_top(text[m.end():closing(text, m.end() - 1)])
        before = text[:m.start()]
        variadic = re.search(r'(\S+) \(([^()]*)\) $', before)
        result = variadic.group(1) if variadic else before.split()[-1]
        callee = m.group(1)
        f.calls.append(Call(callee, [operand(a) for a in args],
                            (result, tuple(a.split()[0] for a in args))))
        if callee in SETJMP:
            f.setjmp = True
        if name:
            f.defs[name] = ('call', callee)

    def _definition(self, op, text):
        if op == 'load':
            parts = split_top(_unqualified(text, op))
            return 'load', operand(parts[1]), _tbaa(text)
        if op == 'getelementptr':
            m = re.match(r'getelementptr (?:inbounds )?(.*)', text)
            parts = split_top(m.group(1))
            return ('gep', parts[0], operand(parts[1]),
                    [operand(p) for p in parts[2:]])
        if op == 'phi':
            return 'any', [split_top(p)[0]
                           for p in re.findall(r'\[ (.*?) \]', text)]
        if op == 'select':
            parts = split_top(text[len('select '):])
            return 'any', [operand(parts[1]), operand(parts[2])]
        if op in CASTS:
            return 'any', [re.match(r'\w+ \S+ (\S+)', text).group(1)]
        return (op,)

    def tag(self, index):
        if index is None:
            return None
        if index not in self._tags:
            self._tags[index] = self._read_tag(index)
        return self._tags[index]

    def _read_tag(self, index):
        parts = [p.strip() for p in self.meta[index].split(',')]
        if len(parts) < 3 or parts[0] == parts[1]:
            return None
        m = re.match(r'!"([^"]+)"', self.meta[int(parts[0][1:])])
        return (m.group(1), int(parts[2].split()[-1])) if m else None

    def layout(self, kind):
        kind = kind.strip()
        if kind not in self._sizes:
            self._sizes[kind] = self._measure(kind)
        return self._sizes[kind]

    def _measure(self, kind):
        if kind in SIZES:
            return SIZES[kind], SIZES[kind], [(0, kind)]
        if kind.startswith('%'):
            body = self.types.get(kind)
            if body is None or body == 'opaque':
                return 0, 1, []
            return self.layout(body)
        if kind.startswith('['):
            m = re.match(r'\[(\d+) x (.*)\]$', kind)
            count, item = int(m.group(1)), m.group(2)
            size, align, _ = self.layout(item)
            return count * size, align, [(i * size, item)
                                         for i in range(min(count, 4096))]
        if kind.startswith(('{', '<{')):
            packed = kind.startswith('<')
            offset, widest, fields = 0, 1, []
            for item in split_top(kind[2:-2] if packed else kind[1:-1]):
                size, align, _ = self.layout(item)
                align = 1 if packed else align
                offset = _round_up(offset, align)
                fields.append((offset, item))
                offset += size
                widest = max(widest, align)
            return _round_up(offset, widest), widest, fields
        m = re.match(r'i(\d+)$', kind)
        size = max(1, int(m.group(1)) // 8) if m else 8
        return size, min(size, 16), [(0, kind)]


def _round_up(n, unit):
    return (n + unit - 1) // unit * unit
