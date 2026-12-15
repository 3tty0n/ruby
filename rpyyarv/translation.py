"""RPyYARV target policy. Only the constants are read by translated code."""
from __future__ import absolute_import

DEFAULT_VIRTUAL_LITERALS = True
VIRTUAL_LITERALS = DEFAULT_VIRTUAL_LITERALS


def get_additional_config_options():
    from rpython.config.config import BoolOption, OptionDescription
    return OptionDescription('rpyyarv', 'RPyYARV translation options', [
        BoolOption('virtual_literals', 'Fuse non-escaping literals on traces',
                   default=DEFAULT_VIRTUAL_LITERALS, cmdline='--virtual-literals'),
    ])


def _target_parser(config):
    from rpython.config.config import to_optparse
    return to_optparse(config, useoptions=['rpyyarv.*'])


def print_help(config):
    _target_parser(config).print_help()


def configure(config, args):
    global VIRTUAL_LITERALS
    parser = _target_parser(config)
    _, extra = parser.parse_args(args)
    if extra:
        parser.error("unexpected target arguments: " + ' '.join(extra))
    VIRTUAL_LITERALS = config.rpyyarv.virtual_literals
