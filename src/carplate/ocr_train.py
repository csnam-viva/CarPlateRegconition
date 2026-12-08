"""CPU reference CNN+CTC training; not yet a quantized MCU model."""
import argparse
from pathlib import Path
import random

import numpy as np
from PIL import Image
import torch
from torch import nn

from .ocr_data import HEIGHT, WIDTH, STEPS, decode_ctc, load_manifest, prepare_crop


class PlateCNN(nn.Module):
    def __init__(self, classes):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, 16, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(32, 48, 3, padding=1), nn.ReLU())
        self.head = nn.Conv2d(48, classes, 1)

    def forward(self, x):
        return self.head(self.features(x)).mean(dim=2).permute(2, 0, 1)


def batch(rows, chars):
    mapping = {char: i + 1 for i, char in enumerate(chars)}
    images, targets, lengths = [], [], []
    for row in rows:
        with Image.open(row['image']) as image:
            images.append(prepare_crop(image))
        encoded = [mapping[c] for c in row['plate_text']]
        targets.extend(encoded)
        lengths.append(len(encoded))
    return torch.from_numpy(np.stack(images)), torch.tensor(targets, dtype=torch.long), torch.tensor(lengths, dtype=torch.long)


def train(manifest, output, epochs=20, batch_size=8, seed=42, threads=2):
    if epochs < 1 or batch_size < 1 or threads < 1:
        raise ValueError('epochs/batch-size/threads는 양수여야 합니다')
    torch.set_num_threads(threads)
    torch.manual_seed(seed)
    random.seed(seed)
    rows, chars = load_manifest(manifest)
    training = [r for r in rows if r['split'] == 'train']
    validation = [r for r in rows if r['split'] == 'val']
    model = PlateCNN(len(chars) + 1)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    criterion = nn.CTCLoss(blank=0)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    history, best = [], -1.0
    for epoch in range(epochs):
        model.train()
        order = training.copy()
        random.shuffle(order)
        total = 0.0
        for start in range(0, len(order), batch_size):
            selected = order[start:start + batch_size]
            images, targets, lengths = batch(selected, chars)
            logits = model(images)
            loss = criterion(logits.log_softmax(2), targets, torch.full((len(selected),), logits.shape[0], dtype=torch.long), lengths)
            if not torch.isfinite(loss):
                raise ValueError('학습 손실이 유한하지 않습니다')
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            total += loss.item() * len(selected)
        model.eval()
        correct = 0
        with torch.no_grad():
            for row in validation:
                images, _, _ = batch([row], chars)
                text = decode_ctc(model(images)[:, 0].numpy(), chars)
                correct += text == row['plate_text']
        metric = correct / len(validation)
        history.append({'epoch': epoch + 1, 'train_loss': total / len(training), 'val_exact_match': metric})
        if metric > best:
            best = metric
            torch.save({'format': 'carplate-cnn-ctc-v1', 'state_dict': model.state_dict(), 'chars': chars,
                        'width': WIDTH, 'height': HEIGHT, 'steps': STEPS, 'seed': seed,
                        'epoch': epoch + 1, 'val_exact_match': metric}, output / 'best.pt')
        print(history[-1], flush=True)
    import json
    (output / 'history.json').write_text(json.dumps(history, indent=2), encoding='utf-8')
    return history


def main():
    parser = argparse.ArgumentParser(description='잘라낸 번호판 CNN+CTC CPU 학습')
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--output', type=Path, default=Path('outputs/ocr-model'))
    parser.add_argument('--epochs', type=int, default=20)
    parser.add_argument('--batch-size', type=int, default=8)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--threads', type=int, default=2)
    args = parser.parse_args()
    train(args.manifest, args.output, args.epochs, args.batch_size, args.seed, args.threads)


if __name__ == '__main__':
    main()
