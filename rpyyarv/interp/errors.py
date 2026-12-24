from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv.error import RubyException
from rpyyarv.host import arrays
from rpyyarv.interp.builtins import has_place
from rpyyarv.rlib import dont_look_inside


def _frame_line(f, path, line, entry):
    owner = 0
    base = ''
    if entry is not None and entry.w_iseq is not None:
        owner = entry.owner
        base = entry.w_iseq.name
    return boot.frame_line(path, line, f.w_iseq.name, owner, base)


@dont_look_inside
def guest_error(exc, name, callee=None):
    lines = arrays.new([])
    frames = gcroots.frames()
    if callee is not None:
        frames.insert(0, callee)
    owned = []
    for f in frames:
        w_iseq = f.w_iseq
        if not has_place(w_iseq):
            if f.defining_frame is None:
                owned.append(f)
            continue
        entering = f is callee
        line = w_iseq.line_for(w_iseq.DEFINITION if entering else f.pc)
        owned.append(f)
        for shown in owned:
            entry = shown.entry
            if entering and f.defining_frame is not None:
                entry = None
            arrays.append(lines, _frame_line(shown, w_iseq.path, line, entry))
        owned = []
    boot.set_backtrace(exc, lines)
    return RubyException(exc, name)
