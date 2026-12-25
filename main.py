import os

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import Column, Float, Integer, MetaData, String, Table, create_engine, text

# ---------- Settings (read from environment variables) ----------
STORE_NAME = os.getenv("STORE_NAME", "Tech Store (72661)")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./local.db")
PARTNER_API_URL = os.getenv("PARTNER_API_URL", "http://localhost:8001")
PARTNER_TIMEOUT = float(os.getenv("PARTNER_TIMEOUT", "30"))

# Neon gives "postgresql://..." - tell SQLAlchemy to use the psycopg driver
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

# ---------- Database ----------
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
metadata = MetaData()

products_table = Table(
    "products",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(100), nullable=False),
    Column("price", Float, nullable=False),
    Column("category", String(50), nullable=False),
    Column("description", String(500), nullable=False, default=""),
)

SAMPLE_PRODUCTS = [
    {"name": "Laptop Lenovo IdeaPad 5", "price": 2899.99, "category": "Laptops", "description": "15.6 inch, 16 GB RAM, 512 GB SSD"},
    {"name": "Smartphone Samsung Galaxy A56", "price": 1599.00, "category": "Phones", "description": "128 GB, black"},
    {"name": "Monitor Dell 27\"", "price": 999.00, "category": "Monitors", "description": "27 inch, IPS, 75 Hz"},
]


def init_db():
    """Create the table if it does not exist and add sample data to an empty table."""
    metadata.create_all(engine)
    with engine.begin() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM products")).scalar()
        if count == 0:
            conn.execute(
                text("INSERT INTO products (name, price, category, description) "
                     "VALUES (:name, :price, :category, :description)"),
                SAMPLE_PRODUCTS,
            )


# ---------- Data format (validation) ----------
class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price: float = Field(ge=0)
    category: str = Field(min_length=1, max_length=50)
    description: str = Field(default="", max_length=500)


# ---------- Application ----------
app = FastAPI(title=STORE_NAME)
init_db()


def find_product(conn, product_id: int):
    row = conn.execute(
        text("SELECT id, name, price, category, description FROM products WHERE id = :id"),
        {"id": product_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")
    return dict(row)


@app.get("/api/health")
def health():
    return {"status": "ok", "store": STORE_NAME}


@app.get("/api/info")
def info():
    return {"store": STORE_NAME, "partnerApi": PARTNER_API_URL}


# Our own products - this is the endpoint the partner application calls.
# It returns ONLY local data, so the two applications never call each other in a loop.
@app.get("/api/products")
def get_products(category: str | None = None):
    sql = "SELECT id, name, price, category, description FROM products"
    params = {}
    if category:
        sql += " WHERE LOWER(category) = LOWER(:category)"
        params["category"] = category
    sql += " ORDER BY id"
    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()
    return [dict(row) for row in rows]


@app.get("/api/products/{product_id}")
def get_product(product_id: int):
    with engine.connect() as conn:
        return find_product(conn, product_id)


@app.post("/api/products", status_code=201)
def create_product(product: ProductIn):
    with engine.begin() as conn:
        new_id = conn.execute(
            text("INSERT INTO products (name, price, category, description) "
                 "VALUES (:name, :price, :category, :description) RETURNING id"),
            product.model_dump(),
        ).scalar()
        return find_product(conn, new_id)


@app.put("/api/products/{product_id}")
def update_product(product_id: int, product: ProductIn):
    with engine.begin() as conn:
        find_product(conn, product_id)  # 404 if it does not exist
        conn.execute(
            text("UPDATE products SET name = :name, price = :price, category = :category, "
                 "description = :description WHERE id = :id"),
            {**product.model_dump(), "id": product_id},
        )
        return find_product(conn, product_id)


@app.delete("/api/products/{product_id}", status_code=204)
def delete_product(product_id: int):
    with engine.begin() as conn:
        find_product(conn, product_id)  # 404 if it does not exist
        conn.execute(text("DELETE FROM products WHERE id = :id"), {"id": product_id})


# External products - our BACKEND calls the partner's REST API.
# If the partner is down, we return available=false and our own part keeps working.
@app.get("/api/external-products")
def get_external_products():
    url = PARTNER_API_URL.rstrip("/") + "/api/products"
    try:
        response = httpx.get(url, timeout=PARTNER_TIMEOUT)
        response.raise_for_status()
        products = response.json()
        if not isinstance(products, list):
            raise ValueError("Partner did not return a JSON list")
        return {"available": True, "source": url, "products": products}
    except (httpx.HTTPError, ValueError) as error:
        return {
            "available": False,
            "source": url,
            "message": f"Partner API is unavailable: {error.__class__.__name__}",
            "products": [],
        }


# ---------- Web interface ----------
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def index():
    return FileResponse("static/index.html")
