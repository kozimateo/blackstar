from fastapi import APIRouter

from products.shield.common import page

router = APIRouter()


@router.get("/tools/privacy-check")
def privacy_page():
    return page("privacy.html")
