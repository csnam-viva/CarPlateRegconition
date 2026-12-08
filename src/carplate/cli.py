import argparse
import csv
import json
from pathlib import Path

from .core import inspect, jpeg_files


def main():
    parser = argparse.ArgumentParser(description="JPEG 입력 검사 및 공통 시험 자료 생성 (OCR 모델 미연결)")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--output", type=Path, default=Path("outputs"))
    parser.add_argument("--prepare", action="store_true", help="ESP 공통 시험용 640×480 Baseline JPEG 생성")
    args = parser.parse_args()
    files = jpeg_files(args.folder)
    if args.output.resolve() == args.folder.resolve():
        parser.error("출력 폴더는 입력 폴더와 달라야 합니다")
    args.output.mkdir(parents=True, exist_ok=True)
    records = []
    for path in files:
        image, metadata, result = inspect(path)
        record = {**result.to_dict(), "input": metadata}
        if image is not None and args.prepare:
            from hashlib import sha256
            prepared = args.output / "jpeg" / (path.name + ".jpg")
            prepared.parent.mkdir(exist_ok=True)
            image.save(prepared, "JPEG", quality=95, progressive=False)
            data = prepared.read_bytes()
            record["prepared"] = {"path": str(prepared), "sha256": sha256(data).hexdigest(), "bytes": len(data)}
        records.append(record)
    (args.output / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    with (args.output / "results.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=["request_id", "status", "plate_text", "error", "input_total_ms"])
        writer.writeheader()
        for r in records:
            writer.writerow({**{k: r[k] for k in ["request_id", "status", "plate_text", "error"]}, "input_total_ms": r["timings_ms"]["input_total"]})
    print(f"입력 {len(records)}건, 오류 {sum(r['status'] == 'error' for r in records)}건. OCR 미연결: 정확도 계산 안 함.")


if __name__ == "__main__":
    main()
