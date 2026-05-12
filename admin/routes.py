import config
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from services.sheets import SheetsService

router = APIRouter(prefix="/admin")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

STATUTS = ["En attente", "En cours", "Livré", "Annulé"]


def _get_sheets() -> SheetsService:
    return SheetsService(config.GOOGLE_CREDENTIALS_FILE, config.GOOGLE_SHEET_ID)


def _check_auth(request: Request):
    if request.session.get("admin") != True:
        raise HTTPException(status_code=303, headers={"Location": "/admin/login"})


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login")
async def login(request: Request, password: str = Form(...)):
    if password == config.ADMIN_PASSWORD:
        request.session["admin"] = True
        return RedirectResponse("/admin/commandes", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request, "error": "Mot de passe incorrect."})


@router.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/admin/login", status_code=303)


@router.get("/commandes", response_class=HTMLResponse)
async def commandes(request: Request, _=Depends(_check_auth)):
    sheets = _get_sheets()
    orders = sheets.get_orders()
    return templates.TemplateResponse("commandes.html", {
        "request": request,
        "orders": orders,
        "statuts": STATUTS,
    })


@router.post("/commandes/{order_id}/statut")
async def update_statut(order_id: str, request: Request, statut: str = Form(...), _=Depends(_check_auth)):
    if statut not in STATUTS:
        raise HTTPException(status_code=400, detail="Statut invalide")
    sheets = _get_sheets()
    sheets.update_order_status(order_id, statut)
    return RedirectResponse("/admin/commandes", status_code=303)


@router.get("/stock", response_class=HTMLResponse)
async def stock(request: Request, _=Depends(_check_auth)):
    sheets = _get_sheets()
    products = sheets.get_stock()
    return templates.TemplateResponse("stock.html", {
        "request": request,
        "products": products,
    })


@router.post("/stock/{product_id}")
async def update_stock(product_id: str, request: Request, new_stock: int = Form(...), _=Depends(_check_auth)):
    if new_stock < 0:
        raise HTTPException(status_code=400, detail="Stock invalide")
    sheets = _get_sheets()
    sheets.update_stock_direct(product_id, new_stock)
    return RedirectResponse("/admin/stock", status_code=303)
