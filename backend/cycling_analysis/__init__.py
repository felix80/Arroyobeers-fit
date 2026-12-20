"""Offline athlete analysis, using the unchanged phase 4 metrics."""
from .analysis import analyze, VERSION
from cycling_engine import InputError
__all__=["analyze","VERSION","InputError"]
