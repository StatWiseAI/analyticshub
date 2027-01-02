from datetime import datetime, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


def utc_now():
    return datetime.now(timezone.utc)


class Company(db.Model):
    __tablename__ = "companies"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)
    users = db.relationship("User", back_populates="company")
    datasets = db.relationship("Dataset", back_populates="company", cascade="all, delete-orphan")


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="admin")  # admin | member
    is_site_admin = db.Column(db.Boolean, nullable=False, default=False)  # StatWise staff
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)
    company = db.relationship("Company", back_populates="users")

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)


class Dataset(db.Model):
    __tablename__ = "datasets"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False, index=True)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    name = db.Column(db.String(200), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    storage_path = db.Column(db.String(400), nullable=False)
    row_count = db.Column(db.Integer, default=0)
    col_count = db.Column(db.Integer, default=0)
    schema = db.Column(db.JSON, nullable=False, default=list)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)
    company = db.relationship("Company", back_populates="datasets")
    blob = db.relationship("DatasetFile", uselist=False, cascade="all, delete-orphan")


class DatasetFile(db.Model):
    """Dataset bytes (gzipped CSV) when STORAGE_BACKEND=db — for hosts with temporary disks."""
    __tablename__ = "dataset_files"
    dataset_id = db.Column(db.Integer, db.ForeignKey("datasets.id"), primary_key=True)
    content = db.Column(db.LargeBinary, nullable=False)


class Product(db.Model):
    """A StatWise app in the catalogue (e.g. Delivery Risk Dashboard)."""
    __tablename__ = "products"
    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(80), nullable=False, unique=True, index=True)
    name = db.Column(db.String(150), nullable=False)
    tagline = db.Column(db.String(250), nullable=False, default="")
    description = db.Column(db.Text, nullable=False, default="")
    category = db.Column(db.String(60), nullable=False, default="Analytics")
    services = db.Column(db.String(200), nullable=False, default="")  # comma keys of catalog.SERVICES
    deploy_url = db.Column(db.String(400), nullable=False, default="")  # Streamlit Cloud URL
    is_public = db.Column(db.Boolean, nullable=False, default=False)   # shown on /products
    sort_order = db.Column(db.Integer, nullable=False, default=100)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)
    grants = db.relationship("Grant", back_populates="product", cascade="all, delete-orphan")


class Grant(db.Model):
    """Permission for one company to use one product (client-facing apps)."""
    __tablename__ = "grants"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    granted_at = db.Column(db.DateTime(timezone=True), default=utc_now)
    note = db.Column(db.String(250), nullable=False, default="")
    product = db.relationship("Product", back_populates="grants")
    __table_args__ = (db.UniqueConstraint("company_id", "product_id", name="uq_company_product"),)
