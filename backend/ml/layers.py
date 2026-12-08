"""Custom layers used by the hybrid model. Must match the training notebook exactly."""
import keras
import tensorflow as tf
from keras import layers


@keras.saving.register_keras_serializable(package="OralCancer")
class CrossAttentionFusion(layers.Layer):
    def __init__(self, units=256, num_heads=4, **kwargs):
        super().__init__(**kwargs)
        self.units = units
        self.num_heads = num_heads
        self.mha = layers.MultiHeadAttention(num_heads=num_heads, key_dim=units // num_heads)
        self.norm = layers.LayerNormalization(epsilon=1e-6)
        self.gate_dense = layers.Dense(units, activation="sigmoid")

    def call(self, feat_a, feat_b):
        seq_a = tf.expand_dims(feat_a, axis=1)
        seq_b = tf.expand_dims(feat_b, axis=1)
        attn_out = self.mha(query=seq_a, value=seq_b, key=seq_b)
        attn_out = tf.squeeze(attn_out, axis=1)
        gate = self.gate_dense(tf.concat([feat_a, feat_b], axis=-1))
        fused = gate * feat_a + (1.0 - gate) * attn_out
        return self.norm(fused)

    def get_config(self):
        config = super().get_config()
        config.update({"units": self.units, "num_heads": self.num_heads})
        return config


CUSTOM_OBJECTS = {"CrossAttentionFusion": CrossAttentionFusion}
