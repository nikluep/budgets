"""budget_review — the interactive review GUI (tkinter).

model.py has no tkinter dependency and is unit-tested directly; view.py and
app.py do and aren't imported here to keep that boundary visible — import
them explicitly (`from budget_review.model import ReviewSession`, etc.)
rather than via this package's namespace.
"""