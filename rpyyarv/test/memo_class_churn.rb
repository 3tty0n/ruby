module Tagged
  def tag = :tagged
end

class Root
  def tag = :root
  def answer(n) = n
end

def make_classes(n, salt)
  Array.new(n) do |i|
    c = Class.new(Root)
    c.class_eval("def answer(n) = n * #{i + 1} + #{salt}") if i.odd?
    c
  end
end

def convert_key(key)
  key.kind_of?(Symbol) ? key.name : key
end

def keys_of(syms)
  n = 0
  syms.each { |k| n += convert_key(k).size }
  n
end

def renew(classes)
  classes.map { |c| c.new }
end

def run(objs)
  s = 0
  t = 0
  k = 0
  objs.each do |o|
    s += o.answer(3)
    s += o.send(:answer, 1)
    t += 1 if o.respond_to?(:extra)
    k += 1 if o.is_a?(Tagged)
    k += 2 if Tagged === o
    k += 4 if o.kind_of?(Root)
    t += o.class.name.nil? ? 1 : 0
    s += :answer.to_s.size
    s += o.tag == :tagged ? 7 : 1
  end
  [s, t, k]
end

totals = []
round = 0
while round < 12
  classes = make_classes(60, round)
  objs = classes.map(&:new)
  syms = %i[k00 k01 k02 k03 k04 k05 k06 k07 k08 k09 k10 k11 k12 k13 k14 k15 k16 k17 k18 k19 k20 k21 k22 k23 k24 k25 k26 k27 k28 k29 k30 k31 k32 k33 k34 k35 k36 k37 k38 k39 k40 k41 k42 k43 k44 k45 k46 k47 k48 k49 k50 k51 k52 k53 k54 k55 k56 k57 k58 k59].rotate(round)
  r = 0
  while r < 40
    objs = renew(classes)
    totals << keys_of(syms) if r % 13 == 0
    keys_of(syms)
    totals << run(objs) if r % 13 == 0
    run(objs)
    r += 1
  end
  classes[3].class_eval { def extra = 1 }
  classes[5].include(Tagged)
  classes[7].class_eval { remove_method :answer } if classes[7].instance_methods(false).include?(:answer)
  Root.class_eval { def answer(n) = n + 100 } if round == 6
  totals << run(objs)
  classes = nil
  objs = nil
  GC.start
  round += 1
end
totals.each { |x| p x }
