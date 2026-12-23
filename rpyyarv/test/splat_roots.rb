class << GC
  def compact
    return if $moving
    $moving = true
    verify_compaction_references(toward: :empty, expand_heap: true)
    $moving = false
  end
end

def churn = Array.new(6) { "x" * 200 }.size

def key(i) = "key-#{i}-" + "k" * 40

def val(i) = "val-#{i}-" + "v" * 40

def ok?(k, v, i) = k == key(i) && v == val(i)

FORMS = {
  "send" => ["def m@(i, k, v) = ok?(k, v, i)", "m@(i, *q)"],
  "send rest" => ["def m@(i, k, *r) = ok?(k, r[0], i)", "m@(i, *q)"],
  "send post" => ["def m@(i, *r, v) = ok?(r[0], v, i)", "m@(i, *q)"],
  "send keyword" => ["def m@(i, k, v, z:) = ok?(k, v, i) && z == 1", "m@(i, *q, z: 1)"],
  "send hash" => ["def m@(i, k, v, h) = ok?(k, v, i) && h[:z] == 1", "m@(i, *q, z: 1)"],
  "host" => ["", "(r = [i].push(*q); ok?(r[1], r[2], i))"],
  "lambda" => ["L@ = lambda { |i, k, v| ok?(k, v, i) }", "L@.call(i, *q)"],
  "yield" => ["def m@(i, q) = yield(i, *q)", "m@(i, q) { |j, *r, v| ok?(r[0], v, j) }"],
  "super" => ["class A@; def go(i, *r, v) = ok?(r[0], v, i); end; class B@ < A@; def go(i, q) = super(i, *q); end", "B@.new.go(i, q)"],
  "block rest" => ["def m@(q) = yield(q)", "m@(q) { |k, *r| ok?(k, r[0], i) }"],
  "block post" => ["def m@(q) = yield(q)", "m@(q) { |*r, v| ok?(r[0], v, i) }"],
  "block from host" => ["", "[q].each { |k, *r| break ok?(k, r[0], i) }"],
}

FORMS.each_with_index do |(name, (head, call)), f|
  bad = 0
  4.times do |c|
    eval <<~RUBY.gsub("@", "#{f}x#{c}")
      #{head}
      def run@
        bad = 0
        i = 0
        while i < 40
          churn
          q = [key(i), val(i)]
          bad += 1 unless #{call}
          i += 1
        end
        bad
      end
    RUBY
    bad += send("run#{f}x#{c}")
  end
  puts "#{name}: #{bad}"
end
