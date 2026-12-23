import collections
import re

from ir import base_name, split_top, split_type

RAISE = 'raise'
RAISE_CAUGHT = 'raise, caught'
UNKNOWN = 'unknown call'
EXTERNAL = 'external call'

Targets = collections.namedtuple('Targets', 'functions params open')
NOTHING = Targets(frozenset(), frozenset(), False)
OPEN = Targets(frozenset(), frozenset(), True)


def _union(targets):
    functions, params, is_open = set(), set(), False
    for t in targets:
        functions |= t.functions
        params |= t.params
        is_open = is_open or t.open
    return Targets(functions, params, is_open)


def _struct(kind):
    return re.sub(r'\.\d+$', '', kind[len('%struct.'):])


class CallGraph(object):
    def __init__(self, module):
        self.module = module
        self.taken = set()
        self.fields = collections.defaultdict(set)
        self.callers = collections.defaultdict(list)
        self.stored = collections.defaultdict(list)
        self.edges = {}
        self.caught_edges = collections.defaultdict(set)
        self.unknown = {}
        self._field_cache = {}
        self._read_globals()
        self._index()
        self._build()

    def _function(self, value):
        if value.startswith('@') and value[1:] in self.module.functions:
            return value[1:]
        return None

    def _read_globals(self):
        for name, text in self.module.globals.items():
            kind, rest = split_type(text)
            parts = split_top(rest)
            if not parts:
                continue
            self._read_initial(kind, parts[0], None, 0)
            f = self._function(parts[0])
            if kind == 'ptr' and f:
                self.fields[('@' + name, 0)].add(f)

    def _read_initial(self, kind, text, owner, offset):
        text = text.strip()
        if kind.startswith(('%struct.', '%union.', '{', '<{')):
            if not text.startswith(('{', '<{')):
                return
            inner = text[1:-1] if text[0] == '{' else text[2:-2]
            if owner is None and kind.startswith('%struct.'):
                owner, offset = _struct(kind), 0
            self._read_items(kind, inner, owner, offset)
        elif kind.startswith('['):
            if text.startswith('['):
                self._read_items(kind, text[1:-1], owner, offset)
        elif kind == 'ptr':
            f = self._function(text)
            if f:
                self.taken.add(f)
                self.fields[(owner, offset) if owner
                            else ('?array', 0)].add(f)

    def _read_items(self, kind, inner, owner, offset):
        fields = self.module.layout(kind)[2]
        for (at, _), item in zip(fields, split_top(inner)):
            item_kind, value = split_type(item)
            self._read_initial(item_kind, value, owner, offset + at)

    def _index(self):
        for f in self.module.functions.values():
            passed = [s.value for s in f.stores]
            for call in f.calls:
                passed += call.args
                if call.callee[0] == '@':
                    self.callers[call.callee[1:]].append((f, call))
            for d in f.defs.values():
                if d[0] == 'any':
                    passed += d[1]
            for value in passed:
                target = self._function(value)
                if target:
                    self.taken.add(target)
            for store in f.stores:
                if store.kind == 'ptr':
                    place = self.place(f, store.place, store.tbaa)
                    if place:
                        self.stored[place].append((f, store.value))

    def place(self, f, pointer, tbaa):
        tag = self.module.tag(tbaa)
        if tag:
            return tag
        if pointer.startswith('@'):
            return pointer, 0
        d = f.defs.get(pointer)
        if not d or d[0] != 'gep' or not d[1].startswith('%struct.') \
                or len(d[3]) < 2:
            return None
        kind, offset = d[1], 0
        for index in d[3][1:]:
            fields = self.module.layout(kind)[2]
            if kind.startswith('['):
                kind = fields[0][1] if fields else 'ptr'
                continue
            if not index.lstrip('-').isdigit():
                return None
            at, kind = fields[int(index)]
            offset += at
        return _struct(d[1]), offset

    def _field(self, place):
        found = self._field_cache.get(place)
        if found is None:
            found = [set(self.fields.get(place, ())), False]
            self._field_cache[place] = found
            for f, value in self.stored.get(place, ()):
                t = self._resolve(f, value, set())
                found[0] |= t.functions
                found[1] = found[1] or t.open
                for p in t.params:
                    given, is_open = self._passed(f.name, p, set())
                    found[0] |= given
                    found[1] = found[1] or is_open
        return found

    def _passed(self, name, param, seen):
        if (name, param) in seen:
            return set(), False
        seen.add((name, param))
        given, is_open = set(), name in self.taken
        for f, call in self.callers.get(name, ()):
            if param >= len(call.args):
                continue
            t = self._resolve(f, call.args[param], set())
            given |= t.functions
            is_open = is_open or t.open
            for p in t.params:
                more, more_open = self._passed(f.name, p, seen)
                given |= more
                is_open = is_open or more_open
        return given, is_open

    def _resolve(self, f, value, seen):
        if value in seen:
            return NOTHING
        seen.add(value)
        if value.startswith('@'):
            if value[1:] in self.module.functions:
                return Targets({value[1:]}, set(), False)
            return NOTHING if value[1:] in self.module.declared else OPEN
        if value in ('null', 'undef', 'poison') \
                or value.lstrip('-').isdigit():
            return NOTHING
        if value in f.params:
            return Targets(set(), {f.params.index(value)}, False)
        d = f.defs.get(value)
        if d is None:
            return OPEN
        if d[0] == 'any':
            return _union(self._resolve(f, v, seen) for v in d[1])
        if d[0] == 'load':
            return self._resolve_load(f, d, seen)
        return OPEN

    def _resolve_load(self, f, load, seen):
        _, pointer, tbaa = load
        place = self.place(f, pointer, tbaa)
        if place:
            functions, is_open = self._field(place)
            known = functions or place in self.stored
            return Targets(set(functions), set(), is_open or not known)
        if f.defs.get(pointer, ('',))[0] == 'alloca':
            return _union(self._resolve(f, s.value, seen)
                          for s in f.stores if s.place == pointer)
        return OPEN

    def _build(self):
        plain = collections.defaultdict(set)
        catching = collections.defaultdict(set)
        for f in self.module.functions.values():
            edges, unknown = set(), []
            for call in f.calls:
                if call.callee[0] == '@':
                    edges.add(call.callee[1:])
                    continue
                t = self._resolve(f, call.callee, set())
                edges |= t.functions
                (catching if f.setjmp else plain)[f.name] |= t.params
                if t.open:
                    unknown.append(self._describe(f, call.callee))
            self.edges[f.name] = edges
            self.unknown[f.name] = unknown
        self._spread(plain, self.edges, catching)
        self._spread(catching, self.caught_edges, catching)

    def _spread(self, table, edges, catching):
        work = [name for name in table if table[name]]
        while work:
            name = work.pop()
            for f, call in self.callers.get(name, ()):
                for param in list(table[name]):
                    if param >= len(call.args):
                        continue
                    t = self._resolve(f, call.args[param], set())
                    edges[f.name] |= t.functions
                    if t.open:
                        self.unknown[f.name].append(
                            '%s passed to %s' % (
                                self._describe(f, call.args[param]), name))
                    if f.setjmp and table is not catching:
                        continue
                    new = t.params - table[f.name]
                    if new:
                        table[f.name] |= new
                        work.append(f.name)

    def _describe(self, f, value):
        d = f.defs.get(value)
        if d is None:
            return value
        if d[0] == 'load':
            place = self.place(f, d[1], d[2])
            return 'field %s+%d' % place if place else 'a loaded pointer'
        return d[0]

    def bind(self, name, targets):
        self.edges[name] |= set(targets)
        self.unknown[name] = []

    def drop_edge(self, caller, callee):
        dropped = False
        for name in self.edges:
            if caller != '*' and base_name(name) != caller:
                continue
            for table in (self.edges, self.caught_edges):
                gone = {e for e in table.get(name, ())
                        if base_name(e) == callee}
                if gone:
                    table[name] -= gone
                    dropped = True
        return dropped

    def effects(self, root, sinks, stops, harmless):
        parent, found = {root: None}, {}

        def note(effect, name):
            if effect not in found:
                path = []
                while name is not None:
                    path.append(name)
                    name = parent[name]
                found[effect] = path[::-1]

        queue = collections.deque([(root, False)])
        seen = {(root, False)}
        while queue:
            name, caught = queue.popleft()
            plain = base_name(name)
            if plain in stops:
                continue
            if plain in sinks:
                for effect in sinks[plain]:
                    note(RAISE_CAUGHT if effect == RAISE and caught
                         else effect, name)
                continue
            f = self.module.functions.get(name)
            if f is None:
                if not name.startswith('llvm.') and name not in harmless:
                    note(EXTERNAL, name)
                continue
            if self.unknown[name]:
                note(UNKNOWN, name)
            inside = caught or f.setjmp
            steps = [(e, inside) for e in self.edges[name]]
            steps += [(e, True) for e in self.caught_edges.get(name, ())]
            for step in steps:
                parent.setdefault(step[0], name)
                if step not in seen:
                    seen.add(step)
                    queue.append(step)
        return found
