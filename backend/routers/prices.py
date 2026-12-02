from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator
from database import get_db
from services.gemini import verify_shelf_tag

router = APIRouter(prefix="/prices", tags=["prices"])


class PriceFixRequest(BaseModel):
    product_id: int
    reported_price: float
    method: str = "manual"  # 'manual' or 'shelf_tag_photo'

    @field_validator("reported_price")
    @classmethod
    def price_must_be_positive(cls, v: float) -> float:
        if v < 0.10:
            raise ValueError("Price must be at least $0.10")
        return round(v, 2)


class ShelfTagRequest(BaseModel):
    product_id: int
    image_base64: str  # raw base64, no data-URL prefix


async def _fetchone(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchone()


@router.post("/fix")
async def fix_price(body: PriceFixRequest):
    """
    Manual crowdsourced price correction.
    Sanity guardrail: reject if reported_price > 2× current pack_price or < $0.10.
    """
    db = await get_db()
    try:
        row = await _fetchone(
            db, "SELECT pack_price, name FROM products WHERE id=?", (body.product_id,)
        )
        if not row:
            raise HTTPException(status_code=404, detail="Product not found")

        current_price, product_name = float(row[0]), row[1]

        # Sanity check: reject suspiciously high or obviously wrong submissions
        if body.reported_price > current_price * 2.0:
            raise HTTPException(
                status_code=422,
                detail=f"Reported price ${body.reported_price:.2f} is more than 2× current price ${current_price:.2f}. Please check and resubmit.",
            )

        now = datetime.now(timezone.utc).isoformat()
        await db.execute(
            """INSERT INTO price_corrections (product_id, reported_price, method, verified, submitted_at)
               VALUES (?, ?, ?, 0, ?)""",
            (body.product_id, body.reported_price, body.method, now),
        )
        await db.execute(
            """UPDATE products SET verified_price=?, verified_at=?, verified_by='neighbor'
               WHERE id=?""",
            (body.reported_price, now, body.product_id),
        )
        await db.commit()

        return {
            "status": "accepted",
            "product_name": product_name,
            "reported_price": body.reported_price,
            "previous_price": current_price,
            "verified_at": now,
        }
    finally:
        await db.close()


@router.post("/verify")
async def verify_price(body: ShelfTagRequest):
    """
    Shelf-tag photo → Gemini Vision → verified price.
    Updates products.verified_price with 'Verified by neighbor' timestamp.
    """
    if not body.image_base64:
        raise HTTPException(status_code=400, detail="image_base64 is required")

    db = await get_db()
    try:
        row = await _fetchone(
            db, "SELECT pack_price, name FROM products WHERE id=?", (body.product_id,)
        )
        if not row:
            raise HTTPException(status_code=404, detail="Product not found")

        current_price, product_name = float(row[0]), row[1]
    finally:
        await db.close()

    try:
        result = await verify_shelf_tag(body.image_base64)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))

    verified_price = result.get("pack_price")
    if not verified_price or verified_price < 0.10:
        raise HTTPException(
            status_code=422,
            detail="Could not read a valid price from the shelf tag. Please try again.",
        )

    if verified_price > current_price * 2.0:
        raise HTTPException(
            status_code=422,
            detail=f"Verified price ${verified_price:.2f} is more than 2× stored price. Rejecting as likely mis-read.",
        )

    now = datetime.now(timezone.utc).isoformat()
    db2 = await get_db()
    try:
        await db2.execute(
            """INSERT INTO price_corrections (product_id, reported_price, method, verified, submitted_at)
               VALUES (?, ?, 'shelf_tag_photo', 1, ?)""",
            (body.product_id, verified_price, now),
        )
        await db2.execute(
            """UPDATE products SET verified_price=?, verified_at=?, verified_by='neighbor'
               WHERE id=?""",
            (verified_price, now, body.product_id),
        )
        await db2.commit()
    finally:
        await db2.close()

    return {
        "status": "verified",
        "product_name": result.get("product_name", product_name),
        "verified_price": verified_price,
        "pack_size": result.get("pack_size"),
        "unit_price": result.get("unit_price"),
        "is_special": result.get("is_special", False),
        "special_label": result.get("special_label"),
        "confidence": result.get("confidence"),
        "previous_price": current_price,
        "verified_at": now,
    }


@router.get("/corrections/{product_id}")
async def get_corrections(product_id: int):
    """History of price corrections for a product."""
    db = await get_db()
    try:
        async with db.execute(
            "SELECT * FROM price_corrections WHERE product_id=? ORDER BY submitted_at DESC",
            (product_id,),
        ) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()
