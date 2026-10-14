from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import argparse
import sys
from pathlib import Path
from urllib.parse import urlsplit


HOST_ROOT = Path(__file__).resolve().parent
if str(HOST_ROOT) not in sys.path:
    sys.path.insert(0, str(HOST_ROOT))

from app.engineering_dashboard import SessionOptions, build_http_camera_url, launch_application


def main() -> int:
    parser = argparse.ArgumentParser(description="Zynq QNN PySide6 engineering dashboard")
    parser.add_argument("--demo", action="store_true", help="start in offline DEMO / SIMULATION mode")
    parser.add_argument("--setup", action="store_true", help="show the optional source/board setup window")
    parser.add_argument("--live", action="store_true", help="use the real board pipeline")
    parser.add_argument("--autostart", action="store_true", help="start the live camera and board session after opening")
    parser.add_argument("--board-host", help="board IPv4 address or hostname")
    parser.add_argument("--board-port", type=int)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--image", type=Path, help="JPG/PNG image to load in demo mode")
    source.add_argument("--camera", type=int, help="local webcam index for live or demo mode")
    source.add_argument("--http-host", help="HTTP/IP camera host for demo stream mode")
    source.add_argument("--camera-url", help="complete HTTP/HTTPS/RTSP stream URL for live mode")
    parser.add_argument("--http-port", type=int, default=8080, help="HTTP/IP camera port")
    parser.add_argument("--http-path", default="video", help="optional HTTP/IP camera path")
    parser.add_argument(
        "--config",
        type=Path,
        default=HOST_ROOT / "config" / "project_config.json",
        help="host project configuration JSON",
    )
    args = parser.parse_args()
    if args.demo and args.live:
        parser.error("--demo and --live cannot be combined")
    if args.autostart and (args.demo or args.setup):
        parser.error("--autostart requires direct live mode without --demo or --setup")
    if args.camera_url is not None:
        try:
            endpoint = urlsplit(args.camera_url)
            valid_endpoint = endpoint.scheme in {"http", "https", "rtsp"} and bool(endpoint.hostname)
            if endpoint.port is not None: valid_endpoint = valid_endpoint and endpoint.port in range(1, 65536)
        except ValueError:
            valid_endpoint = False
        if args.demo or not args.live or not valid_endpoint:
            parser.error("--camera-url requires --live and a complete HTTP/HTTPS/RTSP URL")
    if args.board_port is not None and args.board_port not in range(1, 65536):
        parser.error("--board-port must be between 1 and 65535")
    if args.setup and (args.camera_url or args.camera is not None or args.board_host or args.board_port is not None):
        parser.error("source/board overrides cannot be combined with --setup")
    if (args.image is not None or args.http_host is not None) and not args.demo:
        parser.error("--image and --http-host require --demo")
    if args.camera is not None and not (args.live or args.demo):
        parser.error("--camera requires --live or --demo")
    if args.camera is not None and args.camera not in range(10):
        parser.error("--camera must be between 0 and 9")
    if not args.demo:
        session = None
        if args.camera_url or args.camera is not None or args.board_host or args.board_port is not None:
            import json
            cfg = json.loads(args.config.read_text(encoding="utf-8"))
            camera = args.camera_url if args.camera_url is not None else args.camera if args.camera is not None else cfg['camera'].get('source', cfg['camera'].get('index', 0))
            session = SessionOptions(mode="live", source="local_camera" if isinstance(camera, int) else "http_camera",
                                     camera_source=camera, board_host=args.board_host or cfg['network']['board_ip'],
                                     board_port=args.board_port if args.board_port is not None else cfg['network']['port'])
        return launch_application(args.config, session=session, show_startup=args.setup, auto_start=args.autostart)
    if args.camera is not None:
        session = SessionOptions(mode="demo", source="local_camera", camera_source=args.camera)
    elif args.http_host is not None:
        try:
            url = build_http_camera_url(args.http_host, args.http_port, args.http_path)
        except ValueError as exc:
            parser.error(str(exc))
        session = SessionOptions(mode="demo", source="http_camera", camera_source=url)
    else:
        session = SessionOptions(
            mode="demo", source="image", image_path=args.image,
        )
    return launch_application(args.config, session=session)


if __name__ == "__main__":
    raise SystemExit(main())
