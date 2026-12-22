require_relative 'weak_class_yield_def'
using Lists

class Tagged
  def tag; :new; end
end

def older
  o = Tagged.new
  def o.tag; :old; end
  o
end

def newer
  o = Tagged.new
  def o.other; end
  o
end

def use(o)
  o.tag
end

def fill(n)
  olds = Array.new(n) { older }
  olds.each { |o| use(o) }
  olds.each { |o| use(o) }
  olds.clear
  nil
end

def chain(tmpl, n)
  copies = ([tmpl] * n).lazy.map(&:clone.to_proc).each_slice(n)
  GC.to_enum(:start) + copies
end

def by_block(tmpl, at)
  got = nil
  chain(tmpl, 4000).each { |list| got = use(list[at]) if list }
  got
end

def by_refined_send(tmpl, at)
  use(chain(tmpl, 4000).listed[-1][at])
end

class Runner
  def run(at)
    list = yield
    use(list[-1][at])
  end
end

RUN = Runner.instance_method(:run)

def by_yield(tmpl, at)
  RUN.bind_call(Runner.new, at, &chain(tmpl, 4000).method(:to_a))
end

def report(name)
  total = Hash.new(0)
  tmpl = newer
  use(tmpl)
  30.times do |k|
    fill(1000)
    total[yield(tmpl, (k * 131) % 800)] += 1
  end
  p [name, total]
end

report(:block) { |tmpl, at| by_block(tmpl, at) }
report(:refined_send) { |tmpl, at| by_refined_send(tmpl, at) }
report(:yield) { |tmpl, at| by_yield(tmpl, at) }
