"""Pick a personalized machine for a concept. Free and offline: see library.py."""
from . import library, machine


def pick(item, theme=""):
    """A shuffled, validated spec for this concept, or None when the concept has no machine yet."""
    spec = library.get(item.id, theme)
    return machine.prepare(spec) if spec else None
