"""Independent integer-ID catalog service with a deliberate, reviewable contract."""

from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field


class ProductInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    units: int = Field(ge=0, le=20)
    category: Literal["book", "tool"]


class Product(ProductInput):
    number: int


def create_app(*, keep_deleted=False):
    """`keep_deleted` seeds one defect: a delete that reports success and removes nothing."""
    app = FastAPI(title="Independent Catalog API", version="1.0.0")
    products = {}
    serial = 0

    @app.get("/health", operation_id="serviceHealth")
    def health():
        return {"ready": True}

    @app.post("/products", operation_id="addProduct", response_model=Product, status_code=201)
    def add_product(body: ProductInput):
        nonlocal serial
        serial += 1
        product = Product(number=serial, **body.model_dump())
        products[serial] = product
        return product

    @app.get("/products", operation_id="browseProducts", response_model=list[Product])
    def browse_products():
        return list(products.values())

    @app.get(
        "/products/{number}",
        operation_id="fetchProduct",
        response_model=Product,
        responses={404: {"description": "Product does not exist"}},
    )
    def fetch_product(number: int):
        if number not in products:
            raise HTTPException(404, "Product does not exist")
        return products[number]

    @app.delete(
        "/products/{number}",
        operation_id="removeProduct",
        status_code=204,
        responses={404: {"description": "Product does not exist"}},
    )
    def remove_product(number: int):
        if number not in products:
            raise HTTPException(404, "Product does not exist")
        if not keep_deleted:
            del products[number]

    return app


app = create_app()
faulty = create_app(keep_deleted=True)
