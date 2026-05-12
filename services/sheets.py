from datetime import datetime


class SheetsService:
    def __init__(self, credentials_file: str, sheet_id: str):
        self._credentials_file = credentials_file
        self._sheet_id = sheet_id
        self._client = None
        self._spreadsheet = None

    def _get_spreadsheet(self):
        if self._spreadsheet is None:
            import json
            import gspread
            from google.oauth2.service_account import Credentials

            scopes = [
                "https://spreadsheets.google.com/feeds",
                "https://www.googleapis.com/auth/drive",
            ]
            if self._credentials_file:
                creds = Credentials.from_service_account_file(self._credentials_file, scopes=scopes)
            else:
                import config
                creds = Credentials.from_service_account_info(
                    json.loads(config.GOOGLE_CREDENTIALS_JSON), scopes=scopes
                )
            self._client = gspread.authorize(creds)
            self._spreadsheet = self._client.open_by_key(self._sheet_id)
        return self._spreadsheet

    def _get_or_create_sheet(self, title: str, headers: list):
        spreadsheet = self._get_spreadsheet()
        try:
            ws = spreadsheet.worksheet(title)
        except Exception:
            ws = spreadsheet.add_worksheet(title=title, rows=1000, cols=20)
            ws.append_row(headers)
        return ws

    def save_order(self, order_id: str, nom: str, telephone: str, items: list, total: int):
        try:
            headers = [
                "ID Commande", "Date", "Heure", "Nom Client",
                "Téléphone", "Produits", "Total (FCFA)", "Statut"
            ]
            ws = self._get_or_create_sheet("Commandes", headers)
            now = datetime.now()
            products_str = "; ".join(
                f"{item['name']} x{item['qty']} ({item['price']:,} FCFA)"
                for item in items
            )
            ws.append_row([
                order_id,
                now.strftime("%d/%m/%Y"),
                now.strftime("%H:%M"),
                nom,
                telephone,
                products_str,
                total,
                "En attente",
            ])
        except Exception as e:
            print(f"[Sheets] save_order erreur: {e}")

    def get_orders(self) -> list[dict]:
        try:
            ws = self._get_or_create_sheet("Commandes", [
                "ID Commande", "Date", "Heure", "Nom Client",
                "Téléphone", "Produits", "Total (FCFA)", "Statut"
            ])
            records = ws.get_all_values()
            if len(records) <= 1:
                return []
            keys = ["id", "date", "heure", "nom", "telephone", "produits", "total", "statut"]
            orders = []
            for i, row in enumerate(records[1:], start=2):
                if not row or not row[0]:
                    continue
                padded = row + [""] * (len(keys) - len(row))
                order = dict(zip(keys, padded))
                order["_row"] = i
                orders.append(order)
            return list(reversed(orders))
        except Exception as e:
            print(f"[Sheets] get_orders erreur: {e}")
            return []

    def update_order_status(self, order_id: str, status: str) -> bool:
        try:
            ws = self._get_or_create_sheet("Commandes", [])
            records = ws.get_all_values()
            for i, row in enumerate(records[1:], start=2):
                if row and row[0] == order_id:
                    ws.update_cell(i, 8, status)
                    return True
            return False
        except Exception as e:
            print(f"[Sheets] update_order_status erreur: {e}")
            return False

    def update_stock(self, product_id: str, qty_sold: int):
        try:
            ws = self._get_or_create_sheet("Stock", [
                "ID Produit", "Catégorie", "Nom", "Prix (FCFA)", "Stock", "Seuil Alerte"
            ])
            records = ws.get_all_values()
            for i, row in enumerate(records[1:], start=2):
                if row and row[0] == product_id:
                    try:
                        current = int(row[4])
                    except (ValueError, IndexError):
                        current = 0
                    new_stock = max(0, current - qty_sold)
                    ws.update_cell(i, 5, new_stock)
                    break
        except Exception as e:
            print(f"[Sheets] update_stock erreur: {e}")

    def update_stock_direct(self, product_id: str, new_stock: int) -> bool:
        try:
            ws = self._get_or_create_sheet("Stock", [
                "ID Produit", "Catégorie", "Nom", "Prix (FCFA)", "Stock", "Seuil Alerte"
            ])
            records = ws.get_all_values()
            for i, row in enumerate(records[1:], start=2):
                if row and row[0] == product_id:
                    ws.update_cell(i, 5, new_stock)
                    return True
            return False
        except Exception as e:
            print(f"[Sheets] update_stock_direct erreur: {e}")
            return False

    def get_stock(self) -> list[dict]:
        try:
            ws = self._get_or_create_sheet("Stock", [
                "ID Produit", "Catégorie", "Nom", "Prix (FCFA)", "Stock", "Seuil Alerte"
            ])
            records = ws.get_all_values()
            result = []
            for i, row in enumerate(records[1:], start=2):
                if not row or not row[0]:
                    continue
                try:
                    stock = int(row[4]) if row[4] else 0
                    threshold = int(row[5]) if len(row) > 5 and row[5] else 2
                except ValueError:
                    stock, threshold = 0, 2
                result.append({
                    "id": row[0],
                    "categorie": row[1] if len(row) > 1 else "",
                    "nom": row[2] if len(row) > 2 else "",
                    "prix": row[3] if len(row) > 3 else "",
                    "stock": stock,
                    "seuil": threshold,
                    "low": stock <= threshold,
                    "_row": i,
                })
            return result
        except Exception as e:
            print(f"[Sheets] get_stock erreur: {e}")
            return []

    def get_stock_for_product(self, product_id: str) -> int | None:
        try:
            ws = self._get_or_create_sheet("Stock", [
                "ID Produit", "Catégorie", "Nom", "Prix (FCFA)", "Stock", "Seuil Alerte"
            ])
            records = ws.get_all_values()
            for row in records[1:]:
                if row and row[0] == product_id:
                    try:
                        return int(row[4])
                    except (ValueError, IndexError):
                        return 0
            return None
        except Exception as e:
            print(f"[Sheets] get_stock_for_product erreur: {e}")
            return None

    def get_low_stock_products(self) -> list:
        try:
            ws = self._get_or_create_sheet("Stock", [
                "ID Produit", "Catégorie", "Nom", "Prix (FCFA)", "Stock", "Seuil Alerte"
            ])
            records = ws.get_all_values()
            low = []
            for row in records[1:]:
                if len(row) < 6:
                    continue
                try:
                    stock = int(row[4])
                    threshold = int(row[5])
                    if stock <= threshold:
                        low.append({"id": row[0], "name": row[2], "stock": stock, "threshold": threshold})
                except ValueError:
                    continue
            return low
        except Exception as e:
            print(f"[Sheets] get_low_stock erreur: {e}")
            return []

    def sync_products_to_stock(self, catalog: dict):
        try:
            headers = ["ID Produit", "Catégorie", "Nom", "Prix (FCFA)", "Stock", "Seuil Alerte"]
            ws = self._get_or_create_sheet("Stock", headers)
            existing = ws.get_all_values()
            if len(existing) > 1:
                return
            rows = []
            for cat_id, cat in catalog.get("categories", {}).items():
                for prod_id, prod in cat.get("products", {}).items():
                    rows.append([
                        prod_id,
                        cat["label"],
                        prod["name"],
                        prod["price"],
                        prod["stock"],
                        prod.get("alert_threshold", 2),
                    ])
            if rows:
                ws.append_rows(rows)
        except Exception as e:
            print(f"[Sheets] sync_products erreur: {e}")
