# ConstructSafe AI/CV verification

## Detector and pipeline

The configured third-party checkpoint is Constructelligence BuildVision Hazards YOLOv8s v0.3. Its published SHA-256 is `ab31a6b2ddcd21a081d6393a11e8062a058c218c333be11481fc0678a9c67e2e`. The model card identifies the weights as AGPL-3.0 and the training data as CC BY 4.0. See the [official model card](https://huggingface.co/constructelligence/construction-site-safety-hazards).

The pipeline maps `person`, `hardhat`, and `safety vest` to ConstructSafe IDs 0 `person`, 1 `helmet`, and 2 `vest`. ByteTrack runs on person boxes. Person track IDs are local to one video, and PPE detection track IDs remain null. The pipeline does not make worker-level PPE compliance decisions.

## Local video runs

The pipeline was run through `process_video()` and the PowerShell input-folder runner with two construction clips. JSON validation used `ai/configs/detection_schema_v1.json`, and annotated-video frame counts matched their JSON records.

The corresponding JSON exports and validation reports are in `ai/samples/`. Each report records the checkpoint hash and configuration used. The frame check decodes the annotated MP4 and compares its frame count with the JSON records, and checks source frame indices and timestamps. It does not establish detection accuracy or pixel-level identity.

These exports were generated after the sampling buffer adjustment. The pipeline scales the buffer by source FPS and stride. Run `python scripts/verify_run.py <run-folder>` after each new run to generate a validation report. Run the unit tests with `python -m unittest discover -s tests -v` from the repository root.

| Video | Sampled frames | Person detections | Helmet detections | Vest detections | Person detections with track IDs | Distinct video-local track IDs |
|---|---:|---:|---:|---:|---:|---:|
| `testing_video_1` | 128 | 292 | 384 | 167 | 271 | 11 |
| `testing_video2` | 161 | 281 | 241 | 108 | 247 | 15 |

These counts describe model outputs on unlabeled video. They are not precision, recall, or ground-truth tracking scores. Tracking metrics such as IDF1, HOTA, and MOTA require suitable tracking annotations.

## Team-trained detector experiment

The team fine-tuned YOLO26n and YOLO26s from pretrained weights for three epochs each on the same cleaned Roboflow PPE v4 split. The held-out test split contained 3,832 images and 4,489 annotations. On the Kaggle Tesla T4, YOLO26n achieved precision 0.838, recall 0.773, mAP@50 0.836, and mAP@50:95 0.544 at 4.4 ms per image. YOLO26s achieved 0.796, 0.759, 0.808, and 0.506 at 12.0 ms per image. These results compare the two team-trained checkpoints on the same test split. Constructelligence publisher-reported scores use a different benchmark and must be identified as such.

The comparison report should discuss sparse person and vest annotations and the observed video behavior before selecting a checkpoint for a specific use.
