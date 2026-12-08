"""Admin commands.

Add a specialist only after checking the provider against an official source (for example the
State Dental Council or National Medical Commission register, or the hospital's own website):

    python manage.py add-specialist --name "Dr. A. Example" --specialty "Oral Medicine and Radiology" \
        --facility "Example Dental College" --address "Street, Area" --city "Vijayawada" \
        --phone "0866-0000000" --lat 16.5062 --lng 80.6480 --source "State Dental Council reg. no. 12345"

    python manage.py list-specialists
    python manage.py unverify-specialist 3
"""
import argparse
import sys

from app import create_app
from db import execute, query_all


def main(argv=None):
    parser = argparse.ArgumentParser(description="ORALAMP admin commands")
    sub = parser.add_subparsers(dest="cmd", required=True)

    add = sub.add_parser("add-specialist")
    for name in ("name", "specialty", "facility", "address", "city", "source"):
        add.add_argument(f"--{name}", required=True)
    add.add_argument("--phone", default=None)
    add.add_argument("--lat", type=float, required=True)
    add.add_argument("--lng", type=float, required=True)

    sub.add_parser("list-specialists")
    unv = sub.add_parser("unverify-specialist")
    unv.add_argument("id", type=int)

    args = parser.parse_args(argv)
    app = create_app()
    with app.app_context():
        if args.cmd == "add-specialist":
            if not (-90 <= args.lat <= 90 and -180 <= args.lng <= 180):
                sys.exit("Invalid coordinates.")
            new_id = execute(
                "INSERT INTO specialists (name, specialty, facility, address, city, phone, latitude, longitude, "
                "verified, verification_source) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1, %s)",
                (args.name, args.specialty, args.facility, args.address, args.city, args.phone,
                 args.lat, args.lng, args.source),
            )
            print(f"Added verified specialist #{new_id}.")
        elif args.cmd == "list-specialists":
            for r in query_all("SELECT id, name, facility, city, verified, verification_source FROM specialists"):
                print(f"#{r['id']} {'[verified]' if r['verified'] else '[hidden]'} {r['name']} - "
                      f"{r['facility']}, {r['city']} (source: {r['verification_source']})")
        elif args.cmd == "unverify-specialist":
            execute("UPDATE specialists SET verified = 0 WHERE id = %s", (args.id,))
            print(f"Specialist #{args.id} hidden.")


if __name__ == "__main__":
    main()
