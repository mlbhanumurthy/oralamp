"""Hybrid ConvNeXt-EfficientNetV2 Cross-Attention inference with the image acceptance gate.

Inference is available only when all four exported files exist and load correctly. There is no
fallback, mock or substitute prediction: if anything is missing the API reports the model as
unavailable.
"""
import importlib.util
import json
import os
import threading
from pathlib import Path

MODEL_KEY = "hybrid_convnext_effv2_attention"
EXPECTED_MODEL_NAME = "Hybrid_ConvNeXt_EfficientNetV2_Attention"


class InferenceEngine:
    def __init__(self, weights_dir):
        weights_dir = Path(weights_dir)
        self.checkpoint = Path(os.getenv("HYBRID_MODEL_CHECKPOINT", weights_dir / f"{MODEL_KEY}_BEST.keras"))
        self.threshold_file = Path(os.getenv("HYBRID_MODEL_THRESHOLD_FILE", weights_dir / f"{MODEL_KEY}_threshold.json"))
        self.gate_config = Path(os.getenv("HYBRID_GATE_CONFIG", weights_dir / f"{MODEL_KEY}_gate.json"))
        self.gate_reference = weights_dir / f"{MODEL_KEY}_gate_reference.npy"
        self._lock = threading.Lock()
        self._loaded = False
        self._load_error = None
        self.model = None
        self.gate = None
        self.classifier_threshold = None

    # ---------------------------------------------------------------- status
    def _missing(self):
        missing = []
        if importlib.util.find_spec("tensorflow") is None:
            missing.append("tensorflow (pip install -r requirements.txt)")
        for p in (self.checkpoint, self.threshold_file, self.gate_config, self.gate_reference):
            if not p.exists():
                missing.append(p.name)
        return missing

    def status(self):
        missing = self._missing()
        if missing:
            return {"available": False, "reason": "missing_files", "missing": missing}
        if self._load_error:
            return {"available": False, "reason": "load_failed", "detail": self._load_error}
        return {
            "available": True,
            "loaded": self._loaded,
            "model": EXPECTED_MODEL_NAME,
            "classifier_threshold": self.classifier_threshold,
            "gate_threshold": self.gate.threshold if self.gate else None,
        }

    # ---------------------------------------------------------------- loading
    def _ensure_loaded(self):
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            missing = self._missing()
            if missing:
                raise ModelUnavailable({"reason": "missing_files", "missing": missing})
            try:
                import keras

                from ml.layers import CUSTOM_OBJECTS
                from ml.similarity_gate import SimilarityGate

                model = keras.models.load_model(str(self.checkpoint), custom_objects=CUSTOM_OBJECTS, compile=False)
                if model.name != EXPECTED_MODEL_NAME:
                    raise ValueError(f"checkpoint holds '{model.name}', expected '{EXPECTED_MODEL_NAME}'")

                with open(self.threshold_file, "r", encoding="utf-8") as f:
                    thr = json.load(f)
                threshold = float(thr["threshold"])
                if not 0.0 < threshold < 1.0:
                    raise ValueError("classifier threshold must be between 0 and 1")
                if thr.get("model_name") != EXPECTED_MODEL_NAME:
                    raise ValueError("threshold file does not identify the expected model")
                if int(thr.get("parameters", -1)) != int(model.count_params()):
                    raise ValueError("threshold file was produced for a different model (parameter count differs)")
                if thr.get("class_mapping") != {"Cancer": 1, "Non-Cancer": 0}:
                    raise ValueError("class mapping must be Cancer=1, Non-Cancer=0")

                gate = SimilarityGate.from_weights_dir(model, self.gate_config.parent)
                if not thr.get("dataset_id") or gate.config.get("dataset_id") != thr["dataset_id"]:
                    raise ValueError("classifier threshold and image gate must use the same dataset")
                self.model, self.gate, self.classifier_threshold = model, gate, threshold
                self._loaded = True
                self._load_error = None
            except ModelUnavailable:
                raise
            except Exception as exc:  # report, never substitute
                self._load_error = f"{type(exc).__name__}: {exc}"
                raise ModelUnavailable({"reason": "load_failed", "detail": self._load_error}) from exc

    # ---------------------------------------------------------------- screening
    def screen(self, images_bytes):
        """images_bytes: list of raw image bytes, in VIEW order.

        Returns {"accepted": False, "rejected": [index...], "similarities": [...]} if any view fails the
        gate, otherwise {"accepted": True, "similarities", "scores", "flags", thresholds, model_name}.
        """
        self._ensure_loaded()
        import numpy as np

        from ml.similarity_gate import preprocess_image_bytes

        batch = np.stack([preprocess_image_bytes(b, self.gate.image_size) for b in images_bytes]).astype("float32")
        with self._lock:
            check = self.gate.check(batch)
            similarities = [v["similarity"] for v in check["views"]]
            if not check["accepted"]:
                return {
                    "accepted": False,
                    "rejected": [v - 1 for v in check["rejected_views"]],
                    "similarities": similarities,
                    "gate_threshold": self.gate.threshold,
                }
            scores = self.model.predict(batch, verbose=0).reshape(-1).astype(float).tolist()
        return {
            "accepted": True,
            "similarities": similarities,
            "scores": scores,
            "flags": [s >= self.classifier_threshold for s in scores],
            "classifier_threshold": self.classifier_threshold,
            "gate_threshold": self.gate.threshold,
            "model_name": EXPECTED_MODEL_NAME,
        }


class ModelUnavailable(Exception):
    def __init__(self, info):
        super().__init__(info.get("reason"))
        self.info = info


def get_engine(app):
    engine = app.config.get("INFERENCE_ENGINE")
    if engine is None:
        engine = app.extensions.get("oralamp_engine")
        if engine is None:
            engine = InferenceEngine(app.config["WEIGHTS_DIR"])
            app.extensions["oralamp_engine"] = engine
    return engine
