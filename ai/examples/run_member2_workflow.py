
"""Run Member 2's end-to-end workflow on a detection JSON export."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from safety_intelligence.real_detection_workflow import (
    process_detection_export,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", required=True, help="Detection export JSON")
    parser.add_argument("--width", type=int, required=True, help="Video width")
    parser.add_argument("--height", type=int, required=True, help="Video height")
    parser.add_argument(
        "--out",
        default="member2_workflow_report.json",
        help="Output report path",
    )
    args = parser.parse_args()

    input_path = Path(args.json)
    with input_path.open("r", encoding="utf-8") as file:
        payload = json.load(file)

    report = process_detection_export(
        payload,
        frame_width=args.width,
        frame_height=args.height,
    )

    output_path = Path(args.out)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print(f"Workflow completed: {output_path}")
    print(f"Video ID: {report['video_id']}")
    print(f"Frames processed: {report['frame_count']}")
    print("PPE summary:")
    print(json.dumps(report["ppe_observation_summary"], indent=2))
    print(f"Incidents: {len(report['assessment']['incidents'])}")


if __name__ == "__main__":
    main()
