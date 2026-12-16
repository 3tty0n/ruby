# A block invocation's arguments stay rooted until its frame is pushed
# (call_block in interp/blocks.py). Each argument here is a fresh Range that
# only the invocation holds, and the callee allocates before it runs: the &b
# Proc, or the rest Array once a leading parameter is bound. Under
# RUBY_GC_MALLOC_LIMIT (make gccheck) the churn in each body makes those
# allocations collect.

N = 20000
R = -2**40

def churn = (a = []; 20.times { a << "x" * 200 }; a.size)

def run(name)
  bad = 0
  N.times { bad += 1 unless yield == R }
  puts "#{name} #{bad}"
end

lam = lambda { |r, &b| churn; r.begin }
run("lambda &b") { lam.call(R..-R) { } }

pr = proc { |r, &b| churn; r.begin }
run("proc &b") { pr.call(R..-R) { } }

def pass_on(&b) = b.call(R..-R) { }
run("block param &b") { pass_on { |r, &b| churn; r.begin } }

rest = lambda { |*r, &b| churn; r[0].begin + b.call }
run("lambda *r &b") { rest.call(R..-R) { 0 } }

def two = yield(R..-R, R..-R)
run("yield q, *r") { two { |q, *r| churn; q.begin + r[0].begin - R } }

o = Object.new
run("instance_exec q, *r") do
  o.instance_exec(R..-R, R..-R) { |q, *r| churn; q.begin + r[0].begin - R }
end

class Holder
  define_method(:m) { |q, *r, &b| churn; q.begin + r[0].begin - R }
end
h = Holder.new
run("define_method q, *r &b") { h.m(R..-R, R..-R) { } }
