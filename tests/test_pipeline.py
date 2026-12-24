"""Regression tests for the video inference contract. Run with unittest discover."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from ai.src import pipeline


class PipelineTests(unittest.TestCase):
    def test_class_mapping(self):
        self.assertEqual(pipeline.source_class_map({0: 'Person', 1: 'Hardhat', 3: 'Safety Vest'}),
                         {0: 0, 1: 1, 3: 2})
        with self.assertRaises(ValueError):
            pipeline.source_class_map({0: 'person'})

    def test_sampling_buffer(self):
        defaults = {'track_buffer': 30, 'track_low_thresh': 0.1}
        self.assertEqual(pipeline.tracker_config_for_sampling(defaults, 30, 3).track_buffer, 10)
        self.assertEqual(pipeline.tracker_config_for_sampling(defaults, 60, 3).track_buffer, 20)
        self.assertEqual(defaults['track_buffer'], 30)
        with self.assertRaises(ValueError):
            pipeline.tracker_config_for_sampling(defaults, 0, 3)

    def test_track_ids_follow_person_indices(self):
        class Boxes:
            cls = np.array([1, 0, 3])
            conf = np.array([0.9, 0.8, 0.7])
            xyxy = np.array([[1, 1, 5, 5]] * 3)

            def cpu(self):
                return self

            def numpy(self):
                return self

            def __getitem__(self, indices):
                self.selected = list(indices)
                return self

        boxes = Boxes()
        tracker = SimpleNamespace(update=lambda selected, image: np.array([[1, 1, 5, 5, 17, 0.8, 0, 0]]))
        result = SimpleNamespace(boxes=boxes, orig_img=None)
        detections = pipeline.frame_detections(result, tracker, {0: 0, 1: 1, 3: 2}, 0.25, 10, 10)
        self.assertEqual(boxes.selected, [1])
        self.assertEqual([d['track_id'] for d in detections], [None, 17, None])

    def test_video_stride_timestamps_export_and_fresh_tracker(self):
        class Capture:
            def __init__(self, path):
                self.frames = iter([np.zeros((8, 8, 3), dtype=np.uint8)] * 7)

            def get(self, key):
                return 30 if key == pipeline.cv2.CAP_PROP_FPS else 7

            def isOpened(self):
                return True

            def read(self):
                frame = next(self.frames, None)
                return frame is not None, frame

            def release(self):
                pass

        class Writer:
            def __init__(self, path, *args):
                Path(path).write_bytes(b'video')

            def isOpened(self):
                return True

            def write(self, frame):
                pass

            def release(self):
                pass

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video, weights = root / 'clip.mp4', root / 'model.pt'
            video.touch()
            weights.touch()
            config = {'weights': str(weights), 'frame_stride': 3}
            model = SimpleNamespace(names={0: 'person', 1: 'helmet', 2: 'vest'}, predict=lambda *a, **k: [None])
            defaults = {'track_buffer': 30, 'track_low_thresh': 0.1}
            with patch.object(pipeline.cv2, 'VideoCapture', Capture), \
                 patch.object(pipeline.cv2, 'VideoWriter', Writer), \
                 patch.object(pipeline, 'YOLO', return_value=model), \
                 patch.object(pipeline.yaml, 'safe_load', return_value=defaults), \
                 patch.object(pipeline, 'BYTETracker') as tracker, \
                 patch.object(pipeline, 'frame_detections', return_value=[]):
                for index in range(2):
                    outputs = pipeline.process_video(video, root / str(index), config)
                    payload = json.loads(outputs['detections.json'].read_text())
                    self.assertEqual([f['frame_index'] for f in payload['frames']], [0, 3, 6])
                    self.assertEqual([f['timestamp_sec'] for f in payload['frames']], [0, 0.1, 0.2])
                    self.assertEqual(payload['video_metadata']['sampled_frames'], 3)
                    self.assertTrue(outputs['annotated.mp4'].is_file())
                self.assertEqual(tracker.call_count, 2)
                self.assertEqual(tracker.call_args.args[0].track_buffer, 10)

    def test_missing_video_and_unreadable_video_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                pipeline.process_video(root / 'missing.mp4', root / 'out', {})
            video, weights = root / 'bad.mp4', root / 'model.pt'
            video.touch()
            weights.touch()
            with self.assertRaises(ValueError):
                pipeline.process_video(video, root / 'out', {'weights': str(weights)})


if __name__ == '__main__':
    unittest.main()
