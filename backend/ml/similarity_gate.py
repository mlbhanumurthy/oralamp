"""ORALAMP image acceptance gate.

Place this file at backend/ml/similarity_gate.py. It needs the four files exported by the notebook
in backend/ml/weights/:

    hybrid_convnext_effv2_attention_BEST.keras
    hybrid_convnext_effv2_attention_threshold.json
    hybrid_convnext_effv2_attention_gate_reference.npy
    hybrid_convnext_effv2_attention_gate.json

Usage, with the hybrid model your inference code already loads:

    from ml.similarity_gate import SimilarityGate, preprocess_image_bytes

    gate = SimilarityGate.from_weights_dir(hybrid_model, WEIGHTS_DIR)
    batch = np.stack([preprocess_image_bytes(b, gate.image_size) for b in seven_image_bytes])
    check = gate.check(batch)
    if not check["accepted"]:
        # Return an error naming check["rejected_views"]; do NOT call the classifier.
        ...

Preprocessing must match training exactly: decode to RGB, keep pixel values 0-255 as float32,
tf.image.resize_with_pad (bilinear, antialias) to a square image. Do not rescale to 0-1; the model's
backbones apply their own preprocessing.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import tensorflow as tf

MODEL_KEY = "hybrid_convnext_effv2_attention"


def preprocess_image_bytes(image_bytes: bytes, image_size: int = 224) -> np.ndarray:
    """Same steps as decode_resize() in the training notebook."""
    image = tf.io.decode_image(image_bytes, channels=3, expand_animations=False)
    image = tf.cast(image, tf.float32)
    image = tf.image.resize_with_pad(image, image_size, image_size, method="bilinear", antialias=True)
    return image.numpy()


class SimilarityGate:
    def __init__(self, model, reference_embeddings: np.ndarray, config: dict):
        self.config = config
        self.threshold = float(config["threshold"])
        self.image_size = int(config.get("image_size", 224))
        self.required_views = int(config.get("required_views", 7))
        self.reference = np.asarray(reference_embeddings, dtype=np.float32)
        layer_names = config["feature_layers"]
        self.extractor = tf.keras.Model(
            model.input,
            [model.get_layer(name).output for name in layer_names],
            name="oralamp_gate_extractor",
        )

    @classmethod
    def from_weights_dir(cls, model, weights_dir):
        weights_dir = Path(weights_dir)
        config_path = Path(os.environ.get("HYBRID_GATE_CONFIG", weights_dir / f"{MODEL_KEY}_gate.json"))
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        reference_path = config_path.parent / config["reference_file"]
        if not reference_path.exists():
            raise FileNotFoundError(f"Gate reference embeddings not found: {reference_path}")
        if config.get("model_name") and config["model_name"] != model.name:
            raise ValueError(
                f"Gate was calibrated for model '{config['model_name']}', but the loaded model is '{model.name}'."
            )
        return cls(model, np.load(reference_path), config)

    def embed(self, images: np.ndarray) -> np.ndarray:
        parts = self.extractor.predict(np.asarray(images, dtype=np.float32), verbose=0)
        if not isinstance(parts, (list, tuple)):
            parts = [parts]
        normed = []
        for p in parts:
            p = np.asarray(p, dtype=np.float32)
            normed.append(p / np.maximum(np.linalg.norm(p, axis=1, keepdims=True), 1e-12))
        joined = np.concatenate(normed, axis=1)
        return joined / np.maximum(np.linalg.norm(joined, axis=1, keepdims=True), 1e-12)

    def similarities(self, images: np.ndarray) -> np.ndarray:
        return (self.embed(images) @ self.reference.T).max(axis=1)

    def check(self, images: np.ndarray) -> dict:
        """images: (N, size, size, 3) float32, 0-255, preprocessed with preprocess_image_bytes."""
        sims = self.similarities(images)
        views = [
            {"view": i + 1, "similarity": float(s), "accepted": bool(s >= self.threshold)}
            for i, s in enumerate(sims)
        ]
        rejected = [v["view"] for v in views if not v["accepted"]]
        return {
            "accepted": not rejected,
            "rejected_views": rejected,
            "threshold": self.threshold,
            "views": views,
        }
