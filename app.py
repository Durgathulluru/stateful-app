from flask import Flask, render_template, request, redirect, url_for, make_response
import socket
import os
import json
import base64
import urllib.request
import urllib.parse
from datetime import datetime

app = Flask(__name__)

INSTANCE_ID = socket.gethostname()
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
AWS_AZ = os.environ.get("AWS_AZ", "")
COGNITO_DOMAIN = os.environ.get("COGNITO_DOMAIN", "")
COGNITO_CLIENT_ID = os.environ.get("COGNITO_CLIENT_ID", "")
LOGOUT_REDIRECT_URI = os.environ.get("LOGOUT_REDIRECT_URI", "https://stateful.saithulluru.com")

DATA_DIR = os.environ.get("STATEFUL_DATA_DIR", "/opt/stateful-notes")
NOTES_FILE = os.path.join(DATA_DIR, "notes.json")


def ensure_data_store():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(NOTES_FILE):
        with open(NOTES_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)


def load_notes():
    ensure_data_store()
    try:
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_notes(all_notes):
    ensure_data_store()
    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        json.dump(all_notes, f, indent=2)


def decode_jwt_payload(jwt_token: str) -> dict:
    try:
        parts = jwt_token.split(".")
        if len(parts) < 2:
            return {}

        payload = parts[1]
        padding = "=" * (-len(payload) % 4)
        decoded = base64.urlsafe_b64decode(payload + padding)
        return json.loads(decoded.decode("utf-8"))
    except Exception:
        return {}


def get_current_user():
    oidc_data = request.headers.get("x-amzn-oidc-data", "")
    oidc_identity = request.headers.get("x-amzn-oidc-identity", "")

    claims = decode_jwt_payload(oidc_data) if oidc_data else {}

    display_user = (
        claims.get("email")
        or claims.get("preferred_username")
        or claims.get("username")
        or claims.get("name")
        or oidc_identity
        or "demo-user"
    )

    storage_user = (
        claims.get("sub")
        or oidc_identity
        or display_user
        or "demo-user"
    )

    return {
        "display_user": display_user,
        "storage_user": storage_user,
        "claims": claims
    }


def get_availability_zone():
    if AWS_AZ:
        return AWS_AZ

    # EC2 IMDSv2
    try:
        token_req = urllib.request.Request(
            "http://169.254.169.254/latest/api/token",
            method="PUT",
            headers={"X-aws-ec2-metadata-token-ttl-seconds": "21600"}
        )
        with urllib.request.urlopen(token_req, timeout=2) as response:
            token = response.read().decode("utf-8")

        az_req = urllib.request.Request(
            "http://169.254.169.254/latest/meta-data/placement/availability-zone",
            headers={"X-aws-ec2-metadata-token": token}
        )
        with urllib.request.urlopen(az_req, timeout=2) as response:
            return response.read().decode("utf-8")
    except Exception:
        return "unknown-az"


AVAILABILITY_ZONE = get_availability_zone()


def get_user_notes(user_id):
    all_notes = load_notes()
    notes = all_notes.get(user_id, [])
    return sorted(notes, key=lambda x: x.get("note_id", ""), reverse=True)


def get_note(user_id, note_id):
    notes = get_user_notes(user_id)
    for note in notes:
        if note.get("note_id") == note_id:
            return note
    return None


def create_note(user_id, note_text):
    all_notes = load_notes()
    now = datetime.utcnow()
    note_id = now.isoformat()
    formatted_time = now.strftime("%b %d, %Y — %I:%M %p")

    user_notes = all_notes.get(user_id, [])
    user_notes.append({
        "note_id": note_id,
        "note_text": note_text,
        "created_at": formatted_time,
        "updated_at": formatted_time,
        "instance_id": INSTANCE_ID,
        "availability_zone": AVAILABILITY_ZONE
    })
    all_notes[user_id] = user_notes
    save_notes(all_notes)


def update_note(user_id, note_id, note_text):
    all_notes = load_notes()
    user_notes = all_notes.get(user_id, [])
    now = datetime.utcnow()
    formatted_time = now.strftime("%b %d, %Y — %I:%M %p")

    updated = False
    for note in user_notes:
        if note.get("note_id") == note_id:
            note["note_text"] = note_text
            note["updated_at"] = formatted_time
            note["instance_id"] = INSTANCE_ID
            note["availability_zone"] = AVAILABILITY_ZONE
            updated = True
            break

    if not updated:
        user_notes.append({
            "note_id": note_id,
            "note_text": note_text,
            "created_at": formatted_time,
            "updated_at": formatted_time,
            "instance_id": INSTANCE_ID,
            "availability_zone": AVAILABILITY_ZONE
        })

    all_notes[user_id] = user_notes
    save_notes(all_notes)


@app.route("/")
def home():
    user_ctx = get_current_user()
    storage_user = user_ctx["storage_user"]
    display_user = user_ctx["display_user"]

    notes = get_user_notes(storage_user)

    selected_note_id = request.args.get("note_id", "").strip()
    selected_note = get_note(storage_user, selected_note_id) if selected_note_id else None

    editor_note_text = selected_note["note_text"] if selected_note else ""
    editor_note_id = selected_note["note_id"] if selected_note else ""

    return render_template(
        "index.html",
        notes=notes,
        note_text=editor_note_text,
        note_id=editor_note_id,
        instance_id=INSTANCE_ID,
        availability_zone=AVAILABILITY_ZONE,
        region=AWS_REGION,
        user_id=display_user
    )


@app.route("/save", methods=["POST"])
def save():
    user_ctx = get_current_user()
    storage_user = user_ctx["storage_user"]

    note = request.form.get("note", "").strip()
    note_id = request.form.get("note_id", "").strip()

    if note:
        if note_id:
            update_note(storage_user, note_id, note)
        else:
            create_note(storage_user, note)

    return redirect(url_for("home"))


@app.route("/logout")
def logout():
    if not COGNITO_DOMAIN or not COGNITO_CLIENT_ID:
        response = make_response(redirect(url_for("home")))
    else:
        query = urllib.parse.urlencode({
            "client_id": COGNITO_CLIENT_ID,
            "logout_uri": LOGOUT_REDIRECT_URI
        })
        logout_url = f"https://{COGNITO_DOMAIN}/logout?{query}"
        response = make_response(redirect(logout_url))

    for cookie_name in [
        "AWSELBAuthSessionCookie",
        "AWSELBAuthSessionCookie-0",
        "AWSELBAuthSessionCookie-1",
        "AWSELBAuthSessionCookie-2",
        "AWSELBAuthSessionCookie-3",
        "AWSALBAuthNonce"
    ]:
        response.set_cookie(cookie_name, "", expires=0, path="/")
        response.set_cookie(cookie_name, "", max_age=0, path="/")

    return response


@app.route("/health")
def health():
    return {
        "status": "ok",
        "instance": INSTANCE_ID,
        "availability_zone": AVAILABILITY_ZONE,
        "region": AWS_REGION
    }


if __name__ == "__main__":
    ensure_data_store()
    app.run(host="0.0.0.0", port=5000)