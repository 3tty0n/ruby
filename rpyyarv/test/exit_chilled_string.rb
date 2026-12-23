module Warning
  def self.warn(message, category: nil)
    $strict ? raise(ArgumentError, message[/literal string/]) : nil
  end
end
Warning[:deprecated] = true

CASES = {
  append: -> { s = "Lit"; s << "x" },
  append_byte: -> { s = "Lit".b; s << 255; s.bytesize },
  downcase: -> { s = "Lit"; s.downcase! },
  upcase: -> { s = "Lit"; s.upcase! },
  initialize: -> { s = "Lit"; s.send(:initialize, "z"); s },
  symbol_name: -> { s = :Lit.to_s; s << "x" },
  frozen: -> { s = "Lit".freeze; s << "x" },
}

def attempt(body)
  body.call
rescue ArgumentError, FrozenError => e
  e.class
end

def append(s) = s << "x"
def downcase(s) = s.downcase!
def upcase(s) = s.upcase!

[false, true].each do |strict|
  $strict = strict
  CASES.each { |name, body| p [name, 300.times.map { attempt(body) }.uniq] }
  %i[append downcase upcase].each do |name|
    p [name, 300.times.map { attempt(-> { send(name, "Lit") }) }.uniq]
  end
end
