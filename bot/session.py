from dataclasses import dataclass, field
from typing import Dict, List, Optional
from bot.states import State


@dataclass
class CartItem:
    product_id: str
    category_id: str
    name: str
    price: int
    qty: int


@dataclass
class Session:
    state: State = State.IDLE
    cart: List[CartItem] = field(default_factory=list)
    selected_category: Optional[str] = None
    selected_product_id: Optional[str] = None
    client_name: Optional[str] = None
    client_address: Optional[str] = None
    menu_map: Dict[str, str] = field(default_factory=dict)  # "1" -> "cat_perruques"

    def cart_total(self) -> int:
        return sum(item.price * item.qty for item in self.cart)

    def cart_summary(self) -> str:
        if not self.cart:
            return "Votre panier est vide."
        lines = [f"• {item.name} x{item.qty} = {item.price * item.qty:,} FCFA" for item in self.cart]
        lines.append(f"\n*Total : {self.cart_total():,} FCFA*")
        return "\n".join(lines)


_sessions: Dict[str, Session] = {}


def get_session(phone: str) -> Session:
    if phone not in _sessions:
        _sessions[phone] = Session()
    return _sessions[phone]


def reset_session(phone: str):
    _sessions[phone] = Session()
