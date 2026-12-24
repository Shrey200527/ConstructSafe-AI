"""Validate a pipeline run, its checkpoint and its annotated frame count."""
import argparse
import hashlib
import json
from pathlib import Path

import cv2
from jsonschema import validate
import yaml

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir', type=Path)
    parser.add_argument('--config', type=Path, default=ROOT / 'ai/configs/model_config.yaml')
    parser.add_argument('--weights', type=Path, help='Override the checkpoint location for verification.')
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding='utf-8'))
    weights = args.weights or Path(config['weights'])
    if not weights.is_absolute():
        weights = ROOT / weights
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    expected = config['model_version'].removeprefix('sha256:')
    if digest != expected:
        raise ValueError('Checkpoint hash does not match the configuration.')
    payload = json.loads((args.run_dir / 'detections.json').read_text(encoding='utf-8'))
    schema = json.loads((ROOT / 'ai/configs/detection_schema_v1.json').read_text(encoding='utf-8'))
    validate(payload, schema)
    if payload['model']['version'] != 'sha256:' + digest:
        raise ValueError('JSON model version does not match the checkpoint.')
    metadata = payload['video_metadata']
    frames = payload['frames']
    stride, fps = metadata['frame_stride'], metadata['source_fps']
    if metadata['sampled_frames'] != len(frames):
        raise ValueError('JSON sampled frame count mismatch.')
    for index, frame in enumerate(frames):
        if frame['frame_index'] != index * stride or abs(frame['timestamp_sec'] - index * stride / fps) > 0.0001:
            raise ValueError('JSON frame indices or timestamps do not match the sampling settings.')
    video = cv2.VideoCapture(str(args.run_dir / 'annotated.mp4'))
    count = 0
    try:
        while video.read()[0]:
            count += 1
    finally:
        video.release()
    if count != len(frames):
        raise ValueError(f'Annotated video has {count} frames, JSON has {len(frames)}.')
    result = {'schema_valid': True, 'frame_counts_match': True, 'annotated_frames': count,
              'checkpoint_sha256': digest, 'config': config}
    (args.run_dir / 'verification.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
