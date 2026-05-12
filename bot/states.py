from enum import Enum


class State(Enum):
    IDLE = "idle"
    MAIN_MENU = "main_menu"
    BROWSE_CATEGORY = "browse_category"
    SELECT_PRODUCT = "select_product"
    SELECT_QUANTITY = "select_quantity"
    CART_REVIEW = "cart_review"
    COLLECT_NAME = "collect_name"
    COLLECT_ADDRESS = "collect_address"
    ORDER_CONFIRM = "order_confirm"
