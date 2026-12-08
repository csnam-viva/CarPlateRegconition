"""Initial input viewer; inference will be connected after model validation."""
import sys
from pathlib import Path

from PIL import Image
from PIL.ImageQt import ImageQt
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from .core import inspect, jpeg_files, normalize


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("번호판 인식 — 1차 입력 검증")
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
        self.video = QLabel("카메라 또는 JPEG 폴더를 선택하세요")
        self.video.setMinimumSize(640, 480)
        self.video.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.video)
        self.result = QLabel("번호값: — | 모델 미준비 (현재는 영상 입력 검증 단계)")
        self.detail = QLabel()
        layout.addWidget(self.result)
        layout.addWidget(self.detail)

    def display(self, image):
        self.video.setPixmap(QPixmap.fromImage(ImageQt(image)))

    def folder(self):
        folder = QFileDialog.getExistingDirectory(self, "JPEG 폴더 선택")
        if folder:
            self.stop()
            self.files, self.index = jpeg_files(Path(folder)), 0
            self.step(0)

    def step(self, delta):
        if not self.files:
            self.detail.setText("JPEG 파일이 없습니다")
            return
        self.stop()
        self.index = (self.index + delta) % len(self.files)
        image, _, result = inspect(self.files[self.index])
        if image is not None:
            self.display(image)
        else:
            self.video.clear()
        self.detail.setText(f"{self.index + 1}/{len(self.files)} {self.files[self.index].name} | {result.status} | 입력 {result.timings_ms['input_total']:.1f} ms | {result.error or ''}")

    def camera(self):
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
        self.display(normalize(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))))
        self.detail.setText("카메라 영상 표시 중 | OCR 미연결")

    def stop(self):
        self.timer.stop()
        if self.capture is not None:
            self.capture.release()
            self.capture = None

    def closeEvent(self, event):
        self.stop()
        event.accept()


def main():
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
