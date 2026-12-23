import json
import os
import sys

from callgraph import EXTERNAL, RAISE, UNKNOWN, CallGraph
from ir import Module

HERE = os.path.dirname(os.path.abspath(__file__))
CONTRADICTS = {
    'leaf': ('collect', 'guest', RAISE, 'invalidate'),
    'unmarked': ('guest', RAISE, 'invalidate'),
    'marked': ('guest', RAISE, 'invalidate'),
}


def contradictions(entry, effects):
    if entry['class'] == 'reentrant':
        against = (RAISE,)
    else:
        against = CONTRADICTS[entry['class']]
    return [e for e in against if e in effects]


def drop_waived(graph, waivers):
    return [w for w in waivers
            if not graph.drop_edge(w['caller'], w['callee'])]


def bind_native(graph, methods, targets):
    unbound = []
    for i, (owner, name) in enumerate(methods):
        entry = 'rpyyarv_native_%d' % i
        if not graph.unknown.get(entry):
            continue
        target = targets.get('%s#%s' % (owner, name))
        if target in graph.edges:
            graph.bind(entry, [target])
        else:
            unbound.append('%s (%s#%s)' % (entry, owner, name))
    return unbound


def survey(graph, declared, facts):
    unbound = bind_native(graph, declared['native'], facts['native_methods'])
    unused = drop_waived(graph, facts['waivers'])
    found, blind, bodyless = [], [], []
    for name, entry in sorted(declared['entries'].items()):
        if name not in graph.edges:
            bodyless.append(name)
            continue
        effects = graph.effects(name, facts['sinks'], facts['stops'],
                                set(facts['harmless_externals']))
        against = contradictions(entry, effects)
        if against:
            found.append((name, entry, [(e, effects[e]) for e in against]))
        elif UNKNOWN in effects or EXTERNAL in effects:
            blind.append(name)
    return found, blind, bodyless, unbound, unused


def show(result, total):
    found, blind, bodyless, unbound, unused = result
    for name, entry, against in found:
        print('candidate %s, declared %s%s' % (
            name, entry['class'],
            '' if entry['raises'] else ' and raises=False'))
        for effect, path in against:
            print('    %s: %s' % (effect, ' > '.join(path)))
    for title, names in (
            ('no contradiction, but a call it cannot follow', blind),
            ('no body in the IR', bodyless),
            ('native method without a known target', unbound),
            ('waiver that matches nothing',
             ['%s > %s' % (w['caller'], w['callee']) for w in unused])):
        if names:
            print('%s (%d): %s' % (title, len(names), ', '.join(names)))
    print('%d candidates among %d entries. A candidate is a path to read, not '
          'a fault, and an entry that is not listed is not proved.'
          % (len(found), total))


def main(ir, declarations):
    sys.setrecursionlimit(100000)
    with open(os.path.join(HERE, 'cruby.json')) as f:
        facts = json.load(f)
    with open(declarations) as f:
        declared = json.load(f)
    show(survey(CallGraph(Module(ir)), declared, facts),
         len(declared['entries']))


if __name__ == '__main__':
    main(*sys.argv[1:])
