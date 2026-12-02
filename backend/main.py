from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from database import init_db
from routers import household, specials, recipes, fridge, cart, favorites, prices


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="KiwiCart AI API",
    description="Smart NZ Grocery Deal Radar & Fridge-to-Cart Optimizer",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(household.router)
app.include_router(specials.router)
app.include_router(recipes.router)
app.include_router(fridge.router)
app.include_router(cart.router)
app.include_router(favorites.router)
app.include_router(prices.router)


@app.get("/", tags=["health"])
async def health():
    return {"status": "ok", "app": "KiwiCart AI", "version": "0.1.0"}
