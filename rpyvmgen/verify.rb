require 'pathname'

require_relative 'host'
$LOAD_PATH.unshift((TOP + 'tool').to_s)
require 'ruby_vm/models/instructions'

MAP = HERE + 'rpyyarv' + 'yarv_map.py'
GENERATED = HOST_DIR + 'insns.py'

$problems = []
def problem(msg)
  $problems << msg
end

def bare
  @bare ||= RubyVM::Instructions.select { |i| i.class.name =~ /BareInstruction/ }
end

def unified
  @unified ||= RubyVM::Instructions.select { |i| i.class.name =~ /OperandsUnification/ }
end

def parse_map
  src = MAP.read
  emit = {}
  body = src[/^EMIT\s*=\s*\{(.*?)^\}/m, 1] or return nil
  body.scan(/'([^']+)':\s*\[([^\]]*)\]/) do |name, positions|
    emit[name] = positions.scan(/-?\d+/).map(&:to_i)
  end
  set = ->(name) {
    b = src[/^#{name}\s*=\s*frozenset\(\[(.*?)\]\)/m, 1]
    b ? b.scan(/'([^']+)'/).flatten : []
  }
  {
    emit: emit,
    supported: set.('SUPPORTED_OPERAND_TYPES'),
    discarded: set.('DISCARDED_OPERAND_TYPES'),
  }
end

map = parse_map
if map.nil? || map[:emit].empty?
  abort "verify: could not parse EMIT out of #{MAP}"
end

known = bare.map { |i| canon(i.name) }
specialized = unified.map(&:name)
transformable = map[:supported] + map[:discarded]

map[:emit].each do |name, positions|
  unless known.include?(name)
    if specialized.include?(name)
      problem "#{name}: specialized variant in EMIT; implement the base " \
              "instruction and normalize via insns.SPEC_BASE"
    else
      problem "#{name}: not an instruction in insns.def (renamed or removed?)"
    end
    next
  end

  insn = bare.find { |i| canon(i.name) == name }

  insn.operands.each do |o|
    next if transformable.include?(o[:type])
    problem "#{name}: operand type #{o[:type]} is neither supported nor " \
            "discarded in yarv_map.py"
  end

  positions.each do |p|
    next if p >= 0 && p < insn.operands.size
    problem "#{name}: EMIT position #{p} is out of range; the instruction " \
            "has #{insn.operands.size} operand(s)"
  end
  if positions.uniq.size != positions.size
    problem "#{name}: EMIT repeats an operand position"
  end
end

if GENERATED.exist?
  gen = GENERATED.read
  if (n = gen[/^INSTRUCTION_COUNT = (\d+)/, 1]&.to_i) && n != bare.size
    problem "insns.py has INSTRUCTION_COUNT=#{n} but insns.def now has " \
            "#{bare.size}; regenerate"
  end
  ver = (TOP + 'include/ruby/version.h').read
  cur = %w[MAJOR MINOR TEENY]
        .map { |k| ver[/define RUBY_API_VERSION_#{k}\s+(\d+)/, 1] }.join('.')
  if (g = gen[/^RUBY_API_VERSION = '([^']+)'/, 1]) && g != cur
    problem "insns.py was generated for ruby #{g} but the tree is #{cur}; " \
            "regenerate"
  end
else
  problem "#{GENERATED.relative_path_from(HERE)} missing; run `make -C rpyyarv host`"
end

covered = map[:emit].keys.count { |n| known.include?(n) }
puts "implemented #{covered}/#{bare.size} instructions defined in insns.def"

if $problems.empty?
  puts 'verify: ok'
  exit 0
else
  $problems.each { |p| puts "NG: #{p}" }
  puts "verify: #{$problems.size} problem(s)"
  exit 1
end
