"""Create an instructor account:  python manage.py instructor USERNAME"""
import getpass
import sys

import db

if len(sys.argv) != 3 or sys.argv[1] != "instructor":
    sys.exit(__doc__)
try:
    db.create_user(sys.argv[2], getpass.getpass("Password (8+ characters, hidden while typing): "), "instructor")
    print("Instructor account created.")
except ValueError as error:
    sys.exit(str(error))
