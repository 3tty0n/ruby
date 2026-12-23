from __future__ import print_function

import json
import sys

from rpython.rlib.hoststubs import HostFunctions

from rpyyarv import host_effects


def record():
    entries = {}
    declare = HostFunctions.__call__

    def recorded(self, name, args, result, random_effects_on_gcobjs=True,
                 host_collects=True, raises=True, definition=None):
        effect = host_effects.classify(random_effects_on_gcobjs,
                                       host_collects)
        entries[name] = {'class': host_effects.NAMES[effect],
                         'raises': bool(raises)}
        return declare(self, name, args, result, random_effects_on_gcobjs,
                       host_collects, raises, definition)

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
