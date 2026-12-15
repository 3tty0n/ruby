# Refinements defined in their own file, as hexapdf's numeric_refinements.rb.
module NumRef
  refine Numeric do
    def x_min; -self; end
    def y_min; 0; end
    def y_max; self * 2; end
  end
end

class Box
  def initialize(y); @y = y; end
  def y_min; @y - 1; end
  def y_max; @y + 1; end
end

# A file that uses nothing: refinements must not leak into it.
def unrefined_y_min(v)
  v.y_min
rescue NoMethodError => e
  "NoMethodError #{e.name}"
end
