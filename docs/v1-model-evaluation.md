# ConstructSafe V1 model evaluation

## Purpose

This report records the team-trained YOLO26 comparison and the evidence used to select the detector configured for the current video pipeline. Results from different test sets are reported separately.

## Team-trained YOLO26 comparison

YOLO26n and YOLO26s started from pretrained weights and were fine-tuned on the same exact-image-cleaned Roboflow PPE v4 dataset. Both used the same three-class mapping, split, image size, batch size, and three-epoch training configuration.

| Setting | Value |
|---|---|
| Dataset | Roboflow PPE Combined Model v4, exact-image-cleaned manifest |
| Manifest SHA-256 | `b11bd05e5deb29a439f8aa98f95c6552138bb21380354fc56782e9aca3ea27b0` |
| Train / validation / test images | 25,981 / 7,609 / 3,832 |
| Test annotations | 138 person, 4,118 helmet, 233 vest boxes |
| Input size / batch / epochs | 640 / 8 / 3 |
| Hardware and software | Kaggle Tesla T4, Ultralytics 8.4.254, PyTorch 2.11.0+cu130 |

### Held-out test results

| Model | Precision | Recall | mAP@50 | mAP@50:95 | Inference ms/image |
|---|---:|---:|---:|---:|---:|
| YOLO26n fine-tuned | 0.838 | 0.773 | 0.836 | 0.544 | 4.400 |
| YOLO26s fine-tuned | 0.796 | 0.759 | 0.808 | 0.506 | 11.993 |

### Per-class results

| Model | Class | Precision | Recall | AP@50 | AP@50:95 |
|---|---|---:|---:|---:|---:|
| YOLO26n | Person | 0.871 | 0.891 | 0.927 | 0.698 |
| YOLO26n | Helmet | 0.871 | 0.813 | 0.876 | 0.483 |
| YOLO26n | Vest | 0.772 | 0.614 | 0.704 | 0.449 |
| YOLO26s | Person | 0.911 | 0.848 | 0.915 | 0.666 |
| YOLO26s | Helmet | 0.894 | 0.807 | 0.882 | 0.478 |
| YOLO26s | Vest | 0.582 | 0.622 | 0.628 | 0.375 |

YOLO26n had the higher overall mAP@50:95 and lower detector inference time. It also had higher AP@50:95 for person, helmet, and vest. YOLO26s had slightly higher vest recall at the reported operating point. These results select YOLO26n as the stronger of the two team-trained candidates on this test split.

## Third-party Constructelligence reference

The configured pipeline uses Constructelligence BuildVision Hazards v0.3, a third-party YOLOv8s detector fine-tuned from COCO weights. The published checkpoint SHA-256 is `ab31a6b2ddcd21a081d6393a11e8062a058c218c333be11481fc0678a9c67e2e`. The model card lists the weights under AGPL-3.0 and the training data under CC BY 4.0. Its classes include person, hardhat, and safety vest, which the pipeline maps to the stable ConstructSafe classes person, helmet, and vest. [Official Hugging Face model card](https://huggingface.co/constructelligence/construction-site-safety-hazards)

The publisher reports precision 0.754, recall 0.604, mAP@50 0.634, and mAP@50:95 0.373 on a 573-image benchmark drawn from four public datasets. These are publisher-reported metrics from a different test set. They are not directly comparable to the team’s Kaggle metrics and are not presented as a result measured by ConstructSafe.

## Local video pipeline checks

Constructelligence was run through the project pipeline with frame stride 3, 640-pixel inference size, and confidence threshold 0.25. The resulting JSON passed the v1.0 schema check and the annotated video contained the same number of frames as the JSON.

| Video | Sampled frames | Person detections | Helmet detections | Vest detections | Tracked person detections | Distinct video-local IDs |
|---|---:|---:|---:|---:|---:|---:|
| `testing_video_1` | 128 | 292 | 384 | 167 | 271 | 11 |
| `testing_video2` | 161 | 281 | 241 | 108 | 248 | 13 |

These videos do not have ground-truth labels. Counts show detections and tracker activity, not accuracy. No IDF1, HOTA, or MOTA score is reported because tracking ground truth is unavailable.

## V1 pipeline selection

YOLO26n remains the selected checkpoint for the team-trained model comparison because it led YOLO26s on the held-out test split. Constructelligence is selected for the current demo pipeline because it detected people throughout both tested clips and generated person track IDs on both. Its observed clip coverage supports this pipeline choice, but it does not establish that Constructelligence is more accurate than YOLO26n on a labeled test set. The Constructelligence publisher benchmark and the local video checks use different evaluation data.

## Limitations

- The controlled fine-tuning run used three epochs. Results describe this experiment and do not establish production readiness.
- Person and vest annotations are sparse relative to helmet annotations in the cleaned test split, which limits interpretation of those class metrics.
- The two video checks lack ground-truth object and tracking labels. Visual coverage and tracker counts cannot produce precision, recall, or tracking accuracy.
- The external model weights and license must be obtained from the publisher. Do not commit model weights, datasets, or large video outputs to the repository.
