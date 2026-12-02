"""BharatGov Intelligence research prototype."""
import os

# The encoder/NLI models are PyTorch; stop `transformers` importing TensorFlow/Keras (slow startup).
os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("TRANSFORMERS_NO_TF", "1")
os.environ.setdefault("USE_TORCH", "1")
