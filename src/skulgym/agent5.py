"""V5 trained and frozen policies consume the 80-value Twin observation."""
from .agent41 import SkulAgent41


class SkulAgent5(SkulAgent41):
    """The task handles ID order. The actor produces movement and combat only."""
