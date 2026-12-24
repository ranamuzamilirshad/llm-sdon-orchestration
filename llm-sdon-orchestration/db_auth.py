#!/usr/bin/env python3
"""
db_auth.py — SQLite users, RBAC, password hashing, recovery questions
"""

import os
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from passlib.hash import pbkdf2_sha256
from sqlalchemy import inspect, text

db = SQLAlchemy()

ROLES = ("Admin", "Operator", "Viewer")
DEFAULT_SECURITY_QUESTION = "What is the recovery keyword?"
DEFAULT_SECURITY_ANSWER = os.environ.get("SDON_SECURITY_ANSWER", "optical")

SECURITY_QUESTIONS = [
    "What is the recovery keyword?",
    "What city were you born in?",
    "What is your favorite ROADM name?",
    "What is the name of this optical controller?",
    "What is the name of your first school?"
]


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="Operator")
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    security_question = db.Column(
        db.String(200),
        nullable=False,
        default=DEFAULT_SECURITY_QUESTION
    )
    security_answer_hash = db.Column(db.String(256), nullable=False, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )

    def set_password(self, password):
        self.password_hash = pbkdf2_sha256.hash(password)

    def verify_password(self, password):
        try:
            return pbkdf2_sha256.verify(password, self.password_hash)
        except Exception:
            return False

    def set_security_answer(self, answer):
        cleaned = str(answer or "").strip().lower()
        self.security_answer_hash = pbkdf2_sha256.hash(cleaned)

    def verify_security_answer(self, answer):
        try:
            cleaned = str(answer or "").strip().lower()
            return pbkdf2_sha256.verify(cleaned, self.security_answer_hash)
        except Exception:
            return False

    def to_dict(self, include_question=False):
        data = {
            "id": self.id,
            "username": self.username,
            "role": self.role,
            "is_active": bool(self.is_active),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
        if include_question:
            data["security_question"] = self.security_question
        return data


class TopologyRecord(db.Model):
    __tablename__ = "topologies"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, default="Default Ring")
    config_json = db.Column(db.Text, nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class LightpathRecord(db.Model):
    __tablename__ = "lightpaths"
    id = db.Column(db.String(50), primary_key=True)
    src_host = db.Column(db.String(50), nullable=False)
    dst_host = db.Column(db.String(50), nullable=False)
    wavelength_id = db.Column(db.Integer, nullable=False)
    frequency_thz = db.Column(db.Float, nullable=False)
    bandwidth_gbps = db.Column(db.Float, nullable=False, default=100.0)
    sla = db.Column(db.String(20), nullable=False, default="SILVER")
    status = db.Column(db.String(30), nullable=False, default="HEALTHY")
    launch_power_dbm = db.Column(db.Float, default=0.0)
    osnr_db = db.Column(db.Float, default=30.0)
    ber = db.Column(db.Float, default=1e-12)
    path_nodes = db.Column(db.Text, nullable=False)
    protection_path = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        import json
        return {
            "intent_id": self.id,
            "src_host": self.src_host,
            "dst_host": self.dst_host,
            "wavelength_id": self.wavelength_id,
            "frequency_thz": self.frequency_thz,
            "bandwidth_gbps": self.bandwidth_gbps,
            "sla": self.sla,
            "status": self.status,
            "launch_power_dbm": self.launch_power_dbm,
            "osnr_db": self.osnr_db,
            "ber": self.ber,
            "path": json.loads(self.path_nodes) if self.path_nodes else [],
            "protection_path": json.loads(self.protection_path) if self.protection_path else []
        }


class AlarmRecord(db.Model):
    __tablename__ = "alarms"
    id = db.Column(db.Integer, primary_key=True)
    alarm_id = db.Column(db.String(50), nullable=False)
    severity = db.Column(db.String(20), nullable=False)
    resource = db.Column(db.String(100), nullable=False)
    message = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "alarm_id": self.alarm_id,
            "severity": self.severity,
            "resource": self.resource,
            "message": self.message,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None
        }


class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), nullable=False)
    action = db.Column(db.String(100), nullable=False)
    details = db.Column(db.Text, nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)


def normalize_username(value):
    return str(value or "").strip()


def normalize_role(value):
    role = str(value or "Operator").strip().title()
    if role not in ROLES:
        return None
    return role


def validate_password(password):
    password = str(password or "")
    if len(password) < 6:
        return "Password must be at least 6 characters."
    if len(password) > 72:
        return "Password must be 72 characters or fewer."
    return None


def count_active_admins(exclude_user_id=None):
    query = User.query.filter_by(role="Admin", is_active=True)
    if exclude_user_id is not None:
        query = query.filter(User.id != exclude_user_id)
    return query.count()


def _ensure_sqlite_columns():
    inspector = inspect(db.engine)
    if "users" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("users")}
    statements = []

    if "is_active" not in existing:
        statements.append(
            "ALTER TABLE users ADD COLUMN is_active BOOLEAN DEFAULT 1"
        )
    if "security_question" not in existing:
        statements.append(
            "ALTER TABLE users ADD COLUMN security_question VARCHAR(200) "
            "DEFAULT 'What is the recovery keyword?'"
        )
    if "security_answer_hash" not in existing:
        statements.append(
            "ALTER TABLE users ADD COLUMN security_answer_hash VARCHAR(256) DEFAULT ''"
        )
    if "updated_at" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN updated_at DATETIME")

    if not statements:
        return

    with db.engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


def _seed_or_repair_user(username, password, role):
    user = User.query.filter_by(username=username).first()
    if not user:
        user = User(
            username=username,
            role=role,
            is_active=True,
            security_question=DEFAULT_SECURITY_QUESTION
        )
        user.set_password(password)
        user.set_security_answer(DEFAULT_SECURITY_ANSWER)
        db.session.add(user)
        return

    if not user.security_question:
        user.security_question = DEFAULT_SECURITY_QUESTION
    if not user.security_answer_hash:
        user.set_security_answer(DEFAULT_SECURITY_ANSWER)
    if user.is_active is None:
        user.is_active = True


def init_db(app):
    db.init_app(app)
    with app.app_context():
        db.create_all()
        _ensure_sqlite_columns()
        _seed_or_repair_user("admin", os.environ.get("SDON_ADMIN_PASSWORD", "admin123"), "Admin")
        _seed_or_repair_user("operator", os.environ.get("SDON_OPERATOR_PASSWORD", "operator123"), "Operator")
        _seed_or_repair_user("viewer", os.environ.get("SDON_VIEWER_PASSWORD", "viewer123"), "Viewer")
        db.session.commit()
        print(
            "[DB_AUTH] Database ready. Default accounts: "
            "admin / operator / viewer. Default recovery keyword: optical"
        )