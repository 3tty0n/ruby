from __future__ import print_function

import json
import sys

from rpython.rlib.hoststubs import HostFunctions


def record():
    entries = {}
    declare = HostFunctions.__call__

    def recorded(self, name, args, result, **options):
        effect = 'reentrant' if options['random_effects_on_gcobjs'] else (
            'marked' if options['host_collects'] else 'leaf')
        entries[name] = {'class': effect,
                         'raises': bool(options.get('raises', True))}
        return declare(self, name, args, result, **options)

    HostFunctions.__call__ = recorded
    return entries


entries = record()
import rpyyarv.boot
import rpyyarv.host.arrays
import rpyyarv.host.objects
import rpyyarv.rubycall
from rpyyarv.boot import native

methods = [[owner, name] for owner, name, _, _ in native._entries]
json.dump({'entries': entries, 'native': methods}, sys.stdout, indent=1,
          sort_keys=True)
