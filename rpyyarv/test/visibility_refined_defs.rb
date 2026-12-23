class Plate
  def show = :plain
  private def cover = :plain_cover
  protected def guard = :plain_guard
end

module Shown
  refine Plate do
    def show = :refined
    def cover = :refined_cover
    private def inner = :inner
    protected def fence = :fence
  end
  refine Array do
    private def second = self[1]
    def third = self[2]
  end
end
