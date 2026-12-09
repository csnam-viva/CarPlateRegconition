from dataclasses import asdict, dataclass, field
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageOps


@dataclass
class Result:
    request_id: str
    source: str
    target: str = "pc_cpu"
    status: str = "model_not_ready"
    plate_text: str = ""
    plate_box: list[int] | None = None
    score: float | None = None
    timings_ms: dict = field(default_factory=dict)
    memory: dict = field(default_factory=dict)
    diagnostics: dict = field(default_factory=dict)
    versions: dict = field(default_factory=lambda: {"schema": "1.0", "app": "0.1.0", "model": None})
    error: str | None = None

    def to_dict(self):
        return asdict(self)


def jpeg_files(folder: Path):
    if not folder.is_dir():
        raise ValueError(f"폴더가 아닙니다: {folder}")
    return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg"}), key=lambda p: p.name.casefold())


def normalize(image: Image.Image) -> Image.Image:
    image = ImageOps.exif_transpose(image).convert("RGB")
    return ImageOps.pad(image, (640, 480), method=Image.Resampling.LANCZOS, color=(0, 0, 0))


def load_jpeg(path: Path):
    start = perf_counter()
    data = path.read_bytes()
    read_ms = (perf_counter() - start) * 1000
    start = perf_counter()
    with Image.open(BytesIO(data)) as image:
        if image.format != "JPEG":
            raise ValueError("JPEG 형식이 아닙니다")
        image.load()
        decoded = image.copy()
        original_size = image.size
        progressive = bool(image.info.get("progressive") or image.info.get("progression"))
    decode_ms = (perf_counter() - start) * 1000
    start = perf_counter()
    normalized = normalize(decoded)
    normalize_ms = (perf_counter() - start) * 1000
    metadata = {"sha256": sha256(data).hexdigest(), "bytes": len(data), "original_size": list(original_size), "progressive": progressive}
    return normalized, metadata, {"read": read_ms, "decode": decode_ms, "normalize": normalize_ms}


def inspect(path: Path):
    start = perf_counter()
    result = Result(request_id=path.name, source=str(path))
    try:
        image, metadata, timings = load_jpeg(path)
        result.timings_ms.update(timings)
    except Exception as exc:
        image, metadata = None, {}
        result.status, result.error = "error", str(exc)
    result.timings_ms["input_total"] = (perf_counter() - start) * 1000
    # No model has been installed: never manufacture a plate or inference timing.
    return image, metadata, result
