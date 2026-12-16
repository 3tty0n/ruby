import collections
import re
import sys


def origins(lines):
    guards = {}
    raw = set()
    location = '?'
    guard = re.compile(r'\b(guard_\w+)\((\w+).*?<Guard(0x[0-9a-f]+)>')
    load = re.compile(r'\b(i\d+) = getarrayitem_raw_i\(i\d+, 1,')
    for line in lines:
        if line.startswith('# '):
            raw.clear()
            location = '?'
            if line.startswith('# bridge out of Guard '):
                key = line.split()[5]
                yield guards.get(key, ('unknown', '?'))
        elif line.startswith('debug_merge_point('):
            location = line.rstrip().rsplit(' ', 1)[-1].rstrip("'\")")
        elif 'getarrayitem_raw_i(' in line:
            match = load.search(line)
            if match:
                raw.add(match[1])
        elif '<Guard' in line:
            match = guard.search(line)
            if match:
                kind, arg, key = match.groups()
                if kind == 'guard_value' and arg in raw:
                    kind = 'guard_value_word1'
                guards[key] = (kind, location)


if __name__ == '__main__':
    with open(sys.argv[1], errors='replace') as log:
        counts = collections.Counter(origins(log))
    print('bridges', sum(counts.values()))
    for (kind, location), count in counts.most_common(20):
        print(count, kind, location)
