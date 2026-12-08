"""Local CPU public-model viewer; camera inference is user-triggered."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from PIL.ImageQt import ImageQt
from PySide6.QtCore import QTimer, Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from .core import inspect, jpeg_files, normalize


class InferenceWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, pipeline, image, source, parent=None):
        super().__init__(parent)
        self.pipeline, self.image, self.source = pipeline, image, source

    def run(self):
        try:
            self.completed.emit(self.pipeline.recognize(self.image, self.source))
        except Exception as exc:
            self.failed.emit(str(exc))


class ModelWorker(QThread):
    loaded = Signal(object)
    failed = Signal(str)

    def __init__(self, folder, parent=None):
        super().__init__(parent)
        self.folder = folder

    def run(self):
        try:
            from .pretrained import Pipeline
            self.loaded.emit(Pipeline(self.folder))
        except Exception as exc:
            self.failed.emit(str(exc))


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("번호판 인식 — 공개 모델 CPU")
        self.pipeline = self.worker = self.current_image = None
        self.current_source = "frame"
        self.files, self.index, self.capture = [], 0, None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.camera_frame)
        root, layout = QWidget(), QVBoxLayout()
        self.setCentralWidget(root)
        root.setLayout(layout)
        buttons = QHBoxLayout()
        for title, callback in [("JPEG 폴더", self.folder), ("이전", lambda: self.step(-1)), ("다음", lambda: self.step(1)), ("내장 카메라", self.camera), ("카메라 중지", self.stop)]:
            button = QPushButton(title)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        model_buttons = QHBoxLayout()
        self.load_button = QPushButton("로컬 모델 폴더")
        self.load_button.clicked.connect(self.load_models)
        self.infer_button = QPushButton("현재 영상 인식")
        self.infer_button.setEnabled(False)
        self.infer_button.clicked.connect(self.infer)
        model_buttons.addWidget(self.load_button)
        model_buttons.addWidget(self.infer_button)
        layout.addLayout(model_buttons)
        self.video = QLabel("카메라 또는 JPEG 폴더를 선택하세요")
        self.video.setMinimumSize(640, 480)
        self.video.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.video)
        self.result = QLabel("번호값: — | 로컬 모델 폴더를 선택하세요")
        self.detail = QLabel()
        layout.addWidget(self.result)
        layout.addWidget(self.detail)

    def display(self, image):
        self.current_image = image.copy()
        self.video.setPixmap(QPixmap.fromImage(ImageQt(image)))

    def folder(self):
        if self.busy():
            return
        folder = QFileDialog.getExistingDirectory(self, "JPEG 폴더 선택")
        if folder:
            self.stop()
            self.files, self.index = jpeg_files(Path(folder)), 0
            self.step(0)

    def step(self, delta):
        if self.busy():
            return
        if not self.files:
            self.current_image = None
            self.video.clear()
            self.result.setText("번호값: —")
            self.detail.setText("JPEG 파일이 없습니다")
            return
        self.stop()
        self.result.setText("번호값: — | 현재 이미지 미인식")
        self.current_image = None
        self.index = (self.index + delta) % len(self.files)
        image, _, result = inspect(self.files[self.index])
        self.current_source = str(self.files[self.index])
        if image is not None:
            self.display(image)
        else:
            self.video.clear()
        self.detail.setText(f"{self.index + 1}/{len(self.files)} {self.files[self.index].name} | {result.status} | 입력 {result.timings_ms['input_total']:.1f} ms | {result.error or ''}")

    def camera(self):
        if self.busy():
            return
        import cv2
        self.stop()
        self.capture = cv2.VideoCapture(0)
        self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        if not self.capture.isOpened():
            self.detail.setText("내장 카메라를 열 수 없습니다. 장치·권한을 확인하세요.")
            self.stop()
            return
        self.timer.start(33)

    def camera_frame(self):
        import cv2
        ok, frame = self.capture.read()
        if not ok:
            self.stop()
            self.detail.setText("카메라 프레임 읽기 실패")
            return
        self.current_source = "camera"
        self.result.setText("번호값: — | 현재 프레임 미인식")
        self.display(normalize(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))))
        self.detail.setText("카메라 영상 표시 중 | OCR 미연결")

    def stop(self):
        self.timer.stop()
        if self.capture is not None:
            self.capture.release()
            self.capture = None

    def busy(self):
        return self.worker is not None and self.worker.isRunning()

    def load_models(self):
        if self.busy():
            return
        folder = QFileDialog.getExistingDirectory(self, "prepare로 준비한 모델 폴더 선택")
        if not folder:
            return
        self.stop()
        self.load_button.setEnabled(False)
        self.infer_button.setEnabled(False)
        self.detail.setText("로컬 모델 로딩 중…")
        self.worker = ModelWorker(folder, self)
        self.worker.loaded.connect(self.models_loaded)
        self.worker.failed.connect(self.operation_failed)
        self.worker.finished.connect(self.operation_finished)
        self.worker.start()

    def models_loaded(self, pipeline):
        self.pipeline = pipeline
        self.detail.setText("CPU 로컬 모델 준비 완료. 이미지를 선택하고 현재 영상 인식을 누르세요.")

    def operation_failed(self, message):
        self.result.setText("인식/모델 오류")
        self.detail.setText(message)

    def operation_finished(self):
        self.load_button.setEnabled(True)
        self.infer_button.setEnabled(self.pipeline is not None)

    def infer(self):
        if self.busy() or self.pipeline is None or self.current_image is None:
            return
        self.stop()
        self.infer_button.setEnabled(False)
        self.load_button.setEnabled(False)
        self.result.setText("번호값: 처리 중…")
        self.worker = InferenceWorker(self.pipeline, self.current_image.copy(), self.current_source, self)
        self.worker.completed.connect(self.inference_done)
        self.worker.failed.connect(self.operation_failed)
        self.worker.finished.connect(self.operation_finished)
        self.worker.start()

    def inference_done(self, result):
        if result.source != self.current_source:
            self.detail.setText("다른 이미지로 이동해 이전 인식 결과 표시는 생략했습니다")
            return
        self.result.setText(f"번호값: {result.plate_text or '—'} | {result.status}")
        self.detail.setText(f"CPU 인식 {result.timings_ms['recognition_total']:.1f} ms | score={result.score}")
        if result.plate_box and self.current_image is not None:
            preview = self.current_image.copy()
            x, y, w, h = result.plate_box
            ImageDraw.Draw(preview).rectangle((x, y, x+w, y+h), outline='red', width=3)
            self.video.setPixmap(QPixmap.fromImage(ImageQt(preview)))

    def closeEvent(self, event):
        self.stop()
        if self.busy():
            self.detail.setText("진행 중인 처리가 끝난 뒤 닫아주세요")
            event.ignore()
        else:
            event.accept()


def main():
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
