"""Pagination — off-by-one bug: last item dropped."""
def paginate(items: list, page: int, size: int) -> list:
    start = (page - 1) * size
    end = page * size - 1   # BUG: should be `page * size`
    return items[start:end]
