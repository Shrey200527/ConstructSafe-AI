# ConstructSafe V1 AI/CV handoff

## Third-party attribution

Constructelligence publishes BuildVision Hazards v0.3 under AGPL-3.0. Its [model card](https://huggingface.co/constructelligence/construction-site-safety-hazards) credits the following training datasets under CC BY 4.0: [Construction Site Safety](https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety), [construction-safety-gsnvb](https://universe.roboflow.com/roboflow-100/construction-safety-gsnvb), [PPE detection 1](https://universe.roboflow.com/vincentspace/ppe-detection-1-cniwr), [PPE_Dectection v4](https://universe.roboflow.com/himanshu-bharati/ppe_dectection-dtt4q), and [excavators-czvg9](https://universe.roboflow.com/roboflow-100/excavators-czvg9). Review the applicable license obligations before deployment.

The reusable Python pipeline is configured for Constructelligence BuildVision Hazards YOLOv8s v0.3. It maps person, hardhat, and safety vest detections to the stable ConstructSafe classes person, helmet, and vest. This is a third-party reference checkpoint, not a model trained by our team. Keep its AGPL-3.0 license and attribution with deployments and distributions. Store the checkpoint in local weights/ or approved artifact storage, not in GitHub.

## Run the video pipeline

Use a Python environment with the appropriate PyTorch build for the target device. The verification environment and observed versions are in [the verification notes](v1-ai-verification.md).

```text
python -m pip install -r ai/requirements-inference.txt
python scripts/download_model.py
python -m unittest discover -s tests -v
python -m ai.src.pipeline testing_video_1.mp4 outputs/constructelligence-v03 --config ai/configs/model_config.yaml
python scripts/verify_run.py outputs/constructelligence-v03
```

Use an output directory you can write to that contains none of the named pipeline outputs. Set `device: 0` in the YAML for a working CUDA device. The default is CPU. Each video loads the detector once and starts a fresh ByteTrack instance. Jobs in the same process are serialized to protect the tracker’s shared ID allocator. Use separate worker processes and output directories for concurrent jobs.

The download script retrieves the official checkpoint and checks its SHA-256 before saving it under `weights/`. It also verifies an existing file. If the hash differs, inspect the file before replacing it. The source and expected hash are recorded in the script.

ByteTrack advances once per sampled frame. The pipeline converts its default 30-frame buffer at a nominal 30 FPS into the number of sampled frames corresponding to the source FPS and configured stride, with a minimum of one frame. For a 30 FPS source and stride 3, the buffer is 10 sampled frames. Motion prediction still operates in sampled steps. Fast motion and low sampling rates can cause ID switches.

For a GPU, install a PyTorch build compatible with the CUDA device and set `device: 0` in `ai/configs/model_config.yaml`. Use `device: cpu` for CPU inference. Run `python -c "import torch; print(torch.cuda.is_available())"` to check CUDA availability.

```python
from ai.src.pipeline import process_video

outputs = process_video(
    video_path="input.mp4",
    output_dir="outputs/run-001",
    config={
        "weights": "weights/buildvision-hazards-v0.3.pt",
        "device": "cpu",
        "video_id": "VID_001",
        "model_name": "Constructelligence BuildVision Hazards YOLOv8s v0.3",
        "model_version": "sha256:ab31a6b2ddcd21a081d6393a11e8062a058c218c333be11481fc0678a9c67e2e",
    },
)
```

The result contains paths under the keys `detections.json`, `annotated.mp4`, and `sample_frames`. These match the same processed frames. The annotated MP4 contains video frames and overlays. Audio is outside the current pipeline scope.

## Member 2 interface

The [v1.0 schema](../ai/configs/detection_schema_v1.json) and [Constructelligence clip fixture](../ai/samples/sample_detections_v1_constructelligence.json) use this interface. The fixture contains frame-wise detections and anonymous person track IDs. Member 2's safety engine associates PPE boxes to workers and determines per-worker compliance.

| Field | Convention |
|---|---|
| `class_id` | 0 person, 1 helmet, 2 vest |
| `bbox_xyxy` | Pixel coordinates in the source frame |
| `timestamp_sec` | Source frame index divided by source FPS, which assumes constant frame rate |
| `track_id` | Anonymous person track within one video. Null while a person track is unconfirmed or for PPE detections. |
| `video_metadata` | Source FPS, dimensions, duration, frame stride, and processed frame count |
| `model` | Configured model name and checkpoint version |

Member 2 associates PPE detections with an individual worker and determines compliance.

## Train and evaluate

1. Open [03_yolo_training.ipynb](../ai/notebooks/03_yolo_training.ipynb) in Colab with a GPU. Make the existing Roboflow ZIP and `cleaned_splits.csv` available to the mounted Google account. If they are shared with that account, add a Drive shortcut and set the two paths in the setup cell.
2. Run both training cells using the same settings and split. If the batch does not fit, restart the experiment with the same lower batch for both models. Keep the run folder with checkpoints, arguments, logs, and the manifest fingerprint.
3. Open [04_model_evaluation.ipynb](../ai/notebooks/04_model_evaluation.ipynb), review the two validation results and visual failure cases, and fill in the candidate and rationale before running the held-out test evaluation.
4. Keep the team-trained YOLO26n and YOLO26s results together as the same-test-set experiment. Record the local Constructelligence clip run separately as demo evidence. Keep large artifacts and all checkpoint weights out of GitHub. The lightweight Constructelligence JSON fixture can remain in GitHub.

Ultralytics model provenance and API reference are documented in the [YOLO26 model guide](https://docs.ultralytics.com/models/yolo26/), [validation documentation](https://docs.ultralytics.com/modes/val/), and [ByteTrack reference](https://docs.ultralytics.com/reference/trackers/byte_tracker/). The configured checkpoint is [Constructelligence BuildVision Hazards v0.3](https://huggingface.co/constructelligence/construction-site-safety-hazards). It is a YOLOv8s detector. The model card lists the weights as AGPL-3.0 and training data as CC BY 4.0. Its published metrics use the publisher's 573-image benchmark and are separate from our local clip check and our team-trained YOLO26 test-set comparison.

