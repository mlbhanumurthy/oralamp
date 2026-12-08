"""Train the Hybrid ConvNeXt-EfficientNetV2 Cross-Attention classifier and calibrate the gate.

Same architecture, preprocessing, class mapping, threshold rule and gate calibration as
notebooks/oralcancer.ipynb.

    cd backend
    python -m ml.train_hybrid_classifier --dataset ../notebooks/dataset

The dataset folder must contain `Cancer` and `Non-Cancer` subfolders (any depth). Writes four files
to backend/ml/weights/ (or --out):
    hybrid_convnext_effv2_attention_BEST.keras
    hybrid_convnext_effv2_attention_threshold.json
    hybrid_convnext_effv2_attention_gate_reference.npy
    hybrid_convnext_effv2_attention_gate.json
"""
import argparse
import hashlib
import json
import random
from pathlib import Path

import numpy as np

IMG_SIZE = 224
BATCH_SIZE = 8
SEED = 42
CLASS_TO_INDEX = {"Cancer": 1, "Non-Cancer": 0}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
MODEL_KEY = "hybrid_convnext_effv2_attention"
CONFIG = dict(warmup_epochs=12, finetune_epochs=18, warmup_lr=3e-4, finetune_lr=5e-6, unfreeze_last=80)
GATE_FEATURE_LAYERS = ["convnext_gap", "effv2_gap"]
REQUIRED_VIEWS = 7
TARGET_SUBMISSION_FALSE_REJECT = 0.05


def norm_name(name):
    return "".join(ch for ch in name.lower() if ch.isalnum())


def find_class_dir(root, name):
    want = norm_name(name)
    hits = sorted((p for p in Path(root).rglob("*") if p.is_dir() and norm_name(p.name) == want),
                  key=lambda p: len(p.parts))
    if not hits:
        raise FileNotFoundError(f"Class folder '{name}' not found under {root}")
    return hits[0]


def collect(root):
    from PIL import Image

    records, seen = [], {}
    for cls, label in CLASS_TO_INDEX.items():
        for p in find_class_dir(root, cls).rglob("*"):
            if not (p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS):
                continue
            try:
                with Image.open(p) as img:
                    img.convert("RGB")
            except Exception:
                continue
            sha1 = hashlib.sha1(p.read_bytes()).hexdigest()
            records.append((str(p), label, sha1))
            seen.setdefault(sha1, set()).add(label)
    conflicting = {h for h, labs in seen.items() if len(labs) > 1}
    unique, used = [], set()
    for path, label, sha1 in records:
        if sha1 in conflicting or sha1 in used:
            continue
        used.add(sha1)
        unique.append((path, label, sha1))
    if len(unique) < 100:
        raise ValueError(f"Only {len(unique)} usable images; at least 100 are required.")
    return unique


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "weights"))
    args = ap.parse_args()

    import keras
    import tensorflow as tf
    from keras import Model, layers
    from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score
    from sklearn.model_selection import train_test_split

    from ml.layers import CrossAttentionFusion

    random.seed(SEED)
    np.random.seed(SEED)
    tf.random.set_seed(SEED)
    if tf.config.list_physical_devices("GPU"):
        keras.mixed_precision.set_global_policy("mixed_float16")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    data = collect(args.dataset)
    paths = np.array([d[0] for d in data])
    labels = np.array([d[1] for d in data])
    dataset_id = hashlib.sha1("|".join(sorted(d[2] for d in data)).encode()).hexdigest()[:12]
    print(f"Images: {len(data)} (Cancer {int(labels.sum())}, Non-Cancer {int((labels == 0).sum())})")

    tr_p, tmp_p, tr_y, tmp_y = train_test_split(paths, labels, test_size=0.2, stratify=labels, random_state=SEED)
    va_p, te_p, va_y, te_y = train_test_split(tmp_p, tmp_y, test_size=0.5, stratify=tmp_y, random_state=SEED)

    def decode_resize(path, label):
        image = tf.io.decode_image(tf.io.read_file(path), channels=3, expand_animations=False)
        image.set_shape([None, None, 3])
        image = tf.image.resize_with_pad(tf.cast(image, tf.float32), IMG_SIZE, IMG_SIZE,
                                         method="bilinear", antialias=True)
        return tf.ensure_shape(image, [IMG_SIZE, IMG_SIZE, 3]), tf.cast(label, tf.float32)

    def make_ds(p, y, training=False):
        ds = tf.data.Dataset.from_tensor_slices((p, y.astype(np.float32)))
        ds = ds.map(decode_resize, num_parallel_calls=tf.data.AUTOTUNE, deterministic=True).cache()
        if training:
            ds = ds.shuffle(len(p), seed=SEED, reshuffle_each_iteration=True)
        return ds.batch(BATCH_SIZE).prefetch(tf.data.AUTOTUNE)

    train_ds, val_ds, test_ds = make_ds(tr_p, tr_y, True), make_ds(va_p, va_y), make_ds(te_p, te_y)

    # ---- model (identical to the notebook's build_hybrid_gated) ----
    augment = keras.Sequential([
        layers.RandomFlip("horizontal_and_vertical", seed=SEED),
        layers.RandomRotation(0.08, fill_mode="reflect", seed=SEED),
        layers.RandomTranslation(0.06, 0.06, fill_mode="reflect", seed=SEED),
        layers.RandomZoom((-0.10, 0.10), (-0.10, 0.10), fill_mode="reflect", seed=SEED),
        layers.RandomContrast(0.12, seed=SEED),
        layers.RandomBrightness(0.08, value_range=(0.0, 255.0), seed=SEED),
    ], name="enhanced_training_augmentation")
    inputs = keras.Input((IMG_SIZE, IMG_SIZE, 3), name="image")
    x_aug = augment(inputs)
    convnext = keras.applications.ConvNeXtBase(include_top=False, weights="imagenet", input_shape=(IMG_SIZE, IMG_SIZE, 3))
    effv2 = keras.applications.EfficientNetV2S(include_top=False, weights="imagenet", input_shape=(IMG_SIZE, IMG_SIZE, 3))
    convnext.trainable = effv2.trainable = False
    fc = layers.GlobalAveragePooling2D(name="convnext_gap")(convnext(x_aug, training=False))
    fe = layers.GlobalAveragePooling2D(name="effv2_gap")(effv2(x_aug, training=False))
    pc = layers.Dense(256, activation="gelu", kernel_regularizer=keras.regularizers.l2(1e-5))(fc)
    pe = layers.Dense(256, activation="gelu", kernel_regularizer=keras.regularizers.l2(1e-5))(fe)
    fused = CrossAttentionFusion(units=256, num_heads=4)(pc, pe)
    x = layers.BatchNormalization()(fused)
    x = layers.Dropout(0.35)(x)
    x = layers.Dense(256, activation="gelu", kernel_regularizer=keras.regularizers.l2(1e-5))(x)
    x = layers.Dropout(0.25)(x)
    outputs = layers.Dense(1, activation="sigmoid", dtype="float32")(x)
    model = Model(inputs, outputs, name="Hybrid_ConvNeXt_EfficientNetV2_Attention")
    print("Parameters:", f"{model.count_params():,}")

    n0, n1 = int((tr_y == 0).sum()), int((tr_y == 1).sum())
    class_weight = {0: len(tr_y) / (2 * n0), 1: len(tr_y) / (2 * n1)}

    def compile_model(lr):
        model.compile(
            optimizer=keras.optimizers.AdamW(learning_rate=lr, weight_decay=1e-4, clipnorm=1.0),
            loss=keras.losses.BinaryCrossentropy(label_smoothing=0.02),
            metrics=[keras.metrics.AUC(name="auc")],
        )

    def callbacks(phase):
        ckpt = out / f"{MODEL_KEY}_{phase}.weights.h5"
        return [
            keras.callbacks.ModelCheckpoint(str(ckpt), monitor="val_auc", mode="max", save_best_only=True,
                                            save_weights_only=True),
            keras.callbacks.EarlyStopping(monitor="val_auc", mode="max", patience=4, min_delta=1e-4,
                                          restore_best_weights=True),
            keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.35, patience=2, min_lr=1e-7),
            keras.callbacks.TerminateOnNaN(),
        ], ckpt

    compile_model(CONFIG["warmup_lr"])
    cb1, ck1 = callbacks("head")
    h1 = model.fit(train_ds, validation_data=val_ds, epochs=CONFIG["warmup_epochs"],
                   class_weight=class_weight, callbacks=cb1)
    model.load_weights(str(ck1))

    for bb in (convnext, effv2):
        bb.trainable = True
        start = max(0, len(bb.layers) - CONFIG["unfreeze_last"])
        for i, layer in enumerate(bb.layers):
            layer.trainable = i >= start and not isinstance(layer, layers.BatchNormalization)
    compile_model(CONFIG["finetune_lr"])
    cb2, ck2 = callbacks("finetune")
    h2 = model.fit(train_ds, validation_data=val_ds, epochs=CONFIG["finetune_epochs"],
                   class_weight=class_weight, callbacks=cb2)
    model.load_weights(str(ck2 if max(h2.history["val_auc"]) >= max(h1.history["val_auc"]) else ck1))

    # ---- threshold on validation (maximin rule) ----
    val_prob = model.predict(val_ds, verbose=0).reshape(-1)
    best = None
    for t in np.linspace(0.15, 0.85, 141):
        pred = (val_prob >= t).astype(int)
        tn, fp, fn, tp = confusion_matrix(va_y, pred, labels=[0, 1]).ravel()
        prec = precision_score(va_y, pred, zero_division=0)
        rec = recall_score(va_y, pred, zero_division=0)
        f1 = f1_score(va_y, pred, zero_division=0)
        spec = tn / (tn + fp) if (tn + fp) else 0.0
        rank = (min(prec, rec, spec, f1), f1, (rec + spec) / 2, -abs(t - 0.5))
        if best is None or rank > best[0]:
            best = (rank, float(t))
    threshold = best[1]

    test_prob = model.predict(test_ds, verbose=0).reshape(-1)
    test_pred = (test_prob >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(te_y, test_pred, labels=[0, 1]).ravel()
    print(f"Threshold {threshold:.3f} | test AUC {roc_auc_score(te_y, test_prob):.4f} | "
          f"sensitivity {tp / max(tp + fn, 1):.4f} | specificity {tn / max(tn + fp, 1):.4f}")

    model.save(out / f"{MODEL_KEY}_BEST.keras")
    with open(out / f"{MODEL_KEY}_threshold.json", "w", encoding="utf-8") as f:
        json.dump({
            "threshold": threshold,
            "threshold_selection": "validation set, maximin of precision/recall/specificity/F1",
            "class_mapping": CLASS_TO_INDEX, "positive_class": "Cancer", "image_size": IMG_SIZE,
            "resize": "tf.image.resize_with_pad, bilinear, antialias, pixel range 0-255",
            "model_name": model.name, "parameters": int(model.count_params()), "dataset_id": dataset_id,
        }, f, indent=2)

    # ---- similarity gate ----
    extractor = Model(model.input, [model.get_layer(n).output for n in GATE_FEATURE_LAYERS])

    def embed(ds):
        chunks = []
        for xb, _ in ds:
            parts = extractor.predict(xb, verbose=0)
            normed = [np.asarray(p, np.float32) / np.maximum(np.linalg.norm(p, axis=1, keepdims=True), 1e-12)
                      for p in parts]
            j = np.concatenate(normed, axis=1)
            chunks.append(j / np.maximum(np.linalg.norm(j, axis=1, keepdims=True), 1e-12))
        return np.concatenate(chunks)

    tr_e, va_e, te_e = embed(make_ds(tr_p, tr_y)), embed(val_ds), embed(test_ds)
    ref = np.concatenate([tr_e, va_e])
    per_image = 1 - (1 - TARGET_SUBMISSION_FALSE_REJECT) ** (1 / REQUIRED_VIEWS)
    sims = ref @ ref.T
    np.fill_diagonal(sims, -np.inf)
    t_loo = float(np.percentile(sims.max(1), 100 * per_image))
    t_val = float(np.percentile((va_e @ tr_e.T).max(1), 100 * per_image))
    gate_threshold = min(t_loo, t_val)
    test_accept = float(((te_e @ ref.T).max(1) >= gate_threshold).mean())
    print(f"Gate threshold {gate_threshold:.4f} | held-out test acceptance {test_accept:.2%}")

    np.save(out / f"{MODEL_KEY}_gate_reference.npy", ref.astype(np.float32))
    with open(out / f"{MODEL_KEY}_gate.json", "w", encoding="utf-8") as f:
        json.dump({
            "threshold": gate_threshold, "feature_layers": GATE_FEATURE_LAYERS,
            "embedding": "each layer L2-normalised, concatenated, L2-normalised again; cosine similarity",
            "reference_file": f"{MODEL_KEY}_gate_reference.npy", "reference_images": int(len(ref)),
            "image_size": IMG_SIZE, "required_views": REQUIRED_VIEWS,
            "target_submission_false_reject": TARGET_SUBMISSION_FALSE_REJECT,
            "per_image_false_reject_budget": per_image,
            "threshold_estimates": {"leave_one_out": t_loo, "validation_to_train": t_val},
            "test_acceptance_rate": test_accept, "model_name": model.name, "dataset_id": dataset_id,
        }, f, indent=2)
    print("Saved model, threshold and gate files to", out)


if __name__ == "__main__":
    main()
