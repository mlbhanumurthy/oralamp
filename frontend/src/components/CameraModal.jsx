import { useCallback, useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n.jsx";
import { IconCamera, IconRefresh, IconX } from "../icons.jsx";

/** Camera permission is requested only after the user presses "Start camera". */
export default function CameraModal({ title, hint, onCapture, onClose }) {
  const { t } = useI18n();
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [active, setActive] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const [facing, setFacing] = useState("environment");

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((tr) => tr.stop());
    streamRef.current = null;
    setActive(false);
  }, []);

  useEffect(() => stop, [stop]);

  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const start = async (mode = facing) => {
    setError("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setError(t("camera.unsupported"));
      return;
    }
    setStarting(true);
    stop();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: mode }, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
      setActive(true);
    } catch (err) {
      setError(err?.name === "NotAllowedError" || err?.name === "SecurityError" ? t("camera.denied") : t("camera.unsupported"));
    } finally {
      setStarting(false);
    }
  };

  const switchCamera = () => {
    const next = facing === "environment" ? "user" : "environment";
    setFacing(next);
    start(next);
  };

  const capture = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const file = new File([blob], `capture-${Date.now()}.jpg`, { type: "image/jpeg" });
        stop();
        onCapture(file);
      },
      "image/jpeg",
      0.92
    );
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="camera-title">
      <div className="modal card">
        <div className="modal-head">
          <div>
            <h2 id="camera-title">{title}</h2>
            <p className="muted small">{hint}</p>
          </div>
          <button className="icon-btn" type="button" onClick={onClose} aria-label={t("common.close")}>
            <IconX />
          </button>
        </div>

        <div className={`camera-frame${active ? " live" : ""}`}>
          <video ref={videoRef} playsInline muted />
          {!active && (
            <div className="camera-idle">
              <IconCamera size={40} />
              <p>{t("camera.permission_note")}</p>
            </div>
          )}
        </div>

        {error && (
          <p className="alert alert-error" role="alert">
            {error}
          </p>
        )}

        <div className="modal-actions">
          {!active ? (
            <button className="btn btn-primary" type="button" onClick={() => start()} disabled={starting}>
              <IconCamera size={18} /> {starting ? t("common.loading") : t("camera.start")}
            </button>
          ) : (
            <>
              <button className="btn btn-ghost" type="button" onClick={switchCamera}>
                <IconRefresh size={18} /> {t("camera.switch")}
              </button>
              <button className="btn btn-primary" type="button" onClick={capture}>
                <IconCamera size={18} /> {t("camera.capture")}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
