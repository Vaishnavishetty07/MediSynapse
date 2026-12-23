"""Create an administrator account:  python make_admin.py "Full Name" email@example.com
Asks for the password so it is not left in your shell history. Use it with MEDISYNAPSE_SEED=0 for a clean start."""
import getpass
import sys

from werkzeug.security import generate_password_hash

from medisynapse import db
from medisynapse.auth import check_password_rules

if len(sys.argv) != 3:
    sys.exit(__doc__)
name, email = sys.argv[1], sys.argv[2].strip().lower()
pw = getpass.getpass("Password: ")
try:
    check_password_rules(pw, email)
except ValueError as exc:
    sys.exit(str(exc))
con = db.init_db()
if db.one(con, "SELECT id FROM users WHERE email=?", (email,)):
    sys.exit("An account with that email already exists.")
con.execute("INSERT INTO users(role,email,name,password_hash,status,created) VALUES ('admin',?,?,?, 'active',?)", (email, name, generate_password_hash(pw), db.now()))
con.commit()
print("Administrator created. Start the app and sign in at the administrator page.")
