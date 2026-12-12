from __future__ import annotations

from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from typing_extensions import Annotated

from . import engine
from .common import DISCLAIMER, VENDOR, require_auth

app = FastAPI(title="Global Cosmetic Compliance API", version="1.0.0",
              description=f"US + EU + Korea cosmetic ingredient screening by {VENDOR}." + "\n\n" + DISCLAIMER)


class ScreenRequest(BaseModel):
    ingredients: list[Annotated[str, StringConstraints(max_length=300)]] = Field(
        min_length=1, max_length=200, examples=[["Water", "Hydroquinone", "Salicylic Acid"]])
    product_type: Literal["unspecified", "leave_on", "rinse_off", "lip", "eye_area", "aerosol"] = "unspecified"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": app.version}


@app.post("/v1/screen", dependencies=[Depends(require_auth)])
def screen(request: ScreenRequest) -> dict:
    try:
        return engine.screen(request.ingredients, request.product_type)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
