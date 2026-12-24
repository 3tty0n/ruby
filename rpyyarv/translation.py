from __future__ import absolute_import

TRACE_REQUIRES = True


def get_additional_config_options():
    from rpython.config.config import BoolOption, OptionDescription
    return OptionDescription('rpyyarv', 'RPyYARV translation options', [
        BoolOption('trace_requires', 'Intercept required libraries in RPyYARV',
                   default=True, cmdline='--trace-requires'),
    ])


def _target_parser(config):
    from rpython.config.config import to_optparse
    return to_optparse(config, useoptions=['rpyyarv.*'])


def print_help(config):
    _target_parser(config).print_help()


def configure(config, args):
    global TRACE_REQUIRES
    parser = _target_parser(config)
    _, extra = parser.parse_args(args)
    if extra:
        parser.error("unexpected target arguments: " + ' '.join(extra))
    TRACE_REQUIRES = config.rpyyarv.trace_requires
