class Word
  attr_reader :text

  def initialize(i) = @text = "word-#{i}-" + "w" * 40

  def <=>(other)
    Fiber.yield if Fiber.current != $main
    text <=> other.text
  end
end

$main = Fiber.current

def move
  GC.verify_compaction_references(toward: :empty, expand_heap: true)
  Array.new(6) { "x" * 200 }.size
end

def pick(i) = [Word.new(i), Word.new(i + 1)].max

def spread(q) = [].push(*q, [Word.new(q.size), Word.new(1)].min).size

def run(n)
  bad = 0
  i = 0
  while i < n
    w = pick(i)
    bad += 1 unless w.text == [Word.new(i).text, Word.new(i + 1).text].max
    bad += 1 unless spread([i, i.to_s * 30]) == 3
    i += 1
  end
  bad
end

run(200)
fibers = Array.new(4) { Fiber.new { run(60) } }
results = []
until fibers.empty?
  fibers.reject! do |f|
    v = f.resume
    results << v unless f.alive?
    !f.alive?
  end
  move
end
p results
