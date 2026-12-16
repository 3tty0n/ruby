require_relative "fcallproc_use"
class KH
  def call_hidden(pr)
    hidden(&pr)
  end
end
k = KH.new
p k.call_hidden(k.make_proc)
