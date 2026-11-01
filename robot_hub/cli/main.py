"""Robot Hub CLI (argparse dispatch over the HTTP API)."""

import argparse
import json
import sys

from .client import ApiError, RobotHubClient


def _print(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="robot-hub", description="Robot Hub CLI")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API base URL")
    sub = parser.add_subparsers(dest="command", required=True)

    devices = sub.add_parser("devices", help="device operations")
    dsub = devices.add_subparsers(dest="subcommand", required=True)
    dsub.add_parser("list", help="list devices")
    info = dsub.add_parser("info", help="show device info")
    info.add_argument("robot_id")
    status = dsub.add_parser("status", help="show device status")
    status.add_argument("robot_id")

    skills = sub.add_parser("skills", help="skill operations")
    ssub = skills.add_subparsers(dest="subcommand", required=True)
    ssub.add_parser("list", help="list skills")
    sinfo = ssub.add_parser("info", help="show skill info")
    sinfo.add_argument("skill_id")
    sexec = ssub.add_parser("execute", help="execute a skill")
    sexec.add_argument("robot_id")
    sexec.add_argument("skill_id")
    sexec.add_argument("--params", help="JSON object of parameters", default=None)
    sstop = ssub.add_parser("stop", help="stop a skill execution")
    sstop.add_argument("robot_id")
    sstop.add_argument("execution_id")

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    client = RobotHubClient(args.url)
    try:
        if args.command == "devices":
            if args.subcommand == "list":
                _print(client.list_devices())
            elif args.subcommand == "info":
                _print(client.get_device(args.robot_id))
            elif args.subcommand == "status":
                _print(client.get_status(args.robot_id))
        elif args.command == "skills":
            if args.subcommand == "list":
                _print(client.list_skills())
            elif args.subcommand == "info":
                _print(client.get_skill(args.skill_id))
            elif args.subcommand == "execute":
                params = json.loads(args.params) if args.params else {}
                _print(client.execute_skill(args.robot_id, args.skill_id, params))
            elif args.subcommand == "stop":
                _print(client.stop_skill(args.robot_id, args.execution_id))
    except ApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
