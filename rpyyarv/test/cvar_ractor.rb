Warning[:experimental] = false
# A class variable read cached on the main Ractor, then from another Ractor:
# CRuby refuses it there whatever the value.
class RC
  @@n = 7
  def self.n = @@n
end
r = []
300.times { r << RC.n }
p r.uniq
x = Ractor.new do
  begin
    RC.n
  rescue Ractor::IsolationError => e
    e.class
  end
end
p x.value
p RC.n
